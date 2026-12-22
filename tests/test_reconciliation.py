"""The same money shows the same totals everywhere: dashboard, lists, reports, balances, Excel."""
from datetime import timedelta
from decimal import Decimal

from django.urls import reverse

from finance import services as S
from finance.models import CashboxTransfer
from reports import services as R
from core.models import Cashbox
from students.models import Student
from .base import World, TODAY


class Reconciliation(World):
    def test_kpis_match_reports_and_lists(self):
        c = self.login(self.admin)
        k = c.get(reverse("dashboard_widget", args=["kpis"])).json()
        t = S.totals(S.student_balances(Student.objects.filter(status="active")))
        self.assertEqual(t["paid"], Decimal("9000"))
        self.assertIn("9,000.00", [x["d"] for x in k["cards"]])
        r = c.get(reverse("grade_summary"))
        self.assertEqual(r.context["tot"]["paid"], t["paid"])
        self.assertEqual(r.context["tot"]["expected"], t["expected"])
        lst = c.get(reverse("student_list"))
        self.assertEqual(lst.status_code, 200)

    def test_cashbox_totals_everywhere(self):
        CashboxTransfer.objects.create(date=TODAY, from_box=self.till_ar, to_box=self.safe, amount=Decimal("1000"), created_by=self.admin)
        boxes = list(Cashbox.objects.filter(is_active=True))
        total = sum((r["balance"] for r in S.cashbox_balances(boxes)), Decimal("0"))
        # 3000 + 1000 cash in till AR, 5000 bank, minus 400 + 1000 expenses; the transfer nets to zero
        self.assertEqual(total, Decimal("7600"))
        c = self.login(self.admin)
        rep = c.get(reverse("cashbox_balances"))
        self.assertEqual(rep.context["total"], total)
        bal = c.get(reverse("balances"), {"from": str(TODAY - timedelta(days=5)), "to": str(TODAY)})
        self.assertEqual(bal.context["btot"]["closing"], total)
        w = c.get(reverse("dashboard_widget", args=["cashboxes"])).json()
        self.assertEqual(w["total"], "7,600.00")
        self.assertEqual(S.cashbox_balance(self.till_ar), Decimal("2600"))
        self.assertEqual(S.cashbox_balance(self.safe), Decimal("1000"))

    def test_ledger_closing_equals_balance(self):
        _o, rows, closing, _t = S.ledger("cashbox", self.till_ar, TODAY - timedelta(days=30), TODAY)
        self.assertEqual(closing, S.cashbox_balance(self.till_ar))
        self.assertEqual(len(rows), 3)

    def test_void_receivable_leaves_every_total(self):
        before = S.cashbox_balance(self.till_ar)
        c = self.login(self.admin)
        r = c.post(reverse("payment_void", args=[self.p1.pk]), {"reason": "typo"})
        self.assertEqual(r.status_code, 302)
        self.p1.refresh_from_db()
        self.assertTrue(self.p1.is_void)
        self.assertEqual(S.cashbox_balance(self.till_ar), before - Decimal("3000"))
        row = [x for x in S.student_balances([self.s1]) if x["student"] == self.s1][0]
        self.assertEqual(row["paid"], Decimal("0"))

    def test_income_expenses_report_reconciles(self):
        c = self.login(self.admin)
        r = c.get(reverse("financial_report", args=["yearly"]))
        d, rv = r.context["data"], r.context["rv"]
        self.assertEqual(d["income"], Decimal("9000"))
        self.assertEqual(d["expenses"], Decimal("1400"))
        self.assertEqual(rv["income"] - rv["expenses"], d["net"])
        self.assertEqual(sum(x["expenses"] for x in rv["rows"]) + rv["unlinked"], d["expenses"])
