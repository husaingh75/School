from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _


class PaymentQuerySet(models.QuerySet):
    def valid(self):
        """Receivables that count (voided ones are kept for the audit trail but never counted)."""
        return self.filter(is_void=False)

    def for_user(self, user):
        from core.scope import restrict
        return restrict(self, user, "student__section")


class AllocationQuerySet(models.QuerySet):
    def valid(self):
        return self.filter(payment__is_void=False)

    def for_user(self, user):
        from core.scope import restrict
        return restrict(self, user, "payment__student__section")


class StudentScopedQuerySet(models.QuerySet):
    def for_user(self, user):
        from core.scope import restrict
        return restrict(self, user, "student__section")


class ExpenseQuerySet(models.QuerySet):
    def for_user(self, user):
        """Expenses of the user's sections plus general (untagged) expenses."""
        from core.scope import restrict
        return restrict(self, user, "section", include_null=True)


class ReceiptBook(models.Model):
    book_number = models.CharField(_("Book number"), max_length=20, unique=True)
    start_no = models.PositiveIntegerField(_("Starting receipt no."))
    end_no = models.PositiveIntegerField(_("Ending receipt no."))
    collector = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("Recipient"),
                                  on_delete=models.PROTECT, null=True, blank=True)
    is_active = models.BooleanField(_("Active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start_no"]

    @property
    def total_count(self):
        return self.end_no - self.start_no + 1

    @property
    def used_count(self):
        return self.payments.count()

    @property
    def next_no(self):
        used = set(self.payments.values_list("receipt_no", flat=True))
        for n in range(self.start_no, self.end_no + 1):
            if n not in used:
                return n
        return None

    def clean(self):
        if self.end_no < self.start_no:
            raise ValidationError({"end_no": _("Ending number must be ≥ starting number.")})
        if self.pk and self.payments.filter(
                models.Q(receipt_no__lt=self.start_no) | models.Q(receipt_no__gt=self.end_no)).exists():
            raise ValidationError(_("Existing receivables use receipt numbers outside this range."))
        overlap = ReceiptBook.objects.exclude(pk=self.pk).filter(start_no__lte=self.end_no, end_no__gte=self.start_no)
        if overlap.exists():
            raise ValidationError(_("This range overlaps another receipt book."))

    def __str__(self):
        return f"#{self.book_number} ({self.start_no}-{self.end_no})"


class Payment(models.Model):
    student = models.ForeignKey("students.Student", on_delete=models.PROTECT, related_name="payments")
    date = models.DateField(_("Date"))
    method = models.ForeignKey("core.PaymentMethod", on_delete=models.PROTECT)
    receipt_book = models.ForeignKey(ReceiptBook, on_delete=models.PROTECT, related_name="payments")
    receipt_no = models.PositiveIntegerField(_("Receipt no."))
    reference = models.CharField(_("Reference (bank/card)"), max_length=100, blank=True)
    notes = models.CharField(_("Notes"), max_length=255, blank=True)
    term = models.ForeignKey("core.AcademicTerm", verbose_name=_("Term"), null=True, blank=True,
                             on_delete=models.PROTECT, related_name="payments")
    cashbox = models.ForeignKey("core.Cashbox", verbose_name=_("Cashbox"), null=True, blank=True, on_delete=models.PROTECT,
                                related_name="payments", help_text=_("Where the money was received. Empty = automatic."))
    is_void = models.BooleanField(_("Void"), default=False, db_index=True)
    void_reason = models.CharField(_("Void reason"), max_length=255, blank=True)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    voided_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = PaymentQuerySet.as_manager()

    def save(self, *a, **kw):
        if self.term_id is None:
            self.term = self.default_term()
        if self.cashbox_id is None:     # route the money to a cashbox (same rule the cashier balances always used)
            from .services import default_cashbox_for_payment
            self.cashbox = default_cashbox_for_payment(self)
        super().save(*a, **kw)

    def default_term(self):
        """New receivables belong to the active term when the student's ledger belongs to it (own term or shared);
        a receivable for another term's ledger (e.g. an old balance paid later) belongs to that ledger's term."""
        from core.models import AcademicTerm
        cur = AcademicTerm.current()
        st = self.student if self.student_id else None
        if st is None or not st.term_id or cur is None or st.belongs_to_term(cur):
            return cur
        return st.term

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [models.UniqueConstraint(fields=["receipt_book", "receipt_no"], name="uniq_receipt_in_book")]
        indexes = [models.Index(fields=["date"], name="payment_date")]
        permissions = [("void_payment", "Void receivables")]

    @property
    def total(self) -> Decimal:
        return sum((a.amount for a in self.allocations.all()), Decimal("0"))

    def clean(self):
        if self.receipt_book_id and not (self.receipt_book.start_no <= self.receipt_no <= self.receipt_book.end_no):
            raise ValidationError({"receipt_no": _("Receipt number is outside this book's range.")})


class PaymentAllocation(models.Model):
    """One payment is split across categories (tuition, bus, uniform, ...)."""
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="allocations")
    category = models.ForeignKey("core.FeeCategory", on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    objects = AllocationQuerySet.as_manager()

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="alloc_positive")]


