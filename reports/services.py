from calendar import monthrange
from collections import OrderedDict, defaultdict
from datetime import date
from decimal import Decimal

from django.db.models import Count, Max, Q, Sum
from django.db.models.functions import TruncMonth

from core.models import AcademicYear, FeeCategory, PaymentMethod
from finance.models import Payment, PaymentAllocation, RevenueEntry
from finance.services import student_balances
from students.models import Student

ZERO = Decimal("0")


def _months(y0, m0, y1, m1):
    out = []
    while (y0, m0) <= (y1, m1):
        out.append(f"{y0}-{m0:02d}")
        y0, m0 = (y0 + 1, 1) if m0 == 12 else (y0, m0 + 1)
    return out


def _period_base(kind, params):
    """Resolve the academic year first (default: current), then the day / month inside it.
    Returns dict(year, d1, d2, value, months)."""
    today = date.today()
    year = AcademicYear.objects.filter(pk=params.get("year") or 0).first() or AcademicYear.current()
    ys, ye = (year.start_date, year.end_date) if year else (date(today.year, 1, 1), date(today.year, 12, 31))

    def clamp(d):
        return min(max(d, ys), ye)

    months = _months(ys.year, ys.month, ye.year, ye.month)
    if kind == "daily":
        try:
            d = clamp(date.fromisoformat(params.get("date", "")))
        except ValueError:
            d = clamp(today)
        return {"year": year, "d1": d, "d2": d, "value": d.isoformat(), "months": months, "min": ys, "max": ye}
    if kind == "monthly":
        try:
            y, m = map(int, params.get("month", "").split("-"))
            first = date(y, m, 1)
        except ValueError:
            first = today.replace(day=1)
        key = f"{first.year}-{first.month:02d}"
        if key not in months:
            key = months[0] if first < ys else months[-1]
        y, m = map(int, key.split("-"))
        first = date(y, m, 1)
        return {"year": year, "d1": first, "d2": first.replace(day=monthrange(y, m)[1]), "value": key, "months": months, "min": ys, "max": ye}
    return {"year": year, "d1": ys, "d2": ye, "value": year.pk if year else None, "months": months, "min": ys, "max": ye}


def period_ctx(kind, params):
    """Adds the term selector: the terms of the chosen year, the selected terms (multi-select, empty = all)
    and `term` (the single selected term, kept for older callers/templates)."""
    from core.filters import ids
    from core.models import AcademicTerm
    c = _period_base(kind, params)
    c["terms"] = list(AcademicTerm.objects.filter(year=c["year"]).order_by("number")) if c["year"] else []
    wanted = set(ids(params, "term"))
    c["terms_sel"] = [t for t in c["terms"] if t.pk in wanted]
    c["term_ids"] = [t.pk for t in c["terms_sel"]]
    c["term"] = c["terms_sel"][0] if len(c["terms_sel"]) == 1 else None
    return c


def period(kind, params):          # kept for older callers
    c = period_ctx(kind, params)
    return c["d1"], c["d2"], c["value"]


def filtered_students(q, grade, year=None, term=None):
    """Legacy helper (single grade / term). New code uses report_students()."""
    from students.models import in_terms_q, in_year_q
    qs = Student.objects.all()
    if term:
        qs = qs.filter(in_terms_q([term.pk if hasattr(term, "pk") else term]))
    if year:   # students of that academic year (students without a year are treated as belonging to every year)
        qs = qs.filter(in_year_q(year.pk if hasattr(year, "pk") else year))
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(code__icontains=q))
    if grade:
        qs = qs.filter(grade_id=grade)
    return qs


def report_students(F, pc, terms=True):
    """Students of a report: user's section scope + section / grade multi filters + year of the period + terms + search."""
    from students.models import in_terms_q, in_year_q
    qs = F.apply_students(Student.objects.all(), terms=False, year=False)
    if pc.get("year"):
        y = pc["year"]
        qs = qs.filter(in_year_q(y.pk if hasattr(y, "pk") else y))
    if terms and pc.get("term_ids"):
        qs = qs.filter(in_terms_q(pc["term_ids"]))
    if F.q:
        qs = qs.filter(Q(full_name__icontains=F.q) | Q(code__icontains=F.q))
    return qs


