from datetime import date
from decimal import Decimal, InvalidOperation

from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import StyledMixin
from core.numbers import parse_decimal
from core import appearance as _ap
from core import scope
from core.models import Cashbox, FeeCategory, PaymentMethod, Section
from students.models import Student
from .models import ReceiptBook, Payment, StudentCharge, Invoice


class ReceiptBookForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = ReceiptBook
        fields = ["book_number", "start_no", "end_no", "collector", "is_active"]


class PaymentForm(StyledMixin, forms.Form):
    student = forms.CharField(label=_("Student"))
    date = forms.DateField(label=_("Date"), initial=date.today, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    method = forms.ModelChoiceField(PaymentMethod.objects.none(), label=_("Payment method"))
    receipt_book = forms.ModelChoiceField(ReceiptBook.objects.none(), label=_("Receipt book"))
    receipt_no = forms.IntegerField(label=_("Receipt no."), min_value=1)
    reference = forms.CharField(label=_("Reference (bank/card)"), required=False)
    notes = forms.CharField(label=_("Notes"), required=False)
    cashbox = forms.ModelChoiceField(Cashbox.objects.none(), label=_("Cashbox"), required=False,
                                     help_text=_("Leave empty: cash goes to the collector's till, other methods to their account."))

    def __init__(self, *a, instance=None, user=None, **kw):
        super().__init__(*a, **kw)
        self.instance, self.user = instance, user
        self.fields["method"].queryset = PaymentMethod.objects.filter(is_active=True)
        self.fields["receipt_book"].queryset = ReceiptBook.objects.filter(is_active=True) if not instance else ReceiptBook.objects.all()
        self.fields["cashbox"].queryset = scope.cashboxes_for(user, active_only=True)
        self.fields["cashbox"].empty_label = _("Automatic")
        self.fields["student"].widget.attrs.update({"list": "students", "autocomplete": "off"})
        self.allocations, self.student_obj = [], None
        if instance and not _ap.get()["allow_receipt_delete"]:
            # moving a saved receipt to another number would free the old one, the same as deleting it
            for name in ("receipt_book", "receipt_no"):
                self.fields[name].disabled = True
        from core import required
        self.required_names = required.apply(self, "receipt")

    def resolve_student(self, text):
        """'code - name | term' -> the Student row (ledger). With several term ledgers and no term in the text,
        the ledger of the active term is used."""
        from core.models import AcademicTerm
        text = (text or "").strip()
        code = text.split(" | ")[0].split(" - ")[0].strip()
        if not code:
            return None
        rows = list(Student.objects.for_user(self.user).filter(code=code).select_related("term__year"))
        if len(rows) <= 1:
            return rows[0] if rows else None
        for r in rows:
            if r.pick_label == text:
                return r
        cur = AcademicTerm.current()
        return next((r for r in rows if r.belongs_to_term(cur)), None) or sorted(
            rows, key=lambda r: ((r.term.year.start_date, r.term.number) if r.term_id else (date.min, 0), r.pk))[-1]

    def clean(self):
        c = super().clean()
        self.student_obj = self.resolve_student(c.get("student"))
        if c.get("student") and not self.student_obj:
            self.add_error("student", _("Student not found. Pick one from the list."))
        # optional fields left empty (Settings -> Required fields): automatic values
        if not c.get("method") and "method" not in self.errors:
            c["method"] = (PaymentMethod.objects.filter(is_active=True, is_cash=True).first()
                           or PaymentMethod.objects.filter(is_active=True).first())
            if c["method"] is None:
                self.add_error("method", _("This field is required."))
        if not c.get("receipt_book") and "receipt_book" not in self.errors:
            c["receipt_book"] = (ReceiptBook.objects.filter(is_active=True, collector=self.user).first()
                                 or ReceiptBook.objects.filter(is_active=True).first())
            if c["receipt_book"] is None:
                self.add_error("receipt_book", _("Register an active receipt book first."))
        if not c.get("receipt_no") and "receipt_no" not in self.errors and c.get("receipt_book"):
            c["receipt_no"] = c["receipt_book"].next_no
            if not c["receipt_no"]:
                self.add_error("receipt_book", _("This receipt book is full."))
        for cat in FeeCategory.objects.filter(kind="fee", is_active=True):
            raw = (self.data.get(f"amt_{cat.pk}") or "").strip()
            if not raw:
                continue
            try:
                amt = parse_decimal(raw)
            except InvalidOperation:
                raise forms.ValidationError(_("Invalid amount."))
            if amt < 0:
                raise forms.ValidationError(_("Amounts cannot be negative."))
            if amt > 0:
                self.allocations.append((cat, amt))
        if not self.allocations:
            raise forms.ValidationError(_("Enter an amount for at least one category."))
        book, no = c.get("receipt_book"), c.get("receipt_no")
        if book and no:
            if not book.start_no <= no <= book.end_no:
                self.add_error("receipt_no", _("Receipt number is outside this book's range."))
            elif Payment.objects.filter(receipt_book=book, receipt_no=no).exclude(pk=self.instance.pk if self.instance else None).exists():
                self.add_error("receipt_no", _("This receipt number is already used."))
        return c

    @property
    def total(self):
        return sum((a for _c, a in self.allocations), Decimal("0"))


class ChargeForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = StudentCharge
        fields = ["category", "amount", "date", "description"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["category"].queryset = FeeCategory.objects.filter(kind="fee", is_active=True, system_code="")
        self.fields["date"].initial = date.today
        self.fields["amount"].min_value = Decimal("0.01")


# ---- Expenses & cashier transfers -------------------------------------------
from core.models import Cashier, ExpenseItem
from .models import CashboxTransfer, CashCount, Expense, Advance


ATTACH_TYPES = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
ATTACH_MAX = 5 * 1024 * 1024
MAGIC = {b"%PDF": "application/pdf", b"\xff\xd8\xff": "image/jpeg", b"\x89PNG": "image/png", b"RIFF": "image/webp"}


def check_attachment(f):
    """Invoice scans: PDF / JPG / PNG / WEBP up to 5 MB, checked by content (magic bytes), not only by name."""
    if f.size > ATTACH_MAX:
        raise forms.ValidationError(_("The file is larger than 5 MB."))
    head = f.read(8); f.seek(0)
    kind = next((t for m, t in MAGIC.items() if head.startswith(m)), None)
    if kind is None:
        raise forms.ValidationError(_("Only PDF, JPG, PNG or WEBP files are allowed."))
    return kind


class ExpenseForm(StyledMixin, forms.Form):
    category = forms.ModelChoiceField(FeeCategory.objects.none(), label=_("Expense category"))
    item = forms.ModelChoiceField(ExpenseItem.objects.none(), label=_("Expense item"))
    method = forms.ModelChoiceField(PaymentMethod.objects.none(), label=_("Payment method"))
    cashbox = forms.ModelChoiceField(Cashbox.objects.none(), label=_("Paid from cashbox"), required=False)
    date = forms.DateField(label=_("Date"), initial=date.today, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    amount = forms.DecimalField(label=_("Amount"), min_value=Decimal("0.01"), max_digits=12, decimal_places=2)
    vat_amount = forms.DecimalField(label=_("VAT included"), min_value=Decimal("0"), max_digits=12, decimal_places=2, required=False)
    section = forms.ModelChoiceField(Section.objects.none(), label=_("Section"), required=False)
    revenue_item = forms.ModelChoiceField(FeeCategory.objects.none(), label=_("Revenue item"), required=False)
    party_invoice = forms.ModelChoiceField(Invoice.objects.none(), label=_("Payable invoice"), required=False,
                                            help_text=_("Optional. The expense amount will be applied to this debtor invoice."))
    description = forms.CharField(label=_("Description"), required=False, max_length=255)
    attachment = forms.FileField(label=_("Invoice / receipt (PDF or image)"), required=False)

    def __init__(self, *a, user=None, linked_expense=None, **kw):
        super().__init__(*a, **kw)
        self.user, self.warning, self.linked_expense = user, None, linked_expense
        self.fields["category"].queryset = FeeCategory.objects.filter(kind="expense", is_active=True)
        self.fields["item"].queryset = ExpenseItem.objects.filter(is_active=True).select_related("category")
        self.fields["method"].queryset = PaymentMethod.objects.filter(is_active=True)
        self.fields["cashbox"].queryset = scope.cashboxes_for(user, active_only=True)
        self.fields["section"].queryset = scope.sections_for(user, active_only=True)
        self.fields["section"].empty_label = _("General / shared")
        self.fields["revenue_item"].queryset = FeeCategory.objects.filter(kind="fee", is_active=True)
        self.fields["revenue_item"].empty_label = _("Default from the expense item")
        self.fields["party_invoice"].queryset = Invoice.objects.filter(
            direction=Invoice.Direction.PAYABLE, status__in=[Invoice.Status.UNPAID, Invoice.Status.PARTIAL]
        ).select_related("party").prefetch_related("settlements", "notes_set")
        if linked_expense and linked_expense.party_invoice_id:
            self.fields["party_invoice"].queryset |= Invoice.objects.filter(pk=linked_expense.party_invoice_id)
        a = scope.access(user)
        if a["hide_section"]:
            self.fields.pop("section")
        self.fields["attachment"].widget.attrs["accept"] = ".pdf,.jpg,.jpeg,.png,.webp"

    def clean_attachment(self):
        f = self.cleaned_data.get("attachment")
        if f:
            self.attachment_type = check_attachment(f)
        return f

    def clean(self):
        c = super().clean()
        cat, item, method, box = c.get("category"), c.get("item"), c.get("method"), c.get("cashbox")
        if cat and item and item.category_id != cat.pk:
            self.add_error("item", _("This item does not belong to the selected category."))
        if method:
            from .services import default_cashbox_for_expense
            if box is None:
                box = default_cashbox_for_expense(method, self.user)
            if method.is_cash and (box is None or not box.is_cash):
                self.add_error("cashbox", _("Select the cash box (till or safe) that paid in cash."))
            c["cashbox"] = box
        if c.get("vat_amount") and c.get("amount") and c["vat_amount"] > c["amount"]:
            self.add_error("vat_amount", _("VAT cannot exceed the amount."))
        if "section" in self.fields and c.get("section") and not scope.can_use_section(self.user, c["section"].pk):
            self.add_error("section", _("You cannot use this section."))
        if "section" not in self.fields:            # hidden section: the user's default section (or general)
            d = scope.access(self.user)["default_section"]
            c["section"] = Section.objects.filter(pk=d).first() if d else None
        if c.get("revenue_item") is None and item is not None:
            c["revenue_item"] = item.default_revenue_item()
        invoice = c.get("party_invoice")
        if invoice:
            if invoice.direction != Invoice.Direction.PAYABLE:
                self.add_error("party_invoice", _("Expenses can only be linked to payable invoices."))
            else:
                remaining = invoice.remaining
                if self.linked_expense and self.linked_expense.party_invoice_id == invoice.pk:
                    remaining += self.linked_expense.amount
                if c.get("amount") is not None and c["amount"] > remaining:
                    self.add_error("amount", _("The expense exceeds the invoice's remaining balance (%(amount)s).") %
                                   {"amount": remaining})
        return c


class TransferForm(StyledMixin, forms.ModelForm):
    """Cashbox -> cashbox transfer (till -> safe -> bank deposit and back)."""
    class Meta:
        model = CashboxTransfer
        fields = ["from_box", "to_box", "amount", "date", "reference", "note"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *a, user=None, **kw):
        super().__init__(*a, **kw)
        self.user, self.warning = user, None
        boxes = scope.cashboxes_for(user, active_only=True)
        self.fields["from_box"].queryset = boxes
        self.fields["to_box"].queryset = Cashbox.objects.filter(is_active=True)   # any active box may receive
        self.fields["date"].initial = date.today
        self.fields["amount"].min_value = Decimal("0.01")

    def clean(self):
        c = super().clean()
        src, dst, amt = c.get("from_box"), c.get("to_box"), c.get("amount")
        if src and src == dst:
            self.add_error("to_box", _("Choose two different cashboxes."))
        if amt is not None and amt <= 0:
            self.add_error("amount", _("Amount must be greater than zero."))
        if src and amt and amt > 0:
            from .services import cashbox_balance, overdraft_blocks, pending_out
            avail = cashbox_balance(src) - pending_out(src, exclude=self.instance.pk)
            if self.instance.pk and self.instance.from_box_id == src.pk and self.instance.status == "confirmed":
                avail += self.instance.amount          # editing: the old amount is given back first
            if amt > avail:
                msg = _("Insufficient balance. Available: %(a)s") % {"a": _ap.money(avail)}
                if overdraft_blocks():
                    self.add_error("amount", msg)
                else:
                    self.warning = msg
        if self.instance.pk and self.instance.status == "confirmed" and self.instance.to_box_id and amt is not None:
            # editing a confirmed transfer must not leave the old receiving box negative
            from .services import cashbox_balance, overdraft_blocks
            old_dst = self.instance.to_box
            take = self.instance.amount - (amt if dst and dst.pk == old_dst.pk else Decimal("0"))
            if take > 0 and cashbox_balance(old_dst) - take < 0 and overdraft_blocks():
                self.add_error(None, _("The receiving cashbox %(b)s has already spent this money.") % {"b": old_dst})
        return c


class AdvanceForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Advance
        fields = ["date", "cashbox", "custodian", "amount", "purpose"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *a, user=None, **kw):
        super().__init__(*a, **kw)
        from django.contrib.auth.models import User
        self.user, self.warning = user, None
        self.fields["cashbox"].queryset = scope.cashboxes_for(user, active_only=True).filter(kind__in=["till", "safe"])
        self.fields["cashbox"].required = True
        self.fields["custodian"].queryset = User.objects.filter(is_active=True).order_by("username")
        self.fields["custodian"].label_from_instance = lambda u: u.get_full_name() or u.username
        self.fields["date"].initial = date.today
        self.fields["amount"].min_value = Decimal("0.01")

    def clean(self):
        c = super().clean()
        src, amt = c.get("cashbox"), c.get("amount")
        if src and amt and amt > 0:
            from .services import cashbox_balance, overdraft_blocks, pending_out
            avail = cashbox_balance(src) - pending_out(src)
            if self.instance.pk and self.instance.cashbox_id == src.pk:
                avail += self.instance.amount
            if amt > avail:
                msg = _("Insufficient balance. Available: %(a)s") % {"a": _ap.money(avail)}
                if overdraft_blocks():
                    self.add_error("amount", msg)
                else:
                    self.warning = msg
        return c


class CashCountForm(StyledMixin, forms.Form):
    """Daily closing: count the cash, explain any difference."""
    date = forms.DateField(label=_("Date"), widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    counted = forms.DecimalField(label=_("Counted cash"), min_value=Decimal("0"), max_digits=12, decimal_places=2)
    reason = forms.CharField(label=_("Reason for the difference"), required=False, max_length=255)

    def __init__(self, *a, expected=None, **kw):
        super().__init__(*a, **kw)
        self.expected = expected

    def clean(self):
        c = super().clean()
        if c.get("date") and c["date"] > date.today():
            self.add_error("date", _("You cannot close a future day."))
        if self.expected is not None and c.get("counted") is not None and c["counted"] != self.expected and not c.get("reason", "").strip():
            self.add_error("reason", _("Explain the shortage / overage."))
        return c
