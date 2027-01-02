from datetime import date
from decimal import Decimal

from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import StyledMixin
from core import scope
from core.models import Cashbox, PaymentMethod
from .forms import check_attachment
from .models import Account, Invoice, InvoiceNote, Party, PartyPayment, RevenueEntry, RevenueSource


class AccountForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Account
        fields = ["code", "name", "name_en", "account_type", "parent", "opening_balance", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["parent"].queryset = Account.objects.filter(is_active=True).exclude(pk=self.instance.pk)
        self.fields["parent"].required = False


class RevenueSourceForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = RevenueSource
        fields = ["name", "name_en", "income_account", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["income_account"].queryset = Account.objects.filter(account_type=Account.Type.REVENUE, is_active=True)
        self.fields["income_account"].required = False


class RevenueEntryForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = RevenueEntry
        fields = ["date", "source", "method", "cashbox", "amount", "reference", "notes"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["date"].initial = date.today
        self.fields["source"].queryset = RevenueSource.objects.filter(is_active=True)
        self.fields["method"].queryset = PaymentMethod.objects.filter(is_active=True)
        self.fields["cashbox"].queryset = scope.cashboxes_for(user, active_only=True)
        self.fields["amount"].min_value = Decimal("0.01")

    def clean(self):
        c = super().clean()
        box, method = c.get("cashbox"), c.get("method")
        if box and method:
            if method.is_cash and not box.is_cash:
                self.add_error("cashbox", _("Select a cashbox for cash receipts."))
            elif not method.is_cash and box.method_id and box.method_id != method.pk:
                self.add_error("cashbox", _("The cashbox is linked to a different payment method."))
        return c

class PartyForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Party
        fields = ["name", "name_en", "party_type", "phone", "email", "address", "tax_id",
                  "opening_balance", "is_active", "notes"]


class InvoiceForm(StyledMixin, forms.ModelForm):
    attachment = forms.FileField(label=_("Invoice attachment (PDF or image)"), required=False)

    class Meta:
        model = Invoice
        fields = ["party", "direction", "date", "due_date", "description", "account", "total_amount", "notes",
                  "attachment"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["party"].queryset = Party.objects.filter(is_active=True)
        direction = self.data.get("direction") or getattr(self.instance, "direction", None) or Invoice.Direction.RECEIVABLE
        account_type = Account.Type.REVENUE if direction == Invoice.Direction.RECEIVABLE else Account.Type.EXPENSE
        self.fields["account"].queryset = Account.objects.filter(is_active=True, account_type=account_type)
        self.fields["date"].initial = date.today
        self.fields["due_date"].required = False
        self.fields["account"].required = False
        self.fields["total_amount"].min_value = Decimal("0.01")
        self.fields["attachment"].widget.attrs["accept"] = ".pdf,.jpg,.jpeg,.png,.webp"

    def clean_attachment(self):
        f = self.cleaned_data.get("attachment")
        if f:
            self.attachment_type = check_attachment(f)
        return f

    def clean(self):
        c = super().clean()
        party, direction = c.get("party"), c.get("direction")
        if party and direction == Invoice.Direction.PAYABLE and party.party_type == Party.Kind.CREDITOR:
            self.add_error("party", _("A payable invoice must be linked to a debtor or a party marked both."))
        if party and direction == Invoice.Direction.RECEIVABLE and party.party_type == Party.Kind.DEBTOR:
            self.add_error("party", _("A receivable invoice must be linked to a creditor or a party marked both."))
        account = c.get("account")
        if account and direction:
            expected_type = Account.Type.REVENUE if direction == Invoice.Direction.RECEIVABLE else Account.Type.EXPENSE
            if account.account_type != expected_type:
                self.add_error("account", _("Select an account matching the invoice direction."))
        return c


class InvoiceNoteForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = InvoiceNote
        fields = ["party", "invoice", "direction", "kind", "date", "amount", "account", "reason"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["party"].queryset = Party.objects.filter(is_active=True)
        self.fields["invoice"].queryset = Invoice.objects.exclude(status=Invoice.Status.VOID)
        self.fields["invoice"].required = False
        direction = self.data.get("direction") or getattr(self.instance, "direction", None)
        if self.instance.invoice_id:
            direction = self.instance.invoice.direction
        if not direction:
            direction = Invoice.Direction.RECEIVABLE
        account_type = Account.Type.REVENUE if direction == Invoice.Direction.RECEIVABLE else Account.Type.EXPENSE
        self.fields["account"].queryset = Account.objects.filter(is_active=True, account_type=account_type)
        self.fields["account"].required = False
        self.fields["date"].initial = date.today
        self.fields["amount"].min_value = Decimal("0.01")

    def clean(self):
        c = super().clean()
        direction = c["invoice"].direction if c.get("invoice") else c.get("direction")
        if c.get("invoice") and c.get("party") and c["invoice"].party_id != c["party"].pk:
            self.add_error("invoice", _("Select an invoice belonging to this party."))
        if not c.get("invoice") and not c.get("direction"):
            self.add_error("direction", _("Select whether this note affects a receivable or a payable balance."))
        if c.get("invoice") and c.get("direction") and c["direction"] != c["invoice"].direction:
            self.add_error("direction", _("The direction is determined by the linked invoice."))
        account = c.get("account")
        if account and direction:
            expected_type = Account.Type.REVENUE if direction == Invoice.Direction.RECEIVABLE else Account.Type.EXPENSE
            if account.account_type != expected_type:
                self.add_error("account", _("Select an account matching the note direction."))
        return c


class CollectionForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = PartyPayment
        fields = ["party", "date", "method", "cashbox", "amount", "reference", "notes"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["party"].queryset = Party.objects.filter(is_active=True, party_type__in=[Party.Kind.CREDITOR, Party.Kind.BOTH])
        self.fields["date"].initial = date.today
        self.fields["method"].queryset = PaymentMethod.objects.filter(is_active=True)
        self.fields["cashbox"].queryset = scope.cashboxes_for(user, active_only=True)
        self.fields["amount"].min_value = Decimal("0.01")

    def clean(self):
        c = super().clean()
        box, method = c.get("cashbox"), c.get("method")
        if box and method:
            if method.is_cash and not box.is_cash:
                self.add_error("cashbox", _("Select a cashbox for cash receipts."))
            elif not method.is_cash and box.method_id and box.method_id != method.pk:
                self.add_error("cashbox", _("The cashbox is linked to a different payment method."))
        return c
