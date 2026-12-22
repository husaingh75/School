"""python manage.py check_integrity  -> read-only health check of the accounting data.
Exit code 1 when an ERROR is found (WARN / INFO lines do not fail)."""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db.models import Count, F, Q, Sum


class Command(BaseCommand):
    help = "Check the accounting data for inconsistencies (read-only)."

    def handle(self, *a, **kw):
        from core.models import Cashbox
        from core.numbering import gaps
        from finance import services as S
        from finance.models import Advance, CashCount, CashboxTransfer, Expense, Payment, PaymentAllocation
        from students.models import Student
        self.errors = self.warns = 0

        # receivables
        empty = Payment.objects.annotate(n=Count("allocations")).filter(n=0).count()
        self._r(empty == 0, "ERROR", f"{empty} receivable(s) without any allocation")
        bad = PaymentAllocation.objects.filter(amount__lte=0).count()
        self._r(bad == 0, "ERROR", f"{bad} allocation(s) with zero / negative amount")
        out = Payment.objects.filter(Q(receipt_no__lt=F("receipt_book__start_no")) | Q(receipt_no__gt=F("receipt_book__end_no"))).count()
        self._r(out == 0, "ERROR", f"{out} receipt number(s) outside their book's range")
        dup = Payment.objects.values("receipt_book", "receipt_no").annotate(n=Count("id")).filter(n__gt=1).count()
        self._r(dup == 0, "ERROR", f"{dup} duplicated receipt number(s)")
        nobox = Payment.objects.filter(cashbox__isnull=True, is_void=False).count()
        self._r(nobox == 0, "WARN", f"{nobox} valid receivable(s) not assigned to a cashbox (not counted in any cashbox balance)")
        void_nr = Payment.objects.filter(is_void=True, void_reason="").count()
        self._r(void_nr == 0, "WARN", f"{void_nr} void receivable(s) without a reason")

        # students
        disc = Student.objects.filter(discount__gt=F("base_tuition")).count()
        self._r(disc == 0, "ERROR", f"{disc} student(s) with a discount larger than the tuition")
        bdisc = Student.objects.filter(bus_enabled=True, bus_discount__gt=F("bus_fee")).count()
        self._r(bdisc == 0, "ERROR", f"{bdisc} student(s) with a bus discount larger than the bus fee")
        rows = S.student_balances(Student.objects.all())
        over = [r for r in rows if r["balance"] < 0]
        self._r(not over, "WARN", f"{len(over)} student(s) paid more than expected (credit balance): "
                + ", ".join(r["student"].code for r in over[:10]))

        # expenses / transfers / advances
        nob = Expense.objects.filter(cashbox__isnull=True, advance__isnull=True).count()
        self._r(nob == 0, "WARN", f"{nob} expense(s) not paid from a cashbox or an advance (not counted in any balance)")
        same = CashboxTransfer.objects.filter(from_box=F("to_box")).count()
        self._r(same == 0, "ERROR", f"{same} transfer(s) with the same source and destination")
        pend = CashboxTransfer.objects.filter(status="pending").count()
        self._r(pend == 0, "INFO", f"{pend} transfer(s) waiting for confirmation")
        for adv in Advance.objects.all():
            if adv.outstanding < 0:
                self._r(False, "ERROR", f"advance {adv.reference}: spent + returned exceeds the amount")

        # cash counts
        wrong = [c for c in CashCount.objects.all() if c.counted - c.expected != c.difference]
        self._r(not wrong, "ERROR", f"{len(wrong)} cash count(s) where difference != counted - expected")

        # cashboxes: negative balances, transfers net to zero across all boxes
        bal = S.cashbox_balances(list(Cashbox.objects.all()))
        for r in bal:
            if r["balance"] < 0:
                self._r(False, "WARN", f"cashbox {r['box']} has a negative balance: {r['balance']}")
        tin = S._sum(CashboxTransfer.objects.filter(status="confirmed"))
        total = sum((r["balance"] for r in bal), Decimal("0"))
        expected = (sum((b.opening_balance for b in Cashbox.objects.all()), Decimal("0"))
                    + S._sum(PaymentAllocation.objects.valid().filter(payment__cashbox__isnull=False))
                    - S._sum(Expense.objects.filter(cashbox__isnull=False))
                    - S._sum(Advance.objects.filter(cashbox__isnull=False))
                    + S._sum(CashCount.objects.filter(status="closed", adjustment_posted=True), "difference")
                    + self._returned())
        self._r(total == expected, "ERROR", f"sum of cashbox balances {total} != opening + receipts - expenses - advances + returns + adjustments {expected}"
                f" (confirmed transfers {tin} must net to zero)")

        # numbering gaps (information only: a deleted entry leaves a gap that the next entry reuses)
        for model, field, prefix in ((Expense, "number", "EXP"), (CashboxTransfer, "number", "TRF"), (Advance, "reference", "ADV")):
            g = gaps(model, field, prefix)
            self._r(not g, "INFO", f"{prefix} numbering gaps: {', '.join(f'{prefix}-{n:05d}' for n in g[:20])}{' …' if len(g) > 20 else ''}")

        self.stdout.write(f"\n{self.errors} error(s), {self.warns} warning(s).")
        if self.errors:
            raise SystemExit(1)

    def _returned(self):
        from finance.models import AdvanceSettlement
        from finance import services as S
        return S._sum(AdvanceSettlement.objects.filter(advance__cashbox__isnull=False), "returned_amount")

    def _r(self, ok, level, msg):
        if ok:
            return
        if level == "ERROR":
            self.errors += 1
            self.stdout.write(self.style.ERROR(f"ERROR  {msg}"))
        elif level == "WARN":
            self.warns += 1
            self.stdout.write(self.style.WARNING(f"WARN   {msg}"))
        else:
            self.stdout.write(f"INFO   {msg}")
