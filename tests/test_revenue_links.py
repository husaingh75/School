"""Expense ↔ revenue item links, defaults, the bulk assign tool and the Income & expenses report."""
from decimal import Decimal

from django.urls import reverse

from finance.models import Expense
from reports import services as R
from .base import World, TODAY


class RevenueLinks(World):
    def test_default_from_item_then_category(self):
        self.transport.linked_revenue.add(self.books)
        self.assertEqual(self.diesel.default_revenue_item(), self.books)
        self.diesel.revenue_items.add(self.bus)
        self.assertEqual(self.diesel.default_revenue_item(), self.bus)

    def test_new_expense_takes_default_but_can_override(self):
        self.diesel.revenue_items.add(self.bus)
        c = self.login(self.admin)
        base = {"category": self.transport.pk, "item": self.diesel.pk, "method": self.bank.pk, "cashbox": self.bank_box.pk,
                "date": str(TODAY), "amount": "70"}
        c.post(reverse("expense_page"), dict(base, revenue_item=""))          # empty -> default from the links
        self.assertEqual(Expense.objects.get(amount=70).revenue_item, self.bus)
        c.post(reverse("expense_page"), dict(base, amount="71", revenue_item=self.books.pk))   # overridden
        self.assertEqual(Expense.objects.get(amount=71).revenue_item, self.books)
        from core.models import ExpenseItem
        teachers = ExpenseItem.objects.create(category=self.salaries, name="Teachers")
        c.post(reverse("expense_page"), dict(base, amount="72", item=teachers.pk, category=self.salaries.pk, revenue_item=""))
        self.assertIsNone(Expense.objects.get(amount=72).revenue_item)         # nothing linked -> stays unlinked

    def test_bulk_assign_tool(self):
        self.diesel.revenue_items.add(self.bus)
        c = self.login(self.admin)
        r = c.post(reverse("settings", args=["revenue_links"]), {"action": "preview", "mode": "default", "only_unlinked": "on"})
        self.assertEqual(r.context["preview"]["count"], 1)                   # e1 (diesel); e2 has no link to use
        c.post(reverse("settings", args=["revenue_links"]), {"action": "apply", "mode": "default", "only_unlinked": "on"})
        self.e1.refresh_from_db()
        self.assertEqual(self.e1.revenue_item, self.bus)

    def test_links_screen_saves(self):
        c = self.login(self.admin)
        c.post(reverse("settings", args=["revenue_links"]), {"action": "links", f"cat_{self.transport.pk}": [self.bus.pk],
                                                              f"item_{self.diesel.pk}": [self.bus.pk, self.books.pk]})
        self.assertEqual(list(self.transport.linked_revenue.all()), [self.bus])
        self.assertEqual(self.diesel.revenue_items.count(), 2)

    def test_income_expenses_by_revenue_item(self):
        Expense.objects.filter(pk=self.e1.pk).update(revenue_item=self.bus)
        from finance.models import PaymentAllocation
        allocs = PaymentAllocation.objects.valid()
        rv = R.revenue_vs_expenses(allocs, Expense.objects.all())
        rows = {r["item"].pk: r for r in rv["rows"]}
        self.assertEqual(rows[self.bus.pk]["income"], Decimal("1000"))
        self.assertEqual(rows[self.bus.pk]["expenses"], Decimal("400"))
        self.assertEqual(rows[self.bus.pk]["net"], Decimal("600"))
        self.assertEqual(rows[self.bus.pk]["margin"], Decimal("60"))
        self.assertEqual(rv["unlinked"], Decimal("1000"))
        self.assertEqual(rv["net"], Decimal("9000") - Decimal("1400"))
        r = self.login(self.admin).get(reverse("financial_report", args=["yearly"]), {"revenue": self.bus.pk})
        self.assertEqual(r.context["data"]["income"], Decimal("1000"))
        self.assertEqual(r.context["data"]["expenses"], Decimal("400"))

    def test_budget_vs_actual(self):
        self.transport.monthly_budget = Decimal("300"); self.transport.save()
        b = R.budget_vs_actual(Expense.objects.all(), TODAY.replace(day=1), TODAY)
        self.assertEqual(b[0]["budget"], Decimal("300"))
        self.assertEqual(b[0]["actual"], Decimal("400"))
        self.assertEqual(b[0]["variance"], Decimal("-100"))
