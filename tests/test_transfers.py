"""Cashbox transfers: overdraft rule, receiving-user confirmation, same-box guard, numbering."""
from decimal import Decimal

from django.urls import reverse

from core import appearance
from core.models import SchoolSettings
from finance import services as S
from finance.models import CashboxTransfer
from .base import World, TODAY


class Transfers(World):
    def post(self, user, **kw):
        data = {"from_box": self.till_ar.pk, "to_box": self.safe.pk, "amount": "100", "date": str(TODAY), "reference": "", "note": ""}
        data.update({k: str(v) for k, v in kw.items()})
        return self.login(user).post(reverse("transfer_list"), data)

    def setting(self, **kw):
        SchoolSettings.load()
        SchoolSettings.objects.filter(pk=1).update(**kw)
        appearance.invalidate()

    def test_overdraft_blocked(self):
        self.setting(overdraft_rule="block")
        r = self.post(self.uar, amount="99999")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(CashboxTransfer.objects.exists())
        self.assertContains(r, "99999", status_code=200)

    def test_overdraft_warn_allows(self):
        self.setting(overdraft_rule="warn")
        r = self.post(self.uar, amount="99999")
        self.assertEqual(r.status_code, 302)
        self.assertLess(S.cashbox_balance(self.till_ar), 0)

    def test_same_box_rejected(self):
        r = self.post(self.uar, to_box=self.till_ar.pk)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(CashboxTransfer.objects.exists())

    def test_confirmation_flow(self):
        self.setting(transfer_confirmation=True)
        self.safe.users.add(self.uen)
        before_src, before_dst = S.cashbox_balance(self.till_ar), S.cashbox_balance(self.safe)
        self.assertEqual(self.post(self.uar, amount="500").status_code, 302)
        t = CashboxTransfer.objects.get()
        self.assertEqual(t.status, "pending")
        self.assertEqual(S.cashbox_balance(self.till_ar), before_src)          # nothing moves while pending
        self.assertEqual(S.pending_out(self.till_ar), Decimal("500"))
        # the sender cannot confirm; a responsible user of the receiving box can
        self.assertEqual(self.login(self.uar).post(reverse("transfer_decide", args=[t.pk, "confirm"])).status_code, 403)
        self.login(self.uen).post(reverse("transfer_decide", args=[t.pk, "confirm"]))
        t.refresh_from_db()
        self.assertEqual(t.status, "confirmed")
        self.assertEqual(S.cashbox_balance(self.till_ar), before_src - 500)
        self.assertEqual(S.cashbox_balance(self.safe), before_dst + 500)

    def test_reject_has_no_effect(self):
        self.setting(transfer_confirmation=True)
        self.post(self.uar, amount="500")
        t = CashboxTransfer.objects.get()
        self.login(self.admin).post(reverse("transfer_decide", args=[t.pk, "reject"]), {"note": "no"})
        t.refresh_from_db()
        self.assertEqual(t.status, "rejected")
        self.assertEqual(S.pending_out(self.till_ar), 0)
        self.assertEqual(self.login(self.admin).get(reverse("transfer_edit", args=[t.pk])).status_code, 302)

    def test_numbering_reuses_gaps(self):
        a = CashboxTransfer.objects.create(date=TODAY, from_box=self.till_ar, to_box=self.safe, amount=1)
        b = CashboxTransfer.objects.create(date=TODAY, from_box=self.till_ar, to_box=self.safe, amount=1)
        self.assertEqual((a.number, b.number), ("TRF-00001", "TRF-00002"))
        a.delete()
        c = CashboxTransfer.objects.create(date=TODAY, from_box=self.till_ar, to_box=self.safe, amount=1)
        self.assertEqual(c.number, "TRF-00001")

    def test_delete_blocked_when_receiver_spent_it(self):
        self.setting(overdraft_rule="block")
        t = CashboxTransfer.objects.create(date=TODAY, from_box=self.till_ar, to_box=self.safe, amount=Decimal("1000"))
        from finance.models import Expense
        Expense.objects.create(date=TODAY, category=self.salaries, amount=Decimal("900"), method=self.cash, cashbox=self.safe)
        self.login(self.admin).post(reverse("transfer_delete", args=[t.pk]))
        self.assertTrue(CashboxTransfer.objects.filter(pk=t.pk).exists())

    def test_audit_trail(self):
        from core.models import AuditLog
        self.post(self.uar, amount="50")
        self.assertTrue(AuditLog.objects.filter(model="finance.CashboxTransfer", action="create").exists())
