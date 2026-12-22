"""Excel: full export -> wipe -> full import gives back the same balances; student template has the section column."""
import io
from decimal import Decimal

from django.urls import reverse
from openpyxl import load_workbook

from core import excel
from core.models import Cashbox
from finance import services as S
from finance.models import Advance, AdvanceSettlement, CashboxTransfer, CashCount, Expense, Payment, StudentCharge
from students.models import Student
from .base import World, TODAY


def snapshot():
    boxes = {b.name: str(S.cashbox_balance(b)) for b in Cashbox.objects.all()}
    stud = {r["student"].code: str(r["balance"]) for r in S.student_balances(Student.objects.all())}
    return boxes, stud, Payment.objects.filter(is_void=True).count()


class ExcelRoundTrip(World):
    def test_round_trip(self):
        CashboxTransfer.objects.create(date=TODAY, from_box=self.till_ar, to_box=self.safe, amount=Decimal("500"), created_by=self.admin)
        CashCount.objects.create(cashbox=self.till_ar, date=TODAY, expected=Decimal("100"), counted=Decimal("90"), difference=Decimal("-10"),
                                 reason="x", adjustment_posted=True)
        Payment.objects.filter(pk=self.p2.pk).update(is_void=True, void_reason="dup")
        before = snapshot()
        buf = io.BytesIO(); excel.export_all().save(buf); buf.seek(0)
        for m in (CashCount, CashboxTransfer, AdvanceSettlement, Expense, Advance, Payment, StudentCharge, Student):
            m.objects.all().delete()
        res = excel.run_import(buf, "full", self.admin)
        self.assertEqual(res.errors, [])
        self.assertEqual(snapshot(), before)
        # importing the same file again changes nothing
        buf.seek(0)
        res = excel.run_import(buf, "full", self.admin)
        self.assertEqual(res.errors, [])
        self.assertEqual(snapshot(), before)

    def test_template_and_scoped_import(self):
        c = self.login(self.uar)
        wb = load_workbook(io.BytesIO(c.get(reverse("data_template", args=["students"])).content))
        self.assertIn("section", [x.value for x in wb["Students"][1]])
        # an AR-only user cannot import into EN, nor overwrite an EN student
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.title = "Students"
        ws.append(excel.STUDENT_COLS)
        ws.append(["N1", "New", "G1"] + [""] * (len(excel.STUDENT_COLS) - 4) + ["EN"])
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        res = excel.run_import(buf, "students", self.uar)
        self.assertTrue(res.errors)
        self.assertFalse(Student.objects.filter(code="N1").exists())
        ws.delete_rows(2); ws.append(["E1", "Hijack", "G1"]); buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        res = excel.run_import(buf, "students", self.uar)
        self.assertTrue(res.errors)
        self.s3.refresh_from_db()
        self.assertEqual(self.s3.full_name, "Student E1")
        ws.delete_rows(2); ws.append(["N2", "Mine", "G1"]); buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        res = excel.run_import(buf, "students", self.uar)
        self.assertEqual(res.errors, [])
        self.assertEqual(Student.objects.get(code="N2").section, self.ar)
