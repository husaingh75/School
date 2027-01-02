"""python manage.py seed  -> default settings, roles, categories, admin user (admin/admin123)."""
from datetime import date
from django.contrib.auth.models import User, Group, Permission
from django.core.management.base import BaseCommand
from core.models import SchoolSettings, AcademicYear, GradeLevel, PaymentMethod, FeeCategory, ExpenseItem, RoleAccess, UserAccess

def P(app, model, *acts):
    return [f"{app}.{a}_{model}" for a in acts]


DASH = [f"core.{c}" for c in ("dash_kpis", "dash_students", "dash_bus", "dash_payments", "dash_expenses", "dash_debtors",
                               "dash_cashboxes", "dash_today", "dash_mtd", "dash_trend", "dash_revenue_cat", "dash_expense_cat",
                               "dash_rate_grade", "dash_rate_section", "dash_bus_summary", "dash_ageing")]
REPORTS = [f"reports.{c}" for c in ("view_report_daily", "view_report_monthly", "view_report_yearly",
                                     "view_report_grades", "view_report_arrears", "view_report_financial",
                                     "view_report_cashboxes", "view_report_transfers", "view_report_cashcounts",
                                     "view_report_cashier_perf", "view_report_day_sheet")]
VIEW_ALL = (P("students", "student", "view") + P("finance", "payment", "view") + P("finance", "receiptbook", "view")
            + P("finance", "studentcharge", "view") + P("finance", "expense", "view") + P("finance", "cashboxtransfer", "view")
            + P("finance", "advance", "view") + P("finance", "advancesettlement", "view") + P("finance", "cashcount", "view")
            + P("core", "cashbox", "view") + P("core", "section", "view") + P("core", "feeschedule", "view"))
ROLES = {   # role -> exact permission codes (only applied when the role is first created)
    "Accountant": (DASH + REPORTS + ["core.view_balances"] + P("students", "student", "view")
                   + ["core.view_financial_results", "core.view_cashbox_balances"]
                   + P("finance", "account", "view", "add", "change", "delete", "print", "export")
                   + P("finance", "revenuesource", "view", "add", "change", "delete", "print", "export")
                   + P("finance", "revenueentry", "view", "add", "change", "print", "export")
                   + P("finance", "party", "view", "add", "change", "delete", "print", "export")
                   + P("finance", "invoice", "view", "add", "change", "delete", "print", "export")
                   + P("finance", "invoicenote", "view", "add", "change", "delete", "print", "export")
                   + P("finance", "partypayment", "view", "add", "change", "delete", "print", "export")
                   + ["reports.view_report_party_balances", "reports.view_report_party_statement",
                      "reports.view_report_revenue_sources", "reports.view_report_invoice_ageing",
                      "reports.view_report_account_ledger", "reports.print_report_party_balances",
                      "reports.export_report_party_balances", "reports.print_report_party_statement",
                      "reports.export_report_party_statement", "reports.print_report_revenue_sources",
                      "reports.export_report_revenue_sources", "reports.print_report_invoice_ageing",
                      "reports.export_report_invoice_ageing", "reports.print_report_account_ledger",
                      "reports.export_report_account_ledger"]
                   + P("finance", "payment", "view", "add", "change") + P("finance", "receiptbook", "view")
                   + P("finance", "studentcharge", "view", "add", "change") + P("finance", "expense", "view", "add", "change")
                   + P("finance", "cashboxtransfer", "view", "add", "change") + ["finance.confirm_cashboxtransfer"]
                   + P("finance", "advance", "view", "add", "change") + P("finance", "advancesettlement", "view", "add", "change")
                   + P("finance", "cashcount", "view", "add") + P("core", "cashbox", "view")),
    "Collector": (["core.dash_students", "core.view_own_cashbox_balances"] + P("students", "student", "view") + P("finance", "receiptbook", "view")
                  + P("finance", "payment", "add") + P("finance", "cashcount", "add") + ["reports.view_report_day_sheet"]),
    "Registrar": (["core.dash_students", "core.dash_bus"] + P("students", "student", "view", "add", "change")
                  + P("finance", "studentcharge", "view", "add", "change") + P("core", "gradelevel", "view")),
    # read-only: sees every screen and report, changes nothing
    "Auditor": DASH + REPORTS + VIEW_ALL + ["core.view_balances", "core.view_audit", "core.view_financial_results",
                                             "core.view_cashbox_balances"]
              + P("finance", "account", "view", "print", "export") + P("finance", "revenuesource", "view", "print", "export")
              + P("finance", "revenueentry", "view", "print", "export") + P("finance", "party", "view")
              + P("finance", "invoice", "view", "print", "export") + P("finance", "invoicenote", "view", "print", "export")
              + P("finance", "partypayment", "view", "print", "export")
              + ["reports.view_report_party_balances", "reports.view_report_party_statement",
                 "reports.view_report_revenue_sources", "reports.view_report_invoice_ageing",
                 "reports.view_report_account_ledger", "reports.print_report_party_balances",
                 "reports.export_report_party_balances", "reports.print_report_party_statement",
                 "reports.export_report_party_statement", "reports.print_report_revenue_sources",
                 "reports.export_report_revenue_sources", "reports.print_report_invoice_ageing",
                 "reports.export_report_invoice_ageing", "reports.print_report_account_ledger",
                 "reports.export_report_account_ledger"],
}


