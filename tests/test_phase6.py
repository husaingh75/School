"""Optional sign-in lockout, void-only receivables, and the Excel export / import fixes."""
from io import BytesIO

from django.core.cache import cache
from django.test import override_settings
from openpyxl import load_workbook

from core import appearance, excel
from core.models import AcademicTerm, SchoolSettings
from finance.models import Advance, AdvanceSettlement, Expense, Payment
from students.models import Student, StudentTermLink

from .base import World, D, TODAY, perms

HOST = {"HTTP_HOST": "localhost"}


def setting(**values):
    s = SchoolSettings.load()
    for k, v in values.items():
        setattr(s, k, v)
    s.save()


class LockoutTests(World):
    def tries(self, n, password="wrong", **extra):
        return [self.client.post("/login/", {"username": "root", "password": password}, **HOST, **extra).status_code for _ in range(n)]

    def test_off_by_default(self):
        self.assertEqual(self.tries(12), [200] * 12)

    def test_locks_after_the_chosen_number_and_blocks_the_right_password_too(self):
        setting(login_lockout=True, login_max_attempts=3)
        self.assertEqual(self.tries(4), [200, 200, 200, 429])
        self.assertEqual(self.tries(1, password="x"), [429])

    def test_typed_address_header_does_not_dodge_the_lock(self):
        setting(login_lockout=True, login_max_attempts=3)
        codes = [self.tries(1, HTTP_X_FORWARDED_FOR=f"10.0.0.{i}")[0] for i in range(5)]
        self.assertEqual(codes[-2:], [429, 429])

    @override_settings(TRUST_PROXY=True)
    def test_behind_a_declared_proxy_each_visitor_is_counted_separately(self):
        setting(login_lockout=True, login_max_attempts=2)
        self.assertEqual(self.tries(3, HTTP_X_FORWARDED_FOR="1.1.1.1, 10.0.0.1")[-1], 429)
        self.assertEqual(self.tries(1, HTTP_X_FORWARDED_FOR="10.0.0.2"), [200])

    def test_admin_sets_it_on_the_settings_screen(self):
        self.login(self.admin)
        r = self.client.post("/settings/cash_control/", {"overdraft_rule": "block", "session_timeout": 0, "backup_keep": 14,
                                                        "login_lockout": "on", "login_max_attempts": 7}, **HOST)
        self.assertEqual(r.status_code, 302)
        s = SchoolSettings.load()
        self.assertEqual((s.login_lockout, s.login_max_attempts, s.allow_receipt_delete), (True, 7, False))


class ReceiptTests(World):
    def test_delete_is_refused_by_default_even_for_the_administrator(self):
        self.login(self.admin)
        self.assertNotContains(self.client.get(f"/finance/receivables/{self.p1.pk}/", **HOST), f"/finance/payments/{self.p1.pk}/delete/")
        self.client.post(f"/finance/payments/{self.p1.pk}/delete/", **HOST)
        self.assertTrue(Payment.objects.filter(pk=self.p1.pk).exists())

    def test_delete_works_when_allowed(self):
        setting(allow_receipt_delete=True)
        self.login(self.admin)
        self.assertContains(self.client.get(f"/finance/receivables/{self.p1.pk}/", **HOST), f"/finance/payments/{self.p1.pk}/delete/")
        self.client.post(f"/finance/payments/{self.p1.pk}/delete/", **HOST)
        self.assertFalse(Payment.objects.filter(pk=self.p1.pk).exists())

    def test_saved_receipt_cannot_move_to_another_number(self):
        self.login(self.admin)
        r = self.client.post(f"/finance/receivables/{self.p1.pk}/edit/", {
            "student": self.s1.pick_label, "date": TODAY.isoformat(), "method": self.cash.pk, "receipt_book": self.book_en.pk,
            "receipt_no": 600, f"amt_{self.tuition.pk}": "3100"}, **HOST)
        self.assertEqual(r.status_code, 302)
        p = Payment.objects.get(pk=self.p1.pk)
        self.assertEqual((p.receipt_book_id, p.receipt_no, p.total), (self.book_ar.pk, 1, D("3100")))