def report_expenses(F, d1, d2):
    """Expenses of a report period: user's scope (own sections + general), section filter, revenue item filter.
    With a section filter, general (untagged) expenses are only included when ?general=1."""
    from core.filters import ids
    from finance.models import Expense
    qs = Expense.objects.for_user(F.user).filter(date__range=(d1, d2))
    if F.sections:
        cond = Q(section__in=F.sections)
        if F.params.get("general") == "1":
            cond |= Q(section__isnull=True)
        qs = qs.filter(cond)
    rev = ids(F.params, "revenue")
    if rev:
        qs = qs.filter(revenue_item__in=rev)
    return qs


def report_allocations(F, pc, students, d1, d2):
    from core.filters import ids
    allocs = PaymentAllocation.objects.valid().filter(payment__date__range=(d1, d2), payment__student__in=students)
    if pc.get("term_ids"):
        allocs = allocs.filter(payment__term__in=pc["term_ids"])
    rev = ids(F.params, "revenue")
    if rev:
        allocs = allocs.filter(category__in=rev)
    methods = ids(F.params, "method")
    if methods:
        allocs = allocs.filter(payment__method__in=methods)
    return allocs


def summary(d1, d2, q, grade, group, term=None, allocs=None, other_revenues=None):
    """Collections between d1 and d2. group: 'none' | 'day' | 'month'. Pass `allocs` (already filtered) from new callers."""
    if allocs is None:
        pays = Payment.objects.valid().filter(date__range=(d1, d2), student__in=filtered_students(q, grade))
        if term:
            pays = pays.filter(term=term)
        allocs = PaymentAllocation.objects.filter(payment__in=pays)
    pays = Payment.objects.filter(pk__in=allocs.values("payment_id"))
    cats = {c.pk: c for c in FeeCategory.objects.all()}
    methods = {m.pk: m for m in PaymentMethod.objects.all()}
    by_cat = [(cats[r["category_id"]], r["t"]) for r in allocs.values("category_id").annotate(t=Sum("amount")).order_by("-t")]
    by_method = [(methods[r["payment__method_id"]], r["t"]) for r in
                 allocs.values("payment__method_id").annotate(t=Sum("amount")).order_by("-t")]
    series = []
    if group == "day":
        series = [(r["payment__date"], r["t"], r["n"]) for r in allocs.values("payment__date").annotate(
            t=Sum("amount"), n=Count("payment", distinct=True)).order_by("payment__date")]
    elif group == "month":
        series = [(r["m"], r["t"], r["n"]) for r in allocs.annotate(m=TruncMonth("payment__date")).values("m").annotate(
            t=Sum("amount"), n=Count("payment", distinct=True)).order_by("m")]
    total = allocs.aggregate(t=Sum("amount"))["t"] or ZERO
    other_revenues = other_revenues if other_revenues is not None else RevenueEntry.objects.none()
    other_revenues = other_revenues.filter(date__range=(d1, d2))
    other_total = other_revenues.aggregate(t=Sum("amount"))["t"] or ZERO
    other_by_source = list(other_revenues.values(
        "source_id", "source__name", "source__name_en").annotate(t=Sum("amount")).order_by("-t"))
    pays = pays.select_related("student__grade", "student__section", "method", "receipt_book").annotate(
        sel_total=Sum("allocations__amount", filter=Q(allocations__in=allocs))).order_by("date", "receipt_book__book_number", "receipt_no")
    return {"total": total, "other_total": other_total, "other_by_source": other_by_source,
            "count": pays.count(), "by_cat": by_cat, "by_method": by_method, "series": series, "payments": pays}


def arrears(q=None, grade=None, year=None, term=None, students=None):
    """Students with a positive balance (largest first) + ageing buckets."""
    from finance.services import ageing
    studs = students if students is not None else filtered_students(q, grade, year, term)
    studs = studs.filter(status=Student.Status.ACTIVE).select_related("grade", "section")
    rows = [r for r in student_balances(list(studs)) if r["balance"] > 0]
    buckets = ageing(rows)
    rows.sort(key=lambda r: r["balance"], reverse=True)
    totals = {"due": sum((r["expected"] for r in rows), ZERO), "paid": sum((r["paid"] for r in rows), ZERO),
              "balance": sum((r["balance"] for r in rows), ZERO), "count": len(rows), "buckets": buckets}
    return rows, totals


