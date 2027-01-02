"""Every page opens (no server error) in Arabic and English, light and dark, for the administrator and a restricted user;
prints and Excel exports open too."""
from django.urls import reverse

from finance.models import CashboxTransfer, CashCount
from .base import World, TODAY


class Smoke(World):
    def urls(self):
        t = CashboxTransfer.objects.create(date=TODAY, from_box=self.till_ar, to_box=self.safe, amount=10, created_by=self.admin)
        cc = CashCount.objects.create(cashbox=self.till_ar, date=TODAY, expected=0, counted=0, difference=0)
        R = reverse
        pages = [R("dashboard"), R("student_list"), R("student_list") + "?print=1", R("student_list") + "?export=xlsx", R("student_new"),
                 R("student_edit", args=[self.s1.pk]), R("student_statement", args=[self.s1.pk]),
                 R("student_statement", args=[self.s1.pk]) + "?letter=1", R("bulk_statements"), R("bus_review"),
                 R("book_list"), R("payment_list"), R("payment_list") + "?print=1", R("payment_list") + "?export=xlsx", R("payment_new"),
                 R("payment_detail", args=[self.p1.pk]), R("payment_detail", args=[self.p1.pk]) + "?size=half",
                 R("expense_page"), R("expense_page") + "?print=1", R("expense_page") + "?export=xlsx", R("expense_edit", args=[self.e1.pk]),
                 R("transfer_list"), R("transfer_list") + "?print=1", R("transfer_list") + "?export=xlsx", R("transfer_edit", args=[t.pk]),
                 R("advance_list"), R("advance_new"), R("balances"), R("balances") + "?export=xlsx",
                 R("balance_details") + f"?account=cashbox:{self.till_ar.pk}", R("cashbox_list"), R("cash_count", args=[self.till_ar.pk]),
                 R("day_sheet", args=[self.till_ar.pk]), R("day_sheet", args=[self.till_ar.pk]) + "?export=xlsx",
                 R("cashbox_balances"), R("cashbox_balances") + "?export=xlsx", R("count_report"), R("count_report") + "?export=xlsx",
                 R("cashier_performance"), R("cashier_performance") + "?export=xlsx",
                 R("summary_report", args=["daily"]), R("summary_report", args=["monthly"]), R("summary_report", args=["yearly"]),
                 R("summary_report", args=["yearly"]) + "?export=xlsx", R("arrears_report"), R("arrears_report") + "?export=xlsx",
                 R("grade_summary"), R("grade_summary") + "?by=section", R("financial_report", args=["monthly"]),
                 R("financial_report", args=["yearly"]), R("financial_report", args=["yearly"]) + "?export=xlsx",
                 R("data"), R("profile")]
        admin_only = [R("settings", args=[t_]) for t_ in ("general", "appearance", "cash_control", "years", "terms", "sections", "grades",
                                                           "fee_schedules", "methods", "categories", "expense_items", "revenue_links",
                                                           "cashiers", "cashboxes", "users")]
        admin_only += [R("settings", args=["users"]) + f"?edit={self.uar.pk}", R("settings", args=["cashboxes"]) + f"?edit={self.safe.pk}",
                       R("roles"), R("role_new"), R("user_permissions", args=[self.uar.pk]), R("audit_log"), R("audit_log") + "?export=xlsx",
                       R("backup"), R("data_export"), R("data_template", args=["students"]), R("data_template", args=["payments"])]
        return pages, admin_only, cc

    def test_every_page(self):
        pages, admin_only, _cc = self.urls()
        widgets = [reverse("dashboard_widget", args=[k]) for k in ("kpis", "today", "mtd", "cashboxes", "trend", "ageing", "revenue_cat",
                                                                    "expense_cat", "rate_grade", "rate_section", "bus_summary", "debtors",
                                                                    "latest_payments", "latest_expenses")]
        for user, extra in ((self.admin, admin_only + widgets), (self.uar, []), (self.uhide, [])):
            c = self.login(user)
            for lang in ("ar", "en"):
                for theme in ("light", "dark"):
                    c.cookies["django_language"] = lang
                    c.cookies["theme"] = theme
                    for url in pages + extra:
                        r = c.get(url)
                        self.assertIn(r.status_code, (200, 302, 403, 404), f"{user} {lang} {theme} {url} -> {r.status_code}")
                        if user.is_superuser:
                            self.assertEqual(r.status_code, 200, f"{lang} {theme} {url} -> {r.status_code}")

    def test_restricted_user_sees_own_pages(self):
        c = self.login(self.uar)
        for name in ("dashboard", "student_list", "payment_list", "expense_page", "cashbox_list", "arrears_report", "transfer_list"):
            self.assertEqual(c.get(reverse(name)).status_code, 200, name)
        self.assertEqual(c.get(reverse("audit_log")).status_code, 403)
        self.assertEqual(c.get(reverse("settings", args=["users"])).status_code, 403)
