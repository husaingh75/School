"""Student details report: one row per student with every personal, guardian, date, bus and term detail.
Uses the same filters, section scope and ledger rules as the Students screen (students.views.filtered_students)."""
from collections import Counter, defaultdict
from datetime import date

from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render
from django.utils.translation import gettext as _

from core.filters import Filters
from core.models import AcademicTerm, AcademicYear
from .models import Student
from .views import filter_choices, filtered_students


def _age(born, today):
    if not born:
        return ""
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def _terms_label(ids, year_terms):
    """'Term 1' / 'Term 2' / 'Both terms' (every term of the year) / '' - ids = term ids the student belongs to."""
    mine = [t for t in year_terms if t.pk in ids]
    if not mine:
        return "", ()
    if len(mine) == len(year_terms) and len(mine) > 1:
        return (_("Both terms") if len(mine) == 2 else _("All terms")), tuple(t.number for t in mine)
    return " + ".join(t.label for t in mine), tuple(t.number for t in mine)


@login_required
@permission_required("students.view_student", raise_exception=True)
def student_details(request):
    F = Filters(request)
    qs, extra = filtered_students(request, F)
    rows_qs = list(qs)
    today = date.today()

    # academic year used for the "which terms" column: the filter, else the year of the chosen term, else the active year
    year = AcademicYear.objects.filter(pk=F.year).first() if F.year else None
    if year is None and F.terms:
        t = AcademicTerm.objects.filter(pk__in=F.terms).select_related("year").first()
        year = t.year if t else None
    year = year or AcademicYear.current()
    year_terms = list(AcademicTerm.objects.filter(year=year).order_by("number")) if year else []
    year_term_ids = {t.pk for t in year_terms}

    # every ledger of these student numbers: own term + shared-ledger links => the terms the student attended
    member = defaultdict(set)
    codes = {s.code for s in rows_qs}
    if codes and year_terms:
        for l in Student.objects.for_user(request.user).filter(code__in=codes).prefetch_related("term_links"):
            if l.term_id in year_term_ids:
                member[l.code].add(l.term_id)
            for lk in l.term_links.all():
                if lk.term_id in year_term_ids:
                    member[l.code].add(lk.term_id)

    rows, seen_codes, summary = [], set(), Counter()
    for s in rows_qs:
        label, nums = _terms_label(member[s.code], year_terms)
        if s.code not in seen_codes:
            seen_codes.add(s.code)
            summary[label or "—"] += 1
        rows.append({"s": s, "age": _age(s.birth_date, today), "terms": label or "—",
                     "created": s.created_at.date() if s.created_at else None})

    hide = F.access
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        head = [_("Student ID"), _("Full name"), _("Gender"), _("Birth date"), _("Age"), _("Grade level")] + \
               ([] if hide["hide_section"] else [_("Section")]) + \
               [_("Status"), _("Guardian name"), _("Relation"), _("Guardian phone"), _("Alternative phone"), _("Email"),
                _("Address"), _("Admission date"), _("Enrollment start date"), _("Terms attended"), _("Bus subscription"),
                _("Bus number"), _("Bus start date"), _("Bus fee"), _("Base tuition fee"), _("Tuition discount"),
                _("Notes"), _("Record created")]
        body = []
        for r in rows:
            s = r["s"]
            body.append([s.code, s.full_name, s.get_gender_display(), s.birth_date, r["age"], str(s.grade)] +
                        ([] if hide["hide_section"] else [str(s.section)]) +
                        [s.get_status_display(), s.guardian_name, s.guardian_relation, s.guardian_phone, s.guardian_phone2,
                         s.guardian_email, s.address, s.admission_date, s.enrollment_date, r["terms"],
                         _("Yes") if s.bus_enabled else _("No"), s.bus_number, s.bus_start_date,
                         s.bus_due if s.bus_enabled else "", s.base_tuition, s.discount, s.notes, r["created"]])
        return tables_response("student_details.xlsx", [(_("Student details"), head, body)])

    ctx = {"rows": rows, "F": F, "x": extra, "qs": F.querystring(), "year": year, "summary": sorted(summary.items()),
           "count": len(rows), "people": len(seen_codes), "hide_section": hide["hide_section"]}
    ctx.update(filter_choices(request))
    return render(request, "students/details_report.html", ctx)