class Command(BaseCommand):
    def handle(self, *a, **kw):
        SchoolSettings.load()
        if not AcademicYear.objects.exists():
            y = date.today().year
            AcademicYear.objects.create(name=f"{y}/{y+1}", start_date=date(y, 9, 1), end_date=date(y+1, 6, 30), is_current=True)
        if not GradeLevel.objects.exists():
            for i, (ar, en) in enumerate([("رياض الأطفال", "Kindergarten"), ("الصف الأول", "Grade 1"),
                                          ("الصف الثاني", "Grade 2"), ("الصف الثالث", "Grade 3")], 1):
                GradeLevel.objects.create(name=ar, name_en=en, sort_order=i)
        if not PaymentMethod.objects.exists():
            for ar, en in [("نقدي", "Cash"), ("تحويل بنكي", "Bank transfer"), ("بطاقة", "Card")]:
                PaymentMethod.objects.create(name=ar, name_en=en, is_cash=(en == "Cash"))
        if not FeeCategory.objects.exists():
            F, E = FeeCategory.Kind.FEE, FeeCategory.Kind.EXPENSE
            for kind, sysc, ar, en in [(F, "tuition", "المصروفات الدراسية", "Tuition"), (F, "bus", "الأتوبيس", "Bus"),
                                       (F, "", "الزي المدرسي", "Uniform"), (F, "", "الكتب", "Books"),
                                       (F, "", "استمارة التسجيل", "Registration form"),
                                       (E, "", "رواتب", "Salaries"), (E, "", "مرافق", "Utilities")]:
                FeeCategory.objects.create(kind=kind, system_code=sysc, name=ar, name_en=en)
        if not ExpenseItem.objects.exists():
            for cat_en, items in {"Salaries": [("رواتب المعلمين", "Teachers salaries"), ("رواتب الإداريين", "Admin salaries")],
                                  "Utilities": [("كهرباء", "Electricity"), ("مياه", "Water"), ("إنترنت", "Internet")]}.items():
                cat = FeeCategory.objects.filter(kind="expense", name_en=cat_en).first()
                for ar, en in (items if cat else []):
                    ExpenseItem.objects.create(category=cat, name=ar, name_en=en)
        for role, codes in ROLES.items():
            g, created = Group.objects.get_or_create(name=role)
            if not created:
                continue   # never overwrite roles the school has customised
            perms = []
            for code in codes:
                app, name = code.split(".", 1)
                p = Permission.objects.filter(content_type__app_label=app, codename=name).first()
                if p:
                    perms.append(p)
            g.permissions.set(perms)
            RoleAccess.objects.update_or_create(group=g, defaults={"all_sections": True})
        if not User.objects.filter(username="admin").exists():
            u = User.objects.create_superuser("admin", password="admin123")
            UserAccess.objects.update_or_create(user=u, defaults={"all_sections": True, "must_change_password": True})
            self.stdout.write("Created admin / admin123  (CHANGE THIS PASSWORD - you will be asked to on first sign-in)")
        self.stdout.write("Seed done.")
