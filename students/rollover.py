"""Term-to-term student rollover (copy students from one term to another).

Each Student row is one financial ledger (fees, discount, extra charges, receivables, balance). A rollover mode
decides what happens to the ledger:

* shared - keep the existing ledger: the same row is linked to the target term (StudentTermLink). Nothing financial
           changes; the student's statement is identical before and after. Counted once everywhere.
* new    - open a new, independent ledger for the target term (a new Student row with the same student number),
           every amount at zero. The old ledger stays untouched.
* fees   - like `new`, but the fee structure is copied: base tuition, bus subscription and bus fee, and the
           other fees (extra charges) of the old ledger. Discounts and receivables are NOT copied.

New modes: subclass `Mode`, implement `apply()`, add an instance to MODES. The wizard, preview, idempotency and undo
work for any mode.

Idempotency: a student number appears at most once per term (own row or link). Students already present in the
target term are skipped and listed. Everything runs in one database transaction.
"""
from collections import Counter, OrderedDict
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core import audit
from finance.models import StudentCharge
from .models import Rollover, Student, StudentTermLink, in_terms_q

Z = Decimal("0")
PERSONAL = ["full_name", "gender", "birth_date", "grade_id", "section_id", "status", "guardian_name", "guardian_relation",
            "guardian_phone", "guardian_phone2", "guardian_email", "address", "notes", "bus_enabled", "bus_number"]


class Mode:
    key = ""
    label = ""
    help = ""
    new_ledger = True

    def apply(self, src, target, start, run):
        """Roll one student. Returns a dict of created ids: {"students": [...], "links": [...], "charges": [...]}."""
        raise NotImplementedError

    # helpers for modes that open a new ledger
    def new_row(self, src, target, start, **money):
        s = Student(code=src.code, academic_year=target.year, term=target, enrollment_date=start, rolled_from=src,
                    ledger_mode=self.key, **{f: getattr(src, f) for f in PERSONAL})
        for k, v in money.items():
            setattr(s, k, v)
        s.bus_start_date = start if s.bus_enabled else None
        s.save()
        return s


class SharedMode(Mode):
    key = "shared"
    label = _("Keep the existing (shared) ledger")
    help = _("The student appears in the new term with the same account: fees, discounts, receivables and balance stay exactly as they are.")
    new_ledger = False

    def apply(self, src, target, start, run):
        link = StudentTermLink.objects.create(student=src, term=target, rollover=run)
        return {"links": [link.pk]}


class ZeroMode(Mode):
    key = "new"
    label = _("New ledger with zero amounts")
    help = _("A separate account is opened for the new term with every amount at zero. The old term's account is not touched.")

    def apply(self, src, target, start, run):
        s = self.new_row(src, target, start, base_tuition=Z, discount=Z, bus_fee=Z, bus_discount=Z)
        return {"students": [s.pk]}


class FeesMode(Mode):
    key = "fees"
    label = _("New ledger with the fees copied")
    help = _("A separate account is opened for the new term with the same tuition, bus fee and other fees. Discounts and receivables are not copied.")

    def apply(self, src, target, start, run):
        s = self.new_row(src, target, start, base_tuition=src.base_tuition, discount=Z, bus_fee=src.bus_fee, bus_discount=Z)
        charges = [StudentCharge(student=s, category_id=c.category_id, amount=c.amount, date=start, description=c.description)
                   for c in src.charges.all()]
        made = StudentCharge.objects.bulk_create(charges)
        ids = [c.pk for c in made if c.pk] or list(StudentCharge.objects.filter(student=s).values_list("pk", flat=True))
        return {"students": [s.pk], "charges": ids}


MODES = OrderedDict((m.key, m) for m in (SharedMode(), ZeroMode(), FeesMode()))


# ------------------------------------------------------------------ selection
def source_students(user, source, params):
    """Students of the source term (own term or shared into it), inside the user's sections, with the wizard filters:
    grade, section, status, bus (1 / 0), bus number."""
    from core.filters import ids, strs
    qs = Student.objects.for_user(user).filter(in_terms_q([source.pk]))
    g, sec = ids(params, "grade"), ids(params, "section")
    if g:
        qs = qs.filter(grade__in=g)
    if sec:
        qs = qs.filter(section__in=sec)
    st = strs(params, "status", set(Student.Status.values))
    if st:
        qs = qs.filter(status__in=st)
    bus = params.get("bus", "")
    if bus == "1":
        qs = qs.filter(bus_enabled=True)
    elif bus == "0":
        qs = qs.filter(bus_enabled=False)
    nums = strs(params, "bus_number")
    if nums:
        qs = qs.filter(bus_number__in=nums)
    picked = ids(params, "ids")
    if picked:
        qs = qs.filter(pk__in=picked)
    return qs.select_related("grade", "section", "term__year").order_by("grade__sort_order", "full_name", "id")


