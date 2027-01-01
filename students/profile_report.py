"""Details report of ONE student (opened from the Edit student screen): personal, guardian, dates, bus, terms and ledgers."""
from datetime import date

from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render

from core.models import AcademicTerm, AcademicYear
from finance.services import student_balances
from .details_report import _age, _terms_label
from .views import scoped_student


@login_required
@permission_required("students.view_student", raise_exception=True)
def student_profile(request, pk):
    s = scoped_student(request, pk)
    ledgers = list(s.ledgers())                       # every term ledger (Student row) of this student number
    # academic year of the "terms attended" line: this record's year
    year = (s.term.year if s.term_id else None) or s.academic_year or AcademicYear.current()
    year_terms = list(AcademicTerm.objects.filter(year=year).order_by("number")) if year else []
    ids = set()
    for l in ledgers:
        ids.add(l.term_id)
        ids |= {lk.term_id for lk in l.term_links.all()}
    terms_label, _nums = _terms_label(ids, year_terms)
    ledger_rows = student_balances(ledgers)
    for r, l in zip(ledger_rows, ledgers):
        r["label"] = l.ledger_label or "—"
        r["current"] = l.pk == s.pk
    return render(request, "students/profile_report.html", {
        "s": s, "age": _age(s.birth_date, date.today()), "year": year, "terms_label": terms_label or "—",
        "ledger_rows": ledger_rows, "charges": s.charges.select_related("category").order_by("date", "id"),
        "shared": s.term_links.exists(), "rolled_from": s.rolled_from})
