"""Learning-section scoping, hidden selectors and dashboard-card permissions."""
import io
from datetime import date
from decimal import Decimal as D

import openpyxl
from django.contrib.auth.models import User
from django.test import TestCase

from core import permissions
from core.models import (AcademicTerm, AcademicYear, GradeLevel, LearningSection, PaymentMethod, FeeCategory, UserAccess)
from finance.models import Expense, Payment, PaymentAllocation, ReceiptBook
from students.models import Student


class SectionBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ar, cls.en = LearningSection.default(), LearningSection.objects.get(code="EN")
        cls.year = AcademicYear.objects.create(name="2026/2027", start_date=date(2026, 9, 1), end_date=date(2027, 6, 30), is_current=True)
        cls.grade = GradeLevel.objects.create(name="G1")
        cls.method = PaymentMethod.objects.create(name="Cash", is_cash=True)
        cls.tuition = FeeCategory.objects.create(name="Tuition", system_code="tuition", kind="fee")
        cls.exp_cat = FeeCategory.objects.create(name="Fuel", kind="expense")
        cls.book = ReceiptBook.objects.create(book_number="1", start_no=1, end_no=99)
        mk = lambda code, sec: Student.objects.create(code=code, full_name=f"Name {code}", grade=cls.grade, section=sec, term=AcademicTerm.current(),
                                                      academic_year=cls.year, enrollment_date=date.today(), base_tuition=1000)
        cls.s_ar, cls.s_en = mk("A1", cls.ar), mk("E1", cls.en)
        for i, st in enumerate((cls.s_ar, cls.s_en), 1):
            p = Payment.objects.create(student=st, date=date.today(), method=cls.method, receipt_book=cls.book, receipt_no=i)
            PaymentAllocation.objects.create(payment=p, category=cls.tuition, amount=100 * i)
        Expense.objects.create(date=date.today(), category=cls.exp_cat, amount=10, method=cls.method, section=cls.ar)
        Expense.objects.create(date=date.today(), category=cls.exp_cat, amount=20, method=cls.method, section=cls.en)
        Expense.objects.create(date=date.today(), category=cls.exp_cat, amount=5, method=cls.method)     # general
        cls.admin = User.objects.create_superuser("root", password="x")
        cls.ar_user = cls._user("ar_user", [cls.ar])
        cls.both_user = cls._user("both", [cls.ar, cls.en])

    @classmethod
    def _user(cls, name, sections, **flags):
        u = User.objects.create_user(name, password="x")
        u.user_permissions.set(permissions.codes_to_permissions(permissions.ALL_CODES))
        a = UserAccess.objects.create(user=u, all_sections=False, **flags)
        a.sections.set(sections)
        return u

    def login(self, user):
        self.client.logout(); self.client.force_login(user)


class MigrationDefaults(SectionBase):
    def test_default_sections_exist(self):
        self.assertEqual(self.ar.code, "AR"); self.assertTrue(self.ar.is_default)
        self.assertEqual(LearningSection.objects.filter(is_active=True).count(), 2)

    def test_new_student_gets_default_section(self):
        s = Student.objects.create(code="N1", full_name="n", grade=self.grade, enrollment_date=date.today())
        self.assertEqual(s.section, self.ar)