class StudentCharge(models.Model):
    """Ancillary charges added to a student's account (uniform, books, form...).
    Tuition and bus are NOT stored here: they derive from the student profile."""
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="charges")
    category = models.ForeignKey("core.FeeCategory", on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField()
    description = models.CharField(max_length=255, blank=True)

    objects = StudentScopedQuerySet.as_manager()


class Expense(models.Model):
    number = models.CharField(_("Number"), max_length=20, unique=True, null=True, blank=True)
    date = models.DateField(db_index=True)
    category = models.ForeignKey("core.FeeCategory", on_delete=models.PROTECT)
    item = models.ForeignKey("core.ExpenseItem", on_delete=models.PROTECT, null=True, blank=True)
    cashier = models.ForeignKey("core.Cashier", on_delete=models.PROTECT, null=True, blank=True,
                                help_text="Set only when paid in cash")
    advance = models.ForeignKey("finance.Advance", on_delete=models.PROTECT, null=True, blank=True, related_name="expenses")
    settlement = models.ForeignKey("finance.AdvanceSettlement", on_delete=models.CASCADE, null=True, blank=True,
                                   related_name="expenses")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.ForeignKey("core.PaymentMethod", on_delete=models.PROTECT, null=True, blank=True)
    cashbox = models.ForeignKey("core.Cashbox", verbose_name=_("Paid from cashbox"), on_delete=models.PROTECT, null=True, blank=True,
                                related_name="expenses")
    section = models.ForeignKey("core.Section", verbose_name=_("Section"), on_delete=models.PROTECT, null=True, blank=True,
                                related_name="expenses", help_text=_("Empty = general / shared"))
    revenue_item = models.ForeignKey("core.FeeCategory", verbose_name=_("Revenue item"), on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="linked_expenses", limit_choices_to={"kind": "fee"})
    vat_amount = models.DecimalField(_("VAT included"), max_digits=12, decimal_places=2, default=0)
    description = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    objects = ExpenseQuerySet.as_manager()

    def save(self, *a, **kw):
        if not self.number:
            from core.numbering import assign
            return assign(self, "number", "EXP", lambda: super(Expense, self).save(*a, **kw))
        super().save(*a, **kw)

    def __str__(self):
        return self.number or f"#{self.pk}"


class ExpenseAttachment(models.Model):
    """Invoice / receipt scan kept inside the database, so every backup already contains it."""
    expense = models.ForeignKey(Expense, on_delete=models.CASCADE, related_name="attachments")
    filename = models.CharField(max_length=150)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField(default=0)
    data = models.BinaryField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    uploaded_at = models.DateTimeField(auto_now_add=True)


class CashierTransfer(models.Model):
    date = models.DateField(_("Date"))
    from_cashier = models.ForeignKey("core.Cashier", verbose_name=_("From cashier"), on_delete=models.PROTECT, related_name="transfers_out")
    to_cashier = models.ForeignKey("core.Cashier", verbose_name=_("To cashier"), on_delete=models.PROTECT, related_name="transfers_in")
    amount = models.DecimalField(_("Amount"), max_digits=12, decimal_places=2)
    note = models.CharField(_("Notes"), max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="transfer_positive"),
                       models.CheckConstraint(condition=~models.Q(from_cashier=models.F("to_cashier")), name="transfer_distinct")]


class Advance(models.Model):
    """Petty cash / advance (عهدة): cash leaves a cashier and is held by a user until settled."""
    reference = models.CharField(max_length=20, unique=True, blank=True)
    date = models.DateField(_("Date"))
    cashier = models.ForeignKey("core.Cashier", verbose_name=_("Issued from cashier"), on_delete=models.PROTECT, related_name="advances",
                                null=True, blank=True)
    cashbox = models.ForeignKey("core.Cashbox", verbose_name=_("Issued from cashbox"), on_delete=models.PROTECT, related_name="advances",
                                null=True, blank=True)
    custodian = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("Custodian (user)"), on_delete=models.PROTECT, related_name="advances")
    amount = models.DecimalField(_("Amount"), max_digits=12, decimal_places=2)
    purpose = models.CharField(_("Purpose"), max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="advance_positive")]

    def save(self, *a, **kw):
        if self.cashbox_id and not self.cashier_id and self.cashbox.cashier_id:
            self.cashier_id = self.cashbox.cashier_id
        if not self.reference:
            from core.numbering import assign
            return assign(self, "reference", "ADV", lambda: super(Advance, self).save(*a, **kw))
        super().save(*a, **kw)

    @property
    def spent(self):
        return self.expenses.aggregate(t=models.Sum("amount"))["t"] or Decimal("0")

    @property
    def returned(self):
        return self.settlements.aggregate(t=models.Sum("returned_amount"))["t"] or Decimal("0")

    @property
    def outstanding(self):
        return self.amount - self.spent - self.returned

    @property
    def is_closed(self):
        return self.outstanding <= 0

    def __str__(self):
        return f"{self.reference} - {self.custodian}"


