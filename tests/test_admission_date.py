from datetime import date
from decimal import Decimal
from django.test import TestCase
from core.models import AcademicYear, GradeLevel, Section
from finance.services import statement
from students.models import Student


class AdmissionDateTests(TestCase):
    def make(self, **kw):
        g = GradeLevel.objects.first() or GradeLevel.objects.create(name="G1")
        return Student.objects.create(code="T1", full_name="T", grade=g, guardian_name="x", base_tuition=Decimal("1000"),
                                      discount=Decimal("100"), **kw)

    def test_statement_uses_admission_date(self):
        s = self.make(enrollment_date=date(2026, 9, 15), admission_date=date(2026, 7, 1))
        rows, _ = statement(s)
        self.assertTrue(all(r["date"] == date(2026, 7, 1) for r in rows))
        self.assertEqual(s.enrollment_date, date(2026, 9, 15))

    def test_old_records_fall_back(self):
        s = self.make(enrollment_date=date(2026, 9, 15))
        self.assertEqual(s.admission_date, date(2026, 9, 15))

    def test_default_rule(self):
        start = date(2026, 9, 1)
        self.assertEqual(Student.default_dates(date(2026, 7, 1), start), (date(2026, 7, 1), start))
        self.assertEqual(Student.default_dates(date(2026, 9, 5), start), (date(2026, 9, 5), date(2026, 9, 5)))

    def test_bus_may_precede_enrollment(self):
        s = self.make(enrollment_date=date(2026, 9, 15), bus_enabled=True, bus_fee=Decimal("50"), bus_start_date=date(2026, 8, 1))
        s.full_clean_ok = s.clean()
        self.assertEqual(s.bus_start_date, date(2026, 8, 1))