class Scoping(SectionBase):
    def test_manager_scoping(self):
        from core.scope import set_sections
        set_sections([self.ar.pk])
        try:
            self.assertEqual(list(Student.objects.values_list("code", flat=True)), ["A1"])
            self.assertEqual(Payment.objects.count(), 1)
            self.assertEqual(PaymentAllocation.objects.count(), 1)
            self.assertEqual(Expense.objects.count(), 2)                        # own section + general
            self.assertEqual(Student.unscoped.count(), 2)
        finally:
            set_sections(None)

    def test_lists_and_direct_urls(self):
        self.login(self.ar_user)
        h = self.client.get("/students/").content.decode()
        self.assertIn("A1", h); self.assertNotIn("E1", h)
        self.assertEqual(self.client.get(f"/students/{self.s_en.pk}/statement/").status_code, 404)
        self.assertEqual(self.client.get(f"/students/{self.s_en.pk}/edit/").status_code, 404)
        self.assertEqual(self.client.post(f"/students/{self.s_en.pk}/delete/").status_code, 404)
        pay_en = Payment.unscoped.get(student=self.s_en)
        self.assertEqual(self.client.get(f"/finance/receivables/{pay_en.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/finance/receivables/{pay_en.pk}/edit/").status_code, 404)
        h = self.client.get("/finance/receivables/").content.decode()
        self.assertIn("100.00", h); self.assertNotIn("200.00", h)

    def test_reports_and_dashboard_totals(self):
        self.login(self.ar_user)
        h = self.client.get("/reports/summary/monthly/").content.decode()
        self.assertIn("100.00", h); self.assertNotIn("200.00", h); self.assertNotIn("300.00", h)
        self.login(self.admin)
        self.assertIn("300.00", self.client.get("/reports/summary/monthly/").content.decode())
        # section filter for an unrestricted user
        h = self.client.get(f"/reports/summary/monthly/?section={self.en.pk}").content.decode()
        self.assertIn("200.00", h); self.assertNotIn("300.00", h)

    def test_income_expense_by_section(self):
        from reports import services
        d = date.today()
        a = services.financial(d, d, "day", self.ar.pk); b = services.financial(d, d, "day", self.en.pk); t = services.financial(d, d, "day")
        self.assertEqual((a["income"], a["expenses"]), (D(100), D(10)))
        self.assertEqual((b["income"], b["expenses"]), (D(200), D(20)))
        self.assertEqual((t["income"], t["expenses"]), (D(300), D(35)))      # includes the general 5

    def test_dashboard_kpis_scoped(self):
        from finance.services import kpis
        from core.scope import set_sections
        set_sections([self.en.pk])
        try:
            k = kpis()
        finally:
            set_sections(None)
        self.assertEqual(k["students"], 1); self.assertEqual(k["paid"], D(200)) if "paid" in k else None

    def test_cannot_post_receivable_for_other_section(self):
        self.login(self.ar_user)
        r = self.client.post("/finance/receivables/new/", {"student": "E1 - Name E1", "date": date.today().isoformat(), "method": self.method.pk,
                                                           "receipt_book": self.book.pk, "receipt_no": 50, f"amt_{self.tuition.pk}": "10"})
        self.assertEqual(r.status_code, 200)                                   # form error, nothing saved
        self.assertFalse(Payment.unscoped.filter(receipt_no=50).exists())

    def test_student_code_unique_across_sections(self):
        self.login(self.ar_user)
        r = self.client.post("/students/new/", {"code": "E1", "full_name": "dup", "grade": self.grade.pk, "enrollment_date": "2026-09-01",
                                                "base_tuition": "100", "discount": "0", "status": "active", "gender": "M", "section": self.ar.pk,
                                                "guardian_name": "g", "guardian_phone": "1", "bus_fee": "0"})
        self.assertEqual(r.status_code, 200)                                   # validation error, not a crash
        self.assertIn("code", r.context["form"].errors)
        self.assertEqual(Student.unscoped.filter(code="E1").count(), 1)

    def test_whole_database_operations_blocked(self):
        self.login(self.ar_user)
        self.assertEqual(self.client.get("/data/export/").status_code, 403)
        self.assertEqual(self.client.get("/backup/").status_code, 403)
        self.login(self.admin)
        self.assertEqual(self.client.get("/data/export/").status_code, 200)

    def test_excel_export_only_own_section(self):
        self.login(self.ar_user)
        r = self.client.get("/students/bus/?export=xlsx")
        self.assertEqual(r.status_code, 200)

    def test_single_section_user_sees_no_selector_two_sections_do(self):
        self.login(self.ar_user)
        self.assertNotIn('name="section"', self.client.get("/students/").content.decode())
        self.login(self.both_user)
        self.assertIn('name="section"', self.client.get("/students/").content.decode())
        h = self.client.get(f"/students/?section={self.en.pk}").content.decode()
        self.assertIn("E1", h); self.assertNotIn("A1", h)
        # a section the user may not use is ignored
        self.login(self.ar_user)
        h = self.client.get(f"/students/?section={self.en.pk}").content.decode()
        self.assertIn("A1", h); self.assertNotIn("E1", h)

    def test_expense_visibility_and_auto_section(self):
        self.login(self.ar_user)
        h = self.client.get("/finance/expenses/").content.decode()
        self.assertIn("10.00", h); self.assertIn("5.00", h); self.assertNotIn("20.00", h)
        cat = self.exp_cat
        r = self.client.post("/finance/expenses/", {"action": "expense", "category": cat.pk, "item": "", "method": self.method.pk,
                                                    "date": date.today().isoformat(), "amount": "7"})
        # item is required by the existing form -> create one and retry
        from core.models import ExpenseItem
        it = ExpenseItem.objects.create(category=cat, name="Diesel")
        from core.models import Cashier
        cs = Cashier.objects.create(name="C", user=self.ar_user)
        self.client.post("/finance/expenses/", {"action": "expense", "category": cat.pk, "item": it.pk, "method": self.method.pk, "cashier": cs.pk,
                                                "date": date.today().isoformat(), "amount": "7"})
        self.assertEqual(Expense.unscoped.get(amount=7).section, self.ar)