def grade_summary(year=None, term=None, students=None, by_section=False):
    """One row per grade level (or per section + grade) of active students: expected, discounts, collected, remaining."""
    from core.models import GradeLevel, Section
    studs = students if students is not None else filtered_students("", "", year, term)
    studs = studs.filter(status=Student.Status.ACTIVE).select_related("grade", "section")
    by = {}
    for r in student_balances(list(studs)):
        key = (r["student"].section_id if by_section else None, r["student"].grade_id)
        a = by.setdefault(key, {"students": 0, "bus": 0, "expected": ZERO, "discount": ZERO, "paid": ZERO, "balance": ZERO})
        a["students"] += 1
        a["bus"] += 1 if r["bus"] > 0 else 0
        for k in ("expected", "discount", "paid", "balance"):
            a[k] += r[k]
    rows = []
    sections = list(Section.objects.all()) if by_section else [None]
    for sec in sections:
        for g in GradeLevel.objects.all():
            a = by.get((sec.pk if sec else None, g.pk))
            if a:
                a["grade"], a["section"] = g, sec
                a["rate"] = (a["paid"] / a["expected"] * 100) if a["expected"] else ZERO
                rows.append(a)
    tot = {k: sum((r[k] for r in rows), ZERO) for k in ("students", "bus", "expected", "discount", "paid", "balance")}
    tot["rate"] = (tot["paid"] / tot["expected"] * 100) if tot["expected"] else ZERO
    return rows, tot