class ExcelTests(World):
    def export(self, user=None):
        buf = BytesIO()
        excel.export_all(user).save(buf)
        buf.seek(0)
        return buf

    def test_receipt_keeps_its_term(self):
        t2 = AcademicTerm.objects.get(year=self.year, number=2)
        StudentTermLink.objects.create(student=self.s1, term=t2)
        t2.is_current = True
        t2.save()
        buf = self.export()
        Payment.objects.filter(pk=self.p1.pk).delete()
        res = excel.run_import(buf, "full", self.admin)
        self.assertEqual(res.errors, [])
        self.assertEqual(Payment.objects.get(receipt_book=self.book_ar, receipt_no=1).term, self.term)

    def test_odd_text_exports_and_returns_as_typed(self):
        Student.objects.filter(pk=self.s1.pk).update(full_name="=1+1", notes="a\x01b")
        buf = self.export()
        ws = load_workbook(buf, data_only=True)["Students"]
        row = next(r for r in ws.iter_rows(values_only=True) if r[0] == "A1")
        self.assertEqual((row[1], row[19]), ("=1+1", "ab"))

    def test_terms_and_categories_can_be_created_by_import(self):
        AcademicTerm.objects.create(year=self.year, number=3, name="Summer")
        buf = self.export()
        AcademicTerm.objects.filter(number=3).delete()
        self.books.delete()
        self.assertEqual(excel.run_import(buf, "full", self.admin).errors, [])
        self.assertEqual(AcademicTerm.objects.get(year=self.year, number=3).name, "Summer")

    def test_identical_settlements_and_lines_survive_and_are_not_doubled(self):
        a = Advance.objects.create(date=TODAY, cashbox=self.till_ar, custodian=self.uar, amount=D("500"))
        for _ in range(2):
            st = AdvanceSettlement.objects.create(advance=a, date=TODAY)
            for _line in range(2):
                Expense.objects.create(date=TODAY, category=self.transport, amount=D("5"), advance=a, settlement=st,
                                       method=self.cash, revenue_item=self.bus, created_by=self.uar)
        numbers = sorted(Expense.objects.filter(advance=a).values_list("number", flat=True))
        buf = self.export()
        self.assertEqual(excel.run_import(buf, "full", self.admin).errors, [])
        self.assertEqual(Expense.objects.filter(advance=a).count(), 4)
        AdvanceSettlement.objects.filter(advance=a).delete()
        buf.seek(0)
        self.assertEqual(excel.run_import(buf, "full", self.admin).errors, [])
        lines = Expense.objects.filter(advance=a)
        self.assertEqual(sorted(lines.values_list("number", flat=True)), numbers)
        self.assertEqual([s.expenses.count() for s in AdvanceSettlement.objects.filter(advance=a)], [2, 2])
        self.assertEqual({(e.revenue_item_id, e.created_by_id) for e in lines}, {(self.bus.pk, self.uar.pk)})

    def test_restricted_user_exports_only_their_section_and_cannot_full_import(self):
        self.uar.user_permissions.add(*perms("core.excel_full"))
        appearance.invalidate()
        r = self.login(self.uar).get("/data/export/", **HOST)
        wb = load_workbook(BytesIO(r.content))
        rows = lambda name: [dict(zip([c.value for c in wb[name][1]], v)) for v in wb[name].iter_rows(min_row=2, values_only=True)]
        self.assertEqual([x["code"] for x in rows("Students")], ["A1", "A2"])
        self.assertEqual({x["student_code"] for x in rows("Payments")}, {"A1", "A2"})
        boxes = {x["name"]: x["opening_balance"] for x in rows("Cashboxes")}
        self.assertNotIn("Till EN", boxes)
        self.assertIsNone(boxes.get(self.safe.name))
        res = excel.run_import(BytesIO(r.content), "full", self.uar)
        self.assertEqual(len(res.errors), 1)