def codes_in_term(term):
    """Student numbers already present in `term` (own rows + shared links)."""
    own = set(Student.objects.filter(term=term).values_list("code", flat=True))
    return own | set(StudentTermLink.objects.filter(term=term).values_list("student__code", flat=True))


def preview(user, source, target, mode, params):
    students = list(source_students(user, source, params))
    present = codes_in_term(target)
    todo, skip = [], []
    seen = set()
    for s in students:
        if s.code in present:
            skip.append((s, _("already in the target term")))
        elif s.code in seen:
            skip.append((s, _("student number appears twice in the source term")))
        else:
            todo.append(s); seen.add(s.code)
    by_grade = Counter(str(s.grade) for s in todo)
    by_section = Counter(str(s.section) for s in todo)
    money = {"tuition": sum((Decimal(s.base_tuition) for s in todo), Z),
             "bus": sum((Decimal(s.bus_fee) for s in todo if s.bus_enabled), Z),
             "charges": sum((c.amount for c in StudentCharge.objects.filter(student__in=todo)), Z)}
    return {"todo": todo, "skip": skip, "total": len(students), "by_grade": sorted(by_grade.items()),
            "by_section": sorted(by_section.items()), "money": money, "mode": MODES[mode]}


def check(source, target, mode):
    """-> error text or None."""
    if mode not in MODES:
        return _("Choose a transfer mode.")
    if source is None or target is None:
        return _("Choose the source term and the target term.")
    if source.pk == target.pk:
        return _("The target term must be different from the source term.")
    return None


def run(user, source, target, mode, start, params):
    """Execute in one transaction. Returns the Rollover record."""
    err = check(source, target, mode)
    if err:
        raise ValueError(err)
    m = MODES[mode]
    with transaction.atomic():
        p = preview(user, source, target, mode, params)
        r = Rollover.objects.create(created_by=user, source_term=source, target_term=target, mode=mode, start_date=start,
                                    filters={k: params.getlist(k) if hasattr(params, "getlist") else params[k]
                                             for k in ("grade", "section", "status", "bus", "bus_number") if k in params})
        made = {"students": [], "links": [], "charges": []}
        skipped = [[s.code, str(why)] for s, why in p["skip"]]
        for s in p["todo"]:
            try:
                with transaction.atomic():              # savepoint: a duplicate made meanwhile only skips this student
                    out = m.apply(s, target, start, r)
            except IntegrityError:
                skipped.append([s.code, str(_("already in the target term"))])
                continue
            for k, v in out.items():
                made[k] += v
        r.processed = len(p["todo"]) - (len(skipped) - len(p["skip"]))
        r.skipped = len(skipped)
        r.details = {**made, "skipped": skipped[:2000]}
        r.save()
        audit.log("rollover", r, {"source": str(source), "target": str(target), "mode": mode, "processed": r.processed,
                                  "skipped": r.skipped}, user=user, model="students.Rollover")
    return r


def undo(user, r):
    """Remove what a rollover created, as long as nobody has used it since: new ledgers without receivables and
    without other charges than the copied ones, and the shared links. Returns (removed, kept)."""
    removed, kept = 0, 0
    with transaction.atomic():
        copied = set(r.details.get("charges", []))
        for s in Student.objects.filter(pk__in=r.details.get("students", [])):
            extra = s.charges.exclude(pk__in=copied).exists()
            if s.payments.exists() or extra or s.rolled_to.exists() or s.term_links.exists():
                kept += 1
                continue
            s.charges.all().delete()
            s.delete()
            removed += 1
        from finance.models import Payment
        for link in StudentTermLink.objects.filter(pk__in=r.details.get("links", [])):
            if Payment.objects.filter(student_id=link.student_id, term_id=link.term_id).exists():
                kept += 1                   # receivables were already recorded for this student in the target term
                continue
            link.delete()
            removed += 1
        r.undone_at, r.undone_by = timezone.now(), user
        r.save()
        audit.log("rollover_undo", r, {"removed": removed, "kept": kept}, user=user, model="students.Rollover")
    return removed, kept
