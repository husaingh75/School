"""Shared test data: two sections, an AR-only accountant, an EN-only accountant, an all-sections admin, tills, a bank box."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, Permission, User
from django.core.cache import cache
from django.test import TestCase

from core.models import (AcademicTerm, AcademicYear, Cashbox, Cashier, ExpenseItem, FeeCategory, GradeLevel, PaymentMethod,
                         RoleAccess, Section, UserAccess)
from finance.models import Expense, Payment, PaymentAllocation, ReceiptBook
from students.models import Student

D = Decimal
TODAY = date.today()


def perms(*codes):
    out = []
    for c in codes:
        app, name = c.split(".", 1)
        out.append(Permission.objects.get(content_type__app_label=app, codename=name))
    return out


ACCOUNTANT = [
    "students.view_student", "students.add_student", "students.change_student", "finance.view_payment", "finance.add_payment",
    "finance.change_payment", "finance.view_expense", "finance.add_expense", "finance.change_expense", "finance.delete_expense",
    "finance.view_receiptbook", "finance.view_cashboxtransfer", "finance.add_cashboxtransfer", "finance.change_cashboxtransfer",
    "finance.delete_cashboxtransfer", "finance.view_cashcount", "finance.add_cashcount", "finance.add_studentcharge", "finance.view_studentcharge",
    "core.view_balances", "core.view_cashbox", "core.view_cashbox_balances", "core.view_financial_results",
    "core.dash_kpis", "core.dash_students", "core.dash_debtors", "core.dash_payments",
    "core.dash_expenses", "core.dash_cashboxes", "core.dash_trend", "core.dash_rate_section", "core.dash_ageing",
    "reports.view_report_daily", "reports.view_report_monthly", "reports.view_report_yearly", "reports.view_report_arrears",
    "reports.view_report_grades", "reports.view_report_financial", "reports.view_report_cashboxes", "reports.view_report_transfers",
    "reports.view_report_cashcounts", "reports.view_report_cashier_perf", "reports.view_report_day_sheet",
]


class World(TestCase):
    """setUpTestData builds one consistent school; every test runs inside a transaction."""

    @classmethod
    def setUpTestData(cls):
        cache.clear()
        cls.ar = Section.objects.get(code="AR")
        cls.en = Section.objects.get(code="EN")
        cls.year = AcademicYear.objects.create(name="Y1", start_date=TODAY - timedelta(days=200), end_date=TODAY + timedelta(days=160), is_current=True)
        cls.term, _c = AcademicTerm.objects.get_or_create(year=cls.year, number=1)
        AcademicTerm.objects.filter(pk=cls.term.pk).update(is_current=True)
        cls.g1 = GradeLevel.objects.create(name="G1", name_en="G1", sort_order=1)
        cls.g2 = GradeLevel.objects.create(name="G2", name_en="G2", sort_order=2)
        F, E = FeeCategory.Kind.FEE, FeeCategory.Kind.EXPENSE
        cls.tuition = FeeCategory.objects.create(kind=F, system_code="tuition", name="Tuition", name_en="Tuition")
        cls.bus = FeeCategory.objects.create(kind=F, system_code="bus", name="Bus", name_en="Bus")
        cls.books = FeeCategory.objects.create(kind=F, name="Books", name_en="Books")
        cls.salaries = FeeCategory.objects.create(kind=E, name="Salaries", name_en="Salaries")
        cls.transport = FeeCategory.objects.create(kind=E, name="Transport", name_en="Transport")
        cls.diesel = ExpenseItem.objects.create(category=cls.transport, name="Diesel")
        cls.cash = PaymentMethod.objects.create(name="Cash", is_cash=True)
        cls.bank = PaymentMethod.objects.create(name="Bank", is_cash=False)            # signal creates its cashbox
        cls.bank_box = Cashbox.objects.get(method=cls.bank)

        cls.admin = User.objects.create_superuser("root", password="x")
        role = Group.objects.create(name="Acc")
        role.permissions.set(perms(*ACCOUNTANT))
        RoleAccess.objects.create(group=role, all_sections=False)
        cls.uar = User.objects.create_user("uar", password="x")
        cls.uen = User.objects.create_user("uen", password="x")
        cls.uhide = User.objects.create_user("uhide", password="x")
        for u, s in ((cls.uar, cls.ar), (cls.uen, cls.en), (cls.uhide, cls.ar)):
            u.groups.add(role)
            a = UserAccess.objects.create(user=u, default_section=s)
            a.sections.set([s])
        UserAccess.objects.filter(user=cls.uhide).update(hide_year=True, hide_term=True, hide_section=True)

        cls.till_ar = Cashier.objects.create(name="Till AR", user=cls.uar).cashbox
        cls.till_en = Cashier.objects.create(name="Till EN", user=cls.uen).cashbox
        cls.safe = Cashbox.objects.get(kind=Cashbox.Kind.SAFE)
        cls.book_ar = ReceiptBook.objects.create(book_number="1", start_no=1, end_no=500, collector=cls.uar)
        cls.book_en = ReceiptBook.objects.create(book_number="2", start_no=501, end_no=1000, collector=cls.uen)

        mk = lambda code, sec, g, **kw: Student.objects.create(
            code=code, full_name=f"Student {code}", grade=g, section=sec, enrollment_date=TODAY - timedelta(days=100),
            guardian_name="G", guardian_phone="0100" + code, academic_year=cls.year, term=cls.term, **kw)
        cls.s1 = mk("A1", cls.ar, cls.g1, base_tuition=D("10000"))
        cls.s2 = mk("A2", cls.ar, cls.g2, base_tuition=D("8000"), discount=D("500"), bus_enabled=True, bus_fee=D("2000"),
                    bus_start_date=TODAY - timedelta(days=100), bus_number="B1")
        cls.s3 = mk("E1", cls.en, cls.g1, base_tuition=D("12000"))
        cls.p1 = cls.pay(cls.s1, cls.book_ar, 1, D("3000"), cls.cash, cls.uar)
        cls.p2 = cls.pay(cls.s2, cls.book_ar, 2, D("1000"), cls.cash, cls.uar, cat=cls.bus)
        cls.p3 = cls.pay(cls.s3, cls.book_en, 501, D("5000"), cls.bank, cls.uen)
        cls.e1 = Expense.objects.create(date=TODAY, category=cls.transport, item=cls.diesel, amount=D("400"), method=cls.cash,
                                        cashbox=cls.till_ar, section=cls.ar, created_by=cls.uar)
        cls.e2 = Expense.objects.create(date=TODAY, category=cls.salaries, amount=D("1000"), method=cls.bank, cashbox=cls.bank_box,
                                        created_by=cls.admin)

    @classmethod
    def pay(cls, student, book, no, amount, method, user, cat=None, day=None):
        p = Payment.objects.create(student=student, date=day or TODAY, method=method, receipt_book=book, receipt_no=no,
                                   term=cls.term, created_by=user)
        PaymentAllocation.objects.create(payment=p, category=cat or cls.tuition, amount=amount)
        return p

    def setUp(self):
        from core import appearance
        appearance.invalidate()
        cache.clear()

    def login(self, user):
        self.client.force_login(user)
        return self.client
