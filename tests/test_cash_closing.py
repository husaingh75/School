"""Daily cash count: expected vs counted, adjustment posting, day lock, reopen permission, locked period."""
from datetime import timedelta
from decimal import Decimal

from django.urls import reverse

from core import appearance
from core.models import SchoolSettings
from finance import services as S
from finance.models import CashCount, Expense
from .base import World, TODAY, perms


class CashClosing(World):
    def close(self, user, counted, reason="", day=TODAY):
        return self.login(user).post(reverse("cash_count", args=[self.till_ar.pk]), {"date": str(day), "counted": str(counted), "reason": reason})

    def test_shortage_needs_reason_and_posts_adjustment(self):
        expected = S.cashbox_balance(self.till_ar, TODAY)
        r = self.close(self.uar, expected - 50)
        self.assertEqual(r.status_code, 200)                    # reason missing
        self.assertFalse(CashCount.objects.exists())
        self.close(self.uar, expected - 50, "missing coins")
        c = CashCount.objects.get()
        self.assertEqual(c.difference, Decimal("-50"))
        self.assertEqual(S.cashbox_balance(self.till_ar), expected - 50)   # book balance follows the counted cash

    def test_closed_day_locks_entries(self):
        self.close(self.uar, S.cashbox_balance(self.till_ar, TODAY))
        r = self.login(self.uar).post(reverse("expense_page"), {"category": self.transport.pk, "item": self.diesel.pk, "method": self.cash.pk,
                                                               "cashbox": self.till_ar.pk, "date": str(TODAY), "amount": "10"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Expense.objects.filter(amount=10).count(), 0)

    def test_reopen_needs_permission(self):
        self.close(self.uar, S.cashbox_balance(self.till_ar, TODAY))
        c = CashCount.objects.get()
        self.assertEqual(self.login(self.uar).post(reverse("cash_reopen", args=[c.pk]), {"reason": "x"}).status_code, 403)
        self.uar.user_permissions.add(*perms("finance.reopen_cashcount"))
        self.login(self.uar).post(reverse("cash_reopen", args=[c.pk]), {"reason": "late receipt"})
        c.refresh_from_db()
        self.assertEqual(c.status, "reopened")

    def test_cannot_close_future(self):
        self.close(self.uar, 0, "x", day=TODAY + timedelta(days=1))
        self.assertFalse(CashCount.objects.exists())

    def test_locked_period(self):
        from core import locks
        SchoolSettings.load()
        SchoolSettings.objects.filter(pk=1).update(lock_before=TODAY)
        appearance.invalidate()
        data = {"category": self.transport.pk, "item": self.diesel.pk, "method": self.bank.pk, "cashbox": self.bank_box.pk,
                "date": str(TODAY), "amount": "10"}
        self.login(self.uar).post(reverse("expense_page"), data)
        self.assertFalse(Expense.objects.filter(amount=10).exists())
        self.assertIsNotNone(locks.check(self.uar, TODAY))
        self.uar.user_permissions.add(*perms("core.edit_locked_period"))
        u = type(self.uar).objects.get(pk=self.uar.pk)
        self.assertIsNone(locks.check(u, TODAY))

    def test_day_sheet(self):
        r = self.login(self.uar).get(reverse("day_sheet", args=[self.till_ar.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["s"]["closing"], S.cashbox_balance(self.till_ar, TODAY))
