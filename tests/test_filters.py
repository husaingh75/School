"""Multi-select filters: one parser, repeated or comma values, totals and exports follow the filter."""
from django.http import QueryDict
from django.urls import reverse

from core.filters import ids, strs
from .base import World


class Filters(World):
    def test_parser(self):
        q = QueryDict("grade=1&grade=3,4&grade=x&grade=3&s=a,b")
        self.assertEqual(ids(q, "grade"), [1, 3, 4])
        self.assertEqual(strs(q, "s", {"a"}), ["a"])
        self.assertEqual(ids(QueryDict(""), "grade"), [])

    def test_multi_grade_filter_and_totals(self):
        c = self.login(self.admin)
        r = c.get(reverse("student_list") + f"?grade={self.g1.pk}&grade={self.g2.pk}")
        self.assertEqual(r.context["page"].paginator.count, 3)
        r = c.get(reverse("student_list") + f"?grade={self.g2.pk}")
        self.assertEqual(r.context["page"].paginator.count, 1)
        r = c.get(reverse("student_list") + f"?section={self.ar.pk}&section={self.en.pk}")
        self.assertEqual(r.context["page"].paginator.count, 3)

    def test_receivables_filter_total(self):
        c = self.login(self.admin)
        r = c.get(reverse("payment_list") + f"?method={self.cash.pk}")
        self.assertEqual(r.context["totals"]["amount"], 4000)
        r = c.get(reverse("payment_list") + f"?method={self.cash.pk}&method={self.bank.pk}")
        self.assertEqual(r.context["totals"]["amount"], 9000)
        r = c.get(reverse("payment_list") + f"?category={self.bus.pk}")
        self.assertEqual(r.context["totals"]["amount"], 1000)

    def test_ms_component_renders(self):
        r = self.login(self.admin).get(reverse("student_list") + f"?grade={self.g1.pk}")
        self.assertContains(r, "data-ms")
        self.assertContains(r, f'value="{self.g1.pk}" checked')