def financial(d1, d2, group, allocs=None, exps=None, other_revenues=None):
    """Income (fees collected) vs expenses. group: 'day' -> one row per day, 'month' -> one row per month.
    Every day/month in the range is listed, including those with no activity."""
    from finance.models import Expense, RevenueEntry, Invoice, InvoiceNote
    allocs = allocs if allocs is not None else PaymentAllocation.objects.valid().filter(payment__date__range=(d1, d2))
    exps = exps if exps is not None else Expense.objects.filter(date__range=(d1, d2))
    operating_expenses = exps.filter(party_invoice__isnull=True)
    receivable_invoices = Invoice.objects.filter(direction=Invoice.Direction.RECEIVABLE, date__range=(d1, d2)).exclude(status=Invoice.Status.VOID)
    payable_invoices = Invoice.objects.filter(direction=Invoice.Direction.PAYABLE, date__range=(d1, d2)).exclude(status=Invoice.Status.VOID)
    note_rows = InvoiceNote.objects.filter(date__range=(d1, d2)).filter(
        Q(invoice__isnull=True) | ~Q(invoice__status=Invoice.Status.VOID)).select_related("invoice", "party")
    invoice_income = {r["date"]: r["t"] for r in receivable_invoices.values("date").annotate(t=Sum("total_amount"))}
    invoice_expense = {r["date"]: r["t"] for r in payable_invoices.values("date").annotate(t=Sum("total_amount"))}
    note_income, note_expense = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    for note in note_rows:
        direction = note.invoice.direction if note.invoice_id else (note.direction or (
            Invoice.Direction.RECEIVABLE if note.party.party_type == "creditor" else Invoice.Direction.PAYABLE))
        signed = note.signed_amount
        if direction == Invoice.Direction.RECEIVABLE:
            note_income[note.date] += signed
        else:
            note_expense[note.date] -= signed
    pays = Payment.objects.filter(pk__in=allocs.values("payment_id"))
    other = (other_revenues if other_revenues is not None else RevenueEntry.objects.all()).filter(date__range=(d1, d2))
    if group == "day":
        inc = {r["payment__date"]: r["t"] for r in allocs.values("payment__date").annotate(t=Sum("amount"))}
        extra_inc = {r["date"]: r["t"] for r in other.values("date").annotate(t=Sum("amount"))}
        exp = {r["date"]: r["t"] for r in operating_expenses.values("date").annotate(t=Sum("amount"))}
        exp.update({k: exp.get(k, ZERO) + v for k, v in invoice_expense.items()})
        cnt = {r["date"]: r["n"] for r in pays.values("date").annotate(n=Count("id"))}
        keys = [date.fromordinal(o) for o in range(d1.toordinal(), d2.toordinal() + 1)]
    else:
        inc = {r["m"]: r["t"] for r in allocs.annotate(m=TruncMonth("payment__date")).values("m").annotate(t=Sum("amount"))}
        extra_inc = {r["m"]: r["t"] for r in other.annotate(m=TruncMonth("date")).values("m").annotate(t=Sum("amount"))}
        exp = {r["m"]: r["t"] for r in operating_expenses.annotate(m=TruncMonth("date")).values("m").annotate(t=Sum("amount"))}
        month_bucket = lambda d: d.replace(day=1)
        for dt, value in invoice_expense.items():
            k = month_bucket(dt); exp[k] = exp.get(k, ZERO) + value
    if group == "day":
        for dt, value in invoice_income.items():
            inc[dt] = inc.get(dt, ZERO) + value
            extra_inc[dt] = extra_inc.get(dt, ZERO)
        for dt, value in note_income.items():
            inc[dt] = inc.get(dt, ZERO) + value
        for dt, value in note_expense.items():
            exp[dt] = exp.get(dt, ZERO) + value
    else:
        for dt, value in invoice_income.items():
            k = dt.replace(day=1); inc[k] = inc.get(k, ZERO) + value
        for dt, value in note_income.items():
            k = dt.replace(day=1); inc[k] = inc.get(k, ZERO) + value
        for dt, value in note_expense.items():
            k = dt.replace(day=1); exp[k] = exp.get(k, ZERO) + value
        cnt = {r["m"]: r["n"] for r in pays.annotate(m=TruncMonth("date")).values("m").annotate(n=Count("id"))}
        keys, y, m = [], d1.year, d1.month
        while (y, m) <= (d2.year, d2.month):
            keys.append(date(y, m, 1))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    # TruncMonth may return datetime on some backends -> normalise to date
    norm = lambda d: {(k.date() if hasattr(k, "date") else k): v for k, v in d.items()}
    inc, extra_inc, exp, cnt = norm(inc), norm(extra_inc), norm(exp), norm(cnt)
    rows = []
    for k in keys:
        i, e = inc.get(k, ZERO) + extra_inc.get(k, ZERO), exp.get(k, ZERO)
        rows.append({"key": k, "income": i, "expenses": e, "net": i - e, "receipts": cnt.get(k, 0)})
    ti, te = sum((r["income"] for r in rows), ZERO), sum((r["expenses"] for r in rows), ZERO)
    cats = {c.pk: c for c in FeeCategory.objects.all()}
    inc_cat = [(cats[r["category_id"]], r["t"]) for r in allocs.values("category_id").annotate(t=Sum("amount")).order_by("-t")]
    exp_cat = [(cats[r["category_id"]], r["t"]) for r in operating_expenses.values("category_id").annotate(t=Sum("amount")).order_by("-t")]
    other_by_source = list(other.values("source_id", "source__name", "source__name_en").annotate(t=Sum("amount")).order_by("-t"))
    from finance.models import RevenueSource
    sources = {s.pk: s for s in RevenueSource.objects.filter(pk__in=[r["source_id"] for r in other_by_source])}
    other_cat = [(sources[r["source_id"]], r["t"]) for r in other_by_source]
    active = [r for r in rows if r["income"] or r["expenses"]]
    return {"rows": rows, "income": ti, "expenses": te, "net": ti - te, "receipts": sum(cnt.values()),
            "income_by_cat": inc_cat, "other_income_by_source": other_cat, "expense_by_cat": exp_cat,
            "max": max([max(r["income"], r["expenses"]) for r in rows] or [ZERO]) or Decimal("1"),
            "best": max(active, key=lambda r: r["net"], default=None), "active_periods": len(active),
            "by_revenue": revenue_vs_expenses(allocs, operating_expenses, other, receivable_invoices,
                                               payable_invoices, note_rows), "budget": budget_vs_actual(operating_expenses, d1, d2)}