class AdvanceSettlement(models.Model):
    """Settlement (تصفية العهدة): expenses paid from the advance + cash returned to the cashier."""
    advance = models.ForeignKey(Advance, on_delete=models.CASCADE, related_name="settlements")
    date = models.DateField(_("Date"))
    returned_amount = models.DecimalField(_("Cash returned to cashier"), max_digits=12, decimal_places=2, default=0)
    note = models.CharField(_("Notes"), max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]

    @property
    def spent(self):
        return self.expenses.aggregate(t=models.Sum("amount"))["t"] or Decimal("0")


class CashboxTransfer(models.Model):
    """Money moved from one cashbox to another (till -> safe -> bank deposit and back). Numbered TRF-00001."""
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        CONFIRMED = "confirmed", _("Confirmed")
        REJECTED = "rejected", _("Rejected")

    number = models.CharField(_("Number"), max_length=20, unique=True, blank=True)
    date = models.DateField(_("Date"), db_index=True)
    from_box = models.ForeignKey("core.Cashbox", verbose_name=_("From cashbox"), on_delete=models.PROTECT, related_name="transfers_out")
    to_box = models.ForeignKey("core.Cashbox", verbose_name=_("To cashbox"), on_delete=models.PROTECT, related_name="transfers_in")
    amount = models.DecimalField(_("Amount"), max_digits=12, decimal_places=2)
    reference = models.CharField(_("Reference"), max_length=60, blank=True)
    note = models.CharField(_("Notes"), max_length=255, blank=True)
    status = models.CharField(_("Status"), max_length=10, choices=Status.choices, default=Status.CONFIRMED, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(_("Decision note"), max_length=255, blank=True)
    legacy = models.OneToOneField(CashierTransfer, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-id"]
        permissions = [("confirm_cashboxtransfer", "Confirm or reject transfers")]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="cbtransfer_positive"),
                       models.CheckConstraint(condition=~models.Q(from_box=models.F("to_box")), name="cbtransfer_distinct")]

    def save(self, *a, **kw):
        if not self.number:
            from core.numbering import assign
            return assign(self, "number", "TRF", lambda: super(CashboxTransfer, self).save(*a, **kw))
        super().save(*a, **kw)

    def __str__(self):
        return self.number


class CashCount(models.Model):
    """Daily cash count / closing of one cashbox. While closed, the day (and every earlier day) is locked for that cashbox."""
    class Status(models.TextChoices):
        CLOSED = "closed", _("Closed")
        REOPENED = "reopened", _("Reopened")

    cashbox = models.ForeignKey("core.Cashbox", verbose_name=_("Cashbox"), on_delete=models.PROTECT, related_name="counts")
    date = models.DateField(_("Date"), db_index=True)
    expected = models.DecimalField(_("Expected balance"), max_digits=12, decimal_places=2)
    counted = models.DecimalField(_("Counted cash"), max_digits=12, decimal_places=2)
    difference = models.DecimalField(_("Difference"), max_digits=12, decimal_places=2)
    reason = models.CharField(_("Reason for the difference"), max_length=255, blank=True)
    denominations = models.JSONField(default=dict, blank=True)
    adjustment_posted = models.BooleanField(default=False)
    status = models.CharField(_("Status"), max_length=10, choices=Status.choices, default=Status.CLOSED, db_index=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    closed_at = models.DateTimeField(auto_now_add=True)
    reopened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.CharField(_("Reopen reason"), max_length=255, blank=True)
    history = models.JSONField(default=list, blank=True)    # previous closings of the same day

    class Meta:
        ordering = ["-date", "cashbox__name"]
        permissions = [("reopen_cashcount", "Reopen a closed day")]
        constraints = [models.UniqueConstraint(fields=["cashbox", "date"], name="one_count_per_day")]

    @property
    def kind(self):
        return "short" if self.difference < 0 else "over" if self.difference > 0 else "ok"