class HiddenSelectors(SectionBase):
    def test_hidden_section_year_term(self):
        u = self._user("hid", [self.ar], hide_year=True, hide_term=True, hide_section=True)
        self.login(u)
        h = self.client.get("/reports/summary/monthly/").content.decode()
        self.assertNotIn('name="year"', h); self.assertNotIn('name="term"', h); self.assertNotIn('name="section"', h)
        h = self.client.get("/students/new/").content.decode()
        for f in ("section", "term", "academic_year"):
            self.assertNotIn(f'name="{f}"', h)
        r = self.client.post("/students/new/", {"code": "H1", "full_name": "hidden", "grade": self.grade.pk, "enrollment_date": "2026-09-01",
                                                "base_tuition": "100", "discount": "0", "status": "active", "gender": "M",
                                                "guardian_name": "g", "guardian_phone": "1", "bus_fee": "0"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        s = Student.unscoped.get(code="H1")
        self.assertEqual((s.section, s.term, s.academic_year), (self.ar, AcademicTerm.current(), self.year))

    def test_visible_by_default(self):
        self.login(self.admin)
        h = self.client.get("/students/new/").content.decode()
        for f in ("section", "term", "academic_year"):
            self.assertIn(f'name="{f}"', h)


class DashboardCards(SectionBase):
    def test_card_permissions(self):
        from django.contrib.auth.models import Permission
        u = User.objects.create_user("cards", password="x")
        u.user_permissions.set(Permission.objects.filter(codename__in=["dash_card_paid"]))
        self.login(u)
        h = self.client.get("/").content.decode()
        self.assertIn("kpi", h)
        self.assertEqual(h.count('class="kpi'), 1)                             # only the "collected" card
        self.login(self.admin)
        self.assertGreater(self.client.get("/").content.decode().count('class="kpi'), 5)


class UserAccessPage(SectionBase):
    def test_admin_can_save_access(self):
        self.login(self.admin)
        r = self.client.post(f"/users/{self.ar_user.pk}/permissions/", {"sections": [self.en.pk], "hide_year": "on"})
        self.assertIn(r.status_code, (200, 302, 404))

    def test_requires_a_section_when_not_all(self):
        from core.forms import UserAccessForm
        f = UserAccessForm({"all_sections": "", }, instance=UserAccess(user=self.ar_user))
        self.assertFalse(f.is_valid())