def revenue_vs_expenses(allocs, exps, other=None, receivable_invoices=None, payable_invoices=None, notes=None):
    """Per revenue item (fee category): collected, linked expenses, net, margin %. Expenses with no revenue item go to an
    'unlinked' row, so the grand total always equals total collected minus total expenses."""
    collected = {r["category_id"]: r["t"] for r in allocs.values("category_id").annotate(t=Sum("amount"))}
    spent = {r["revenue_item_id"]: r["t"] for r in exps.values("revenue_item_id").annotate(t=Sum("amount"))}
    rows = []
    for c in FeeCategory.objects.filter(pk__in=set(collected) | {k for k in spent if k}).order_by("id"):
        i, e = collected.get(c.pk, ZERO), spent.get(c.pk, ZERO)
        rows.append({"item": c, "income": i, "expenses": e, "net": i - e, "margin": ((i - e) / i * 100) if i else None})
    unlinked = spent.get(None, ZERO)
    extra = []
    for r in (other.values("source_id").annotate(t=Sum("amount")).order_by("-t") if other is not None else []):
        from finance.models import RevenueSource
        source = RevenueSource.objects.get(pk=r["source_id"])
        extra.append({"item": source, "kind": "source", "income": r["t"], "expenses": ZERO, "net": r["t"],
                      "margin": Decimal("100"), "ih": 0, "eh": 0})
    party_income = defaultdict(lambda: ZERO)
    for r in (receivable_invoices.values("party_id", "party__name").annotate(t=Sum("total_amount"))
              if receivable_invoices is not None else []):
        party_income[r["party_id"]] += r["t"]
    party_expense = (payable_invoices.aggregate(t=Sum("total_amount"))["t"] or ZERO
                     if payable_invoices is not None else ZERO)
    for note in notes or []:
        direction = note.invoice.direction if note.invoice_id else (note.direction or (
            "receivable" if note.party.party_type == "creditor" else "payable"))
        if direction == "receivable":
            party_income[note.party_id] += note.signed_amount
        else:
            party_expense -= note.signed_amount
    from finance.models import Party
    party_map = {p.pk: p for p in Party.objects.filter(pk__in=party_income)}
    extra.extend({"item": party_map[pid], "kind": "invoice", "income": value, "expenses": ZERO, "net": value,
                  "margin": Decimal("100") if value else None, "ih": 0, "eh": 0}
                 for pid, value in party_income.items() if value)
    ti = sum(collected.values(), ZERO) + sum((r["income"] for r in extra), ZERO)
    te = sum(spent.values(), ZERO) + party_expense
    # Expense invoices are not linked to fee revenue, so include them in the unlinked expense line.
    unlinked += party_expense
    top = max([max(r["income"], r["expenses"]) for r in rows] + [unlinked, Decimal("1")])
    for r in rows:
        r["ih"], r["eh"] = float(r["income"] / top * 100), float(r["expenses"] / top * 100)
    for r in extra:
        r["ih"], r["eh"] = float(r["income"] / top * 100), 0
    return {"rows": rows, "unlinked": unlinked, "unlinked_h": float(unlinked / top * 100), "income": ti, "expenses": te, "net": ti - te,
            "margin": ((ti - te) / ti * 100) if ti else None, "other_rows": extra}


def budget_vs_actual(exps, d1, d2):
    """Expense categories with a monthly budget: budget for the period (monthly budget x months touched) vs actual."""
    months = (d2.year - d1.year) * 12 + d2.month - d1.month + 1
    cats = list(FeeCategory.objects.filter(kind=FeeCategory.Kind.EXPENSE, monthly_budget__gt=0))
    if not cats:
        return []
    actual = {r["category_id"]: r["t"] for r in exps.filter(category__in=cats).values("category_id").annotate(t=Sum("amount"))}
    out = []
    for c in cats:
        b, a = c.monthly_budget * months, actual.get(c.pk, ZERO)
        out.append({"category": c, "budget": b, "actual": a, "variance": b - a, "used": (a / b * 100) if b else ZERO})
    return out
