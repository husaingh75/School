from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse
from django.db.models.deletion import ProtectedError
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from core import audit, locks, scope
from core.excel import tables_response
from core.models import Cashbox
from core.numbers import parse_decimal
from .accounting_forms import (AccountForm, CollectionForm, InvoiceForm, InvoiceNoteForm, PartyForm,
                               RevenueEntryForm, RevenueSourceForm)
from .models import (Account, Expense, Invoice, InvoiceAttachment, InvoiceNote, InvoiceSettlement, Party,
                    PartyPayment, RevenueEntry, RevenueSource)


def _period(request):
    today = date.today()
    try:
        start = date.fromisoformat(request.GET.get("from", ""))
    except ValueError:
        start = today.replace(day=1)
    try:
        end = date.fromisoformat(request.GET.get("to", ""))
    except ValueError:
        end = today
    return (end, start) if end < start else (start, end)


def _can_view_balances(user):
    return user.has_perm("core.view_cashbox_balances") or user.has_perm("core.view_own_cashbox_balances")


def _accounts_visible_with_cashbox_scope(user):
    visible_account_ids = set(scope.cashboxes_with_balance_access(user).exclude(
        account__isnull=True).values_list("account_id", flat=True))
    all_cashbox_account_ids = set(Cashbox.objects.exclude(account__isnull=True).values_list("account_id", flat=True))
    return Account.objects.exclude(pk__in=all_cashbox_account_ids - visible_account_ids)


@login_required
@permission_required("finance.view_account", raise_exception=True)
def accounts(request):
    visible_accounts = _accounts_visible_with_cashbox_scope(request.user)
    instance = get_object_or_404(visible_accounts, pk=request.GET.get("edit")) if request.GET.get("edit") else None
    form = AccountForm(request.POST or None, instance=instance)
    if request.method == "POST":
        if not request.user.has_perm("finance.change_account" if instance else "finance.add_account"):
            raise PermissionDenied
        if form.is_valid():
            form.save()
            messages.success(request, _("Account saved."))
            return redirect("account_list")
    rows = visible_accounts.select_related("parent").prefetch_related("children")
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("finance.export_account"):
            raise PermissionDenied
        return tables_response("chart_of_accounts.xlsx", [(_("Chart of accounts"),
            [_("Code"), _("Account"), _("Type"), _("Parent group"), _("Opening balance"), _("Active")],
            [[a.code, str(a), a.get_account_type_display(), str(a.parent or ""), a.opening_balance, a.is_active]
             for a in rows])])
    return render(request, "finance/accounting_list.html", {
        "title": _("Chart of accounts"), "form": form, "rows": rows, "kind": "accounts",
        "can_add": request.user.has_perm("finance.add_account"),
        "can_change": request.user.has_perm("finance.change_account"),
        "can_delete": request.user.has_perm("finance.delete_account"),
        "can_print": request.user.has_perm("finance.print_account"),
        "can_export": request.user.has_perm("finance.export_account"),
    })


@login_required
@permission_required("finance.view_account", raise_exception=True)
def account_delete(request, pk):
    if not request.user.has_perm("finance.delete_account"):
        raise PermissionDenied
    account = get_object_or_404(Account, pk=pk)
    if request.method == "POST":
        try:
            account.delete()
            messages.success(request, _("Account deleted."))
        except ProtectedError:
            messages.error(request, _("Accounts referenced by transactions or settings cannot be deleted. Deactivate it instead."))
    return redirect("account_list")


@login_required
@permission_required("finance.view_revenuesource", raise_exception=True)
def revenue_sources(request):
    instance = get_object_or_404(RevenueSource, pk=request.GET.get("edit")) if request.GET.get("edit") else None
    form = RevenueSourceForm(request.POST or None, instance=instance)
    if request.method == "POST":
        if not request.user.has_perm("finance.change_revenuesource" if instance else "finance.add_revenuesource"):
            raise PermissionDenied
        if form.is_valid():
            form.save()
            messages.success(request, _("Revenue source saved."))
            return redirect("revenue_sources")
    rows = RevenueSource.objects.select_related("income_account")
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("finance.export_revenuesource"):
            raise PermissionDenied
        return tables_response("revenue_sources.xlsx", [(_("Revenue sources"),
            [_("Name"), _("Income account"), _("Active")],
            [[str(s), str(s.income_account or ""), s.is_active] for s in rows])])
    return render(request, "finance/accounting_list.html", {
        "title": _("Other revenue sources"), "form": form, "rows": rows, "kind": "sources",
        "can_add": request.user.has_perm("finance.add_revenuesource"),
        "can_change": request.user.has_perm("finance.change_revenuesource"),
        "can_delete": request.user.has_perm("finance.delete_revenuesource"),
        "can_print": request.user.has_perm("finance.print_revenuesource"),
        "can_export": request.user.has_perm("finance.export_revenuesource"),
    })


@login_required
@permission_required("finance.view_revenuesource", raise_exception=True)
def revenue_source_delete(request, pk):
    if not request.user.has_perm("finance.delete_revenuesource"):
        raise PermissionDenied
    source = get_object_or_404(RevenueSource, pk=pk)
    if request.method == "POST":
        try:
            source.delete()
            messages.success(request, _("Revenue source deleted."))
        except ProtectedError:
            messages.error(request, _("Revenue sources with recorded receipts cannot be deleted. Deactivate the source instead."))
    return redirect("revenue_sources")


@login_required
@permission_required("finance.view_revenueentry", raise_exception=True)
def revenue_entries(request):
    instance = get_object_or_404(RevenueEntry, pk=request.GET.get("edit")) if request.GET.get("edit") else None
    form = RevenueEntryForm(request.POST or None, instance=instance, user=request.user)
    if request.method == "POST":
        if not request.user.has_perm("finance.change_revenueentry" if instance else "finance.add_revenueentry"):
            raise PermissionDenied
        if form.is_valid():
            c = form.cleaned_data
            err = locks.check(request.user, c["date"], [c["cashbox"]])
            if err:
                form.add_error(None, err)
            else:
                old = RevenueEntry.objects.get(pk=instance.pk) if instance else None
                entry = form.save(commit=False)
                if not instance:
                    entry.created_by = request.user
                entry.save()
                if old:
                    changes = {key: [str(getattr(old, key)), str(getattr(entry, key))]
                               for key in ("date", "source_id", "method_id", "cashbox_id", "amount", "reference", "notes")
                               if getattr(old, key) != getattr(entry, key)}
                    audit.log("update", entry, changes, user=request.user)
                else:
                    audit.log("create", entry, user=request.user)
                messages.success(request, _("Revenue receipt saved."))
                return redirect("revenue_entries")
    rows = RevenueEntry.objects.filter(cashbox__in=scope.cashboxes_for(request.user)).select_related(
        "source", "method", "cashbox").order_by("-date", "-id")
    start, end = _period(request)
    rows = rows.filter(date__range=(start, end))
    total = rows.aggregate(t=Sum("amount"))["t"] or Decimal("0")
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("finance.export_revenueentry"):
            raise PermissionDenied
        return tables_response("other_revenues.xlsx", [(_("Other revenues"),
            [_("Receipt"), _("Date"), _("Source"), _("Payment method"), _("Cashbox"), _("Reference"), _("Amount")],
            [[r.number, r.date, str(r.source), str(r.method), str(r.cashbox), r.reference, r.amount] for r in rows])])
    return render(request, "finance/accounting_list.html", {
        "title": _("Other revenue receipts"), "form": form, "rows": rows, "kind": "revenues",
        "total": total, "d1": start, "d2": end,
        "can_add": request.user.has_perm("finance.add_revenueentry"),
        "can_change": request.user.has_perm("finance.change_revenueentry"),
        "can_delete": request.user.has_perm("finance.delete_revenueentry"),
        "can_print": request.user.has_perm("finance.print_revenueentry"),
        "can_export": request.user.has_perm("finance.export_revenueentry"),
    })


@login_required
@permission_required("finance.delete_revenueentry", raise_exception=True)
def revenue_entry_delete(request, pk):
    entry = get_object_or_404(RevenueEntry, pk=pk, cashbox__in=scope.cashboxes_for(request.user))
    if request.method == "POST":
        err = locks.check(request.user, entry.date, [entry.cashbox])
        if err:
            messages.error(request, err)
        else:
            audit.log("delete", entry, user=request.user)
            entry.delete()
            messages.success(request, _("Revenue receipt deleted."))
    return redirect("revenue_entries")


@login_required
@permission_required("finance.view_party", raise_exception=True)
def parties(request):
    instance = get_object_or_404(Party, pk=request.GET.get("edit")) if request.GET.get("edit") else None
    form = PartyForm(request.POST or None, instance=instance)
    if request.method == "POST":
        if not request.user.has_perm("finance.change_party" if instance else "finance.add_party"):
            raise PermissionDenied
        if form.is_valid():
            party = form.save()
            audit.log("save", party, {"name": [None, party.name], "party_type": [None, party.party_type]})
            messages.success(request, _("Party saved."))
            return redirect("party_list")
    rows = Party.objects.all()
    if request.GET.get("type") in Party.Kind.values:
        rows = rows.filter(Q(party_type=request.GET["type"]) | Q(party_type=Party.Kind.BOTH))
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("finance.export_party"):
            raise PermissionDenied
        return tables_response("parties.xlsx", [(_("Debtors and creditors"),
            [_("Name"), _("Type"), _("Phone"), _("Email"), _("Tax / ID"), _("Opening balance"), _("Current balance"), _("Active")],
            [[str(p), p.get_party_type_display(), p.phone, p.email, p.tax_id, p.opening_balance, p.balance, p.is_active]
             for p in rows])])
    return render(request, "finance/accounting_list.html", {
        "title": _("Debtors & creditors"), "form": form, "rows": rows, "kind": "parties",
        "can_add": request.user.has_perm("finance.add_party"),
        "can_change": request.user.has_perm("finance.change_party"),
        "can_delete": request.user.has_perm("finance.delete_party"),
        "can_print": request.user.has_perm("finance.print_party"),
        "can_export": request.user.has_perm("finance.export_party"),
    })


@login_required
@permission_required("finance.delete_party", raise_exception=True)
def party_delete(request, pk):
    party = get_object_or_404(Party, pk=pk)
    if request.method == "POST":
        try:
            party.delete()
            messages.success(request, _("Party deleted."))
        except ProtectedError:
            messages.error(request, _("Parties with invoices or payments cannot be deleted. Deactivate the party instead."))
    return redirect("party_list")


@login_required
@permission_required("finance.view_invoice", raise_exception=True)
def invoices(request):
    instance = get_object_or_404(Invoice, pk=request.GET.get("edit")) if request.GET.get("edit") else None
    if instance and (instance.status == Invoice.Status.VOID or instance.settlements.exists()):
        messages.error(request, _("Invoices with payments or a void status cannot be edited."))
        return redirect("invoice_list")
    form = InvoiceForm(request.POST or None, request.FILES or None, instance=instance, user=request.user)
    if request.method == "POST":
        if not request.user.has_perm("finance.change_invoice" if instance else "finance.add_invoice"):
            raise PermissionDenied
        if form.is_valid():
            invoice = form.save(commit=False)
            if not instance:
                invoice.created_by = request.user
            with transaction.atomic():
                invoice.save()
                attachment = form.cleaned_data.get("attachment")
                if attachment:
                    InvoiceAttachment.objects.create(
                        invoice=invoice, filename=attachment.name[:150], content_type=form.attachment_type,
                        size=attachment.size, data=attachment.read(), uploaded_by=request.user)
            messages.success(request, _("Invoice %(n)s saved.") % {"n": invoice.number})
            return redirect("invoice_list")
    rows = Invoice.objects.select_related("party", "account").prefetch_related("settlements", "notes_set", "attachments")
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("finance.export_invoice"):
            raise PermissionDenied
        return tables_response("party_invoices.xlsx", [(_("Invoices"),
            [_("Number"), _("Party"), _("Direction"), _("Invoice date"), _("Due date"), _("Amount"), _("Remaining"), _("Status")],
            [[i.number, str(i.party), i.get_direction_display(), i.date, i.due_date or "", i.total_amount,
              i.remaining, i.get_status_display()] for i in rows])])
    return render(request, "finance/accounting_list.html", {
        "title": _("Invoices"), "form": form, "rows": rows, "kind": "invoices",
        "can_add": request.user.has_perm("finance.add_invoice"),
        "can_change": request.user.has_perm("finance.change_invoice"),
        "can_void": request.user.has_perm("finance.delete_invoice"),
        "can_print": request.user.has_perm("finance.print_invoice"),
        "can_export": request.user.has_perm("finance.export_invoice"),
    })


@login_required
@permission_required("finance.delete_invoice", raise_exception=True)
def invoice_void(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    if request.method == "POST":
        if invoice.settlements.exists():
            messages.error(request, _("An invoice with payments cannot be cancelled. Issue a credit note instead."))
        else:
            invoice.status = Invoice.Status.VOID
            invoice.save(update_fields=["status"])
            messages.success(request, _("Invoice cancelled."))
    return redirect("invoice_list")


@login_required
@permission_required("finance.print_invoice", raise_exception=True)
def invoice_print(request, pk):
    invoice = get_object_or_404(Invoice.objects.select_related("party", "account").prefetch_related("attachments"), pk=pk)
    return render(request, "finance/accounting_invoice.html", {"invoice": invoice})


@login_required
@permission_required("finance.view_invoice", raise_exception=True)
def invoice_attachment_view(request, pk, attachment_pk):
    attachment = get_object_or_404(InvoiceAttachment.objects.select_related("invoice"), pk=attachment_pk, invoice_id=pk)
    response = HttpResponse(bytes(attachment.data), content_type=attachment.content_type)
    suffix = {"application/pdf": ".pdf", "image/png": ".png", "image/webp": ".webp"}.get(
        attachment.content_type, ".jpg")
    response["Content-Disposition"] = f'inline; filename="invoice-{pk}-attachment-{attachment.pk}{suffix}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
@permission_required("finance.change_invoice", raise_exception=True)
def invoice_attachment_delete(request, pk, attachment_pk):
    attachment = get_object_or_404(InvoiceAttachment, pk=attachment_pk, invoice_id=pk)
    if request.method == "POST":
        audit.log("delete", attachment, {"filename": [attachment.filename, None]},
                  model="finance.InvoiceAttachment", user=request.user)
        attachment.delete()
        messages.success(request, _("Invoice attachment deleted."))
    return redirect("invoice_list")


@login_required
@permission_required("finance.view_invoicenote", raise_exception=True)
def invoice_notes(request):
    instance = get_object_or_404(InvoiceNote, pk=request.GET.get("edit")) if request.GET.get("edit") else None
    form = InvoiceNoteForm(request.POST or None, instance=instance)
    if request.method == "POST":
        if not request.user.has_perm("finance.change_invoicenote" if instance else "finance.add_invoicenote"):
            raise PermissionDenied
        if form.is_valid():
            old_invoice_id = instance.invoice_id if instance else None
            old = InvoiceNote.objects.get(pk=instance.pk) if instance else None
            note = form.save(commit=False)
            if not instance:
                note.created_by = request.user
            note.save()
            if old:
                keys = ("party_id", "invoice_id", "direction", "kind", "date", "amount", "account_id", "reason")
                changes = {key: [str(getattr(old, key)), str(getattr(note, key))]
                           for key in keys if getattr(old, key) != getattr(note, key)}
                audit.log("update", note, changes, user=request.user)
            else:
                audit.log("create", note, user=request.user)
            if old_invoice_id and old_invoice_id != note.invoice_id:
                Invoice.objects.get(pk=old_invoice_id).refresh_status()
            if note.invoice_id:
                note.invoice.refresh_status()
            messages.success(request, _("Adjustment note saved."))
            return redirect("invoice_notes")
    rows = InvoiceNote.objects.select_related("party", "invoice", "account")
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("finance.export_invoicenote"):
            raise PermissionDenied
        return tables_response("invoice_notes.xlsx", [(_("Credit and debit notes"),
            [_("Number"), _("Date"), _("Party"), _("Invoice"), _("Type"), _("Reason"), _("Amount")],
            [[n.number, n.date, str(n.party), n.invoice.number if n.invoice_id else "", str(n.get_kind_display()),
              n.reason, n.amount] for n in rows])])
    return render(request, "finance/accounting_list.html", {
        "title": _("Credit & debit notes"), "form": form, "rows": rows, "kind": "notes",
        "can_add": request.user.has_perm("finance.add_invoicenote"),
        "can_change": request.user.has_perm("finance.change_invoicenote"),
        "can_delete": request.user.has_perm("finance.delete_invoicenote"),
        "can_print": request.user.has_perm("finance.print_invoicenote"),
        "can_export": request.user.has_perm("finance.export_invoicenote"),
    })


@login_required
@permission_required("finance.delete_invoicenote", raise_exception=True)
def invoice_note_delete(request, pk):
    note = get_object_or_404(InvoiceNote, pk=pk)
    if request.method == "POST":
        invoice_id = note.invoice_id
        audit.log("delete", note, user=request.user)
        note.delete()
        if invoice_id:
            Invoice.objects.get(pk=invoice_id).refresh_status()
        messages.success(request, _("Adjustment note deleted."))
    return redirect("invoice_notes")


@login_required
@permission_required("finance.view_partypayment", raise_exception=True)
def collections(request):
    form = CollectionForm(request.POST or None, user=request.user)
    if request.method == "POST":
        if not request.user.has_perm("finance.add_partypayment"):
            raise PermissionDenied
        form = CollectionForm(request.POST, user=request.user)
        if form.is_valid():
            c = form.cleaned_data
            amount = c["amount"]
            allocations, errors, total = [], [], Decimal("0")
            party = c["party"]
            open_invoices = Invoice.objects.filter(party=party, direction=Invoice.Direction.RECEIVABLE).exclude(
                status=Invoice.Status.VOID).prefetch_related("settlements", "notes_set")
            for invoice in open_invoices:
                raw = request.POST.get(f"alloc_{invoice.pk}", "").strip()
                if not raw:
                    continue
                try:
                    value = parse_decimal(raw)
                except InvalidOperation:
                    errors.append(_("Enter a valid amount for invoice %(n)s.") % {"n": invoice.number})
                    continue
                if value < 0 or value > invoice.remaining:
                    errors.append(_("Allocation for %(n)s exceeds its remaining balance.") % {"n": invoice.number})
                elif value:
                    allocations.append((invoice, value))
                    total += value
            if total > amount:
                errors.append(_("Invoice allocations cannot exceed the collection amount. The remainder stays on account."))
            if errors:
                for error in errors:
                    form.add_error(None, error)
            else:
                with transaction.atomic():
                    payment = form.save(commit=False)
                    payment.created_by = request.user
                    payment.save()
                    for invoice, value in allocations:
                        InvoiceSettlement.objects.create(invoice=invoice, party_payment=payment, amount=value)
                        invoice.refresh_status()
                messages.success(request, _("Collection receipt %(n)s saved.") % {"n": payment.number})
                return redirect("collection_receipt", pk=payment.pk)
    rows = PartyPayment.objects.filter(cashbox__in=scope.cashboxes_for(request.user)).select_related(
        "party", "method", "cashbox").prefetch_related("settlements")
    start, end = _period(request)
    rows = rows.filter(date__range=(start, end))
    party_id = request.POST.get("party") if request.method == "POST" else request.GET.get("party")
    open_invoices = Invoice.objects.none()
    if party_id and str(party_id).isdigit():
        open_invoices = Invoice.objects.filter(party_id=party_id, direction=Invoice.Direction.RECEIVABLE).exclude(
            status__in=[Invoice.Status.PAID, Invoice.Status.VOID]).select_related("party").prefetch_related("settlements", "notes_set")
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("finance.export_partypayment"):
            raise PermissionDenied
        return tables_response("creditor_collections.xlsx", [(_("Collections"),
            [_("Receipt"), _("Date"), _("Party"), _("Payment method"), _("Cashbox"), _("Reference"), _("Amount")],
            [[p.number, p.date, str(p.party), str(p.method), str(p.cashbox), p.reference, p.amount] for p in rows])])
    return render(request, "finance/accounting_list.html", {
        "title": _("Creditor collections"), "form": form, "rows": rows, "kind": "collections",
        "open_invoices": open_invoices,
        "d1": start, "d2": end, "can_add": request.user.has_perm("finance.add_partypayment"),
        "can_print": request.user.has_perm("finance.print_partypayment"),
        "can_export": request.user.has_perm("finance.export_partypayment"),
    })


@login_required
@permission_required("finance.view_partypayment", raise_exception=True)
def collection_receipt(request, pk):
    payment = get_object_or_404(PartyPayment.objects.filter(cashbox__in=scope.cashboxes_for(request.user)).select_related(
        "party", "method", "cashbox"), pk=pk)
    return render(request, "finance/accounting_receipt.html", {
        "payment": payment, "can_print": request.user.has_perm("finance.print_partypayment")})


@login_required
@permission_required("reports.view_report_party_statement", raise_exception=True)
def party_statement(request, pk):
    party = get_object_or_404(Party, pk=pk)
    start, end = _period(request)
    lines = []
    for invoice in Invoice.objects.filter(party=party, date__lte=end).exclude(status=Invoice.Status.VOID):
        lines.append((invoice.date, invoice.number, _("Invoice"), invoice.total_amount if invoice.direction == Invoice.Direction.RECEIVABLE else -invoice.total_amount))
    for note in InvoiceNote.objects.filter(party=party, date__lte=end):
        lines.append((note.date, note.number, note.get_kind_display(), note.signed_amount))
    for payment in PartyPayment.objects.filter(party=party, date__lte=end):
        lines.append((payment.date, payment.number, _("Collection"), -payment.amount))
    for expense in Expense.objects.filter(party_invoice__party=party, date__lte=end):
        lines.append((expense.date, expense.number or "", _("Payment"), expense.amount))
    lines.sort(key=lambda l: (l[0], l[1]))
    balance = party.opening_balance
    output = []
    for d, ref, label, amount in lines:
        balance += amount
        if d >= start:
            output.append({"date": d, "reference": ref, "description": label, "amount": amount, "balance": balance})
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("reports.export_report_party_statement"):
            raise PermissionDenied
        return tables_response("party_statement.xlsx", [(_("Party statement"),
            [_("Date"), _("Reference"), _("Description"), _("Movement"), _("Balance")],
            [[r["date"], r["reference"], str(r["description"]), r["amount"], r["balance"]] for r in output])])
    return render(request, "finance/accounting_list.html", {
        "title": _("Statement: %(party)s") % {"party": party}, "rows": output, "kind": "statement",
        "party": party, "d1": start, "d2": end, "balance": balance,
        "can_export": request.user.has_perm("reports.export_report_party_statement"),
        "can_print": request.user.has_perm("reports.print_report_party_statement"),
    })


@login_required
@permission_required("reports.view_report_party_balances", raise_exception=True)
def party_balances_report(request):
    start, end = _period(request)
    rows = list(Party.objects.filter(is_active=True))
    invoices = Invoice.objects.exclude(status=Invoice.Status.VOID).filter(date__lte=end)
    invoice_totals = {(r["party_id"], r["direction"]): r["t"] for r in
                      invoices.values("party_id", "direction").annotate(t=Sum("total_amount"))}
    period_invoice_totals = {(r["party_id"], r["direction"]): r["t"] for r in
                             invoices.filter(date__range=(start, end)).values("party_id", "direction").annotate(t=Sum("total_amount"))}
    note_totals, period_note_totals = {}, {}
    notes = InvoiceNote.objects.filter(date__lte=end).filter(
        Q(invoice__isnull=True) | ~Q(invoice__status=Invoice.Status.VOID)).select_related("party", "invoice")
    for note in notes:
        note_totals[note.party_id] = note_totals.get(note.party_id, Decimal("0")) + note.signed_amount
        if note.date >= start:
            period_note_totals[note.party_id] = period_note_totals.get(note.party_id, Decimal("0")) + note.signed_amount
    collections = {r["party_id"]: r["t"] for r in PartyPayment.objects.filter(date__lte=end).values(
        "party_id").annotate(t=Sum("amount"))}
    period_collections = {r["party_id"]: r["t"] for r in PartyPayment.objects.filter(
        date__range=(start, end)).values("party_id").annotate(t=Sum("amount"))}
    expenses = {r["invoice__party_id"]: r["t"] for r in InvoiceSettlement.objects.filter(
        expense__date__lte=end).values("invoice__party_id").annotate(t=Sum("amount"))}
    period_expenses = {r["invoice__party_id"]: r["t"] for r in InvoiceSettlement.objects.filter(
        expense__date__range=(start, end)).values("invoice__party_id").annotate(t=Sum("amount"))}
    for party in rows:
        receivable_key = (party.pk, Invoice.Direction.RECEIVABLE)
        payable_key = (party.pk, Invoice.Direction.PAYABLE)
        party.receivable_invoiced = invoice_totals.get(receivable_key, Decimal("0"))
        party.payable_invoiced = invoice_totals.get(payable_key, Decimal("0"))
        party.notes_total = note_totals.get(party.pk, Decimal("0"))
        party.collections_total = collections.get(party.pk, Decimal("0"))
        party.expense_payments = expenses.get(party.pk, Decimal("0"))
        party.balance_at_end = (party.opening_balance + party.receivable_invoiced - party.payable_invoiced
                                + party.notes_total + party.expense_payments - party.collections_total)
        party.period_receivables = period_invoice_totals.get(receivable_key, Decimal("0"))
        party.period_payables = period_invoice_totals.get(payable_key, Decimal("0"))
        party.period_notes = period_note_totals.get(party.pk, Decimal("0"))
        party.period_collections = period_collections.get(party.pk, Decimal("0"))
        party.period_expenses = period_expenses.get(party.pk, Decimal("0"))
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("reports.export_report_party_balances"):
            raise PermissionDenied
        return tables_response("party_balances.xlsx", [(_("Party balances"),
            [_("Party"), _("Type"), _("Opening balance"), _("Receivable invoices"), _("Payable invoices"), _("Notes"),
             _("Collections"), _("Supplier payments"), _("Balance at end of period")],
            [[str(p), p.get_party_type_display(), p.opening_balance, p.period_receivables, p.period_payables, p.period_notes,
              p.period_collections, p.period_expenses, p.balance_at_end] for p in rows])])
    return render(request, "finance/accounting_list.html", {"title": _("Debtor & creditor balances"),
                                                             "rows": rows, "kind": "party_balances", "d1": start, "d2": end,
                                                             "can_export": request.user.has_perm("reports.export_report_party_balances"),
                                                             "can_print": request.user.has_perm("reports.print_report_party_balances")})


@login_required
@permission_required("reports.view_report_revenue_sources", raise_exception=True)
def revenue_source_report(request):
    start, end = _period(request)
    visible_boxes = scope.cashboxes_for(request.user)
    rows = list(RevenueSource.objects.filter(entries__date__range=(start, end), entries__cashbox__in=visible_boxes).annotate(
        collected=Sum("entries__amount", filter=Q(entries__cashbox__in=visible_boxes))).order_by("name"))
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("reports.export_report_revenue_sources"):
            raise PermissionDenied
        return tables_response("revenue_sources.xlsx", [(_("Other revenues by source"),
            [_("Revenue source"), _("Amount")], [[str(s), s.collected] for s in rows])])
    return render(request, "finance/accounting_list.html", {"title": _("Other revenues by source"),
                                                             "rows": rows, "kind": "source_report", "d1": start, "d2": end,
                                                             "can_export": request.user.has_perm("reports.export_report_revenue_sources"),
                                                             "can_print": request.user.has_perm("reports.print_report_revenue_sources")})


@login_required
@permission_required("reports.view_report_invoice_ageing", raise_exception=True)
def invoice_ageing(request):
    start, as_of = _period(request)
    rows = Invoice.objects.exclude(status__in=[Invoice.Status.VOID, Invoice.Status.PAID]).filter(
        due_date__lt=as_of).select_related("party").prefetch_related("settlements", "notes_set")
    data = []
    for invoice in rows:
        days = (as_of - invoice.due_date).days if invoice.due_date else 0
        data.append({"invoice": invoice, "days": days,
                     "bucket": "0-30" if days <= 30 else "31-60" if days <= 60 else "61-90" if days <= 90 else "90+"})
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("reports.export_report_invoice_ageing"):
            raise PermissionDenied
        return tables_response("invoice_ageing.xlsx", [(_("Invoice ageing"),
            [_("Invoice"), _("Party"), _("Direction"), _("Due date"), _("Days overdue"), _("Ageing"), _("Remaining")],
            [[r["invoice"].number, str(r["invoice"].party), r["invoice"].get_direction_display(), r["invoice"].due_date,
              r["days"], r["bucket"], r["invoice"].remaining] for r in data])])
    return render(request, "finance/accounting_list.html", {"title": _("Invoice ageing"), "rows": data, "kind": "ageing",
                                                             "d1": start, "d2": as_of,
                                                             "can_export": request.user.has_perm("reports.export_report_invoice_ageing"),
                                                             "can_print": request.user.has_perm("reports.print_report_invoice_ageing")})


@login_required
@permission_required("reports.view_report_account_ledger", raise_exception=True)
def account_ledger_report(request):
    start, end = _period(request)
    boxes = list(scope.cashboxes_with_balance_access(request.user).select_related("account"))
    visible_ids = _accounts_visible_with_cashbox_scope(request.user).values("pk")
    accounts = list(Account.objects.filter(is_active=True, pk__in=visible_ids).select_related("parent"))
    movement = {a.pk: {"debit": Decimal("0"), "credit": Decimal("0")} for a in accounts}

    def add(account_id, side, amount):
        if account_id in movement:
            movement[account_id][side] += amount or Decimal("0")

    from .models import PaymentAllocation
    from core.models import FeeCategory
    allocations = PaymentAllocation.objects.valid().filter(payment__date__range=(start, end)).select_related("category")
    for line in allocations:
        add(line.category.account_id, "credit", line.amount)
    for item in RevenueEntry.objects.filter(date__range=(start, end)).select_related("source"):
        add(item.source.income_account_id, "credit", item.amount)
    expenses = Expense.objects.filter(date__range=(start, end)).select_related("category", "item")
    for expense in expenses:
        if expense.party_invoice_id:
            continue
        account_id = (expense.item.account_id if expense.item_id and expense.item.account_id
                      else expense.category.account_id)
        add(account_id, "debit", expense.amount)
    for invoice in Invoice.objects.exclude(status=Invoice.Status.VOID).filter(
            date__range=(start, end)).select_related("account"):
        if invoice.direction == Invoice.Direction.RECEIVABLE:
            add(invoice.account_id, "credit", invoice.total_amount)
        else:
            add(invoice.account_id, "debit", invoice.total_amount)
    for note in InvoiceNote.objects.filter(date__range=(start, end)).filter(
            Q(invoice__isnull=True) | ~Q(invoice__status=Invoice.Status.VOID)).select_related("account", "invoice", "party"):
        aid = note.account_id or (note.invoice.account_id if note.invoice_id else None)
        if not aid:
            continue
        direction = note.invoice.direction if note.invoice_id else (note.direction or (
            Invoice.Direction.RECEIVABLE if note.party.party_type == Party.Kind.CREDITOR else Invoice.Direction.PAYABLE))
        is_credit = note.kind == InvoiceNote.Kind.CREDIT
        debit = (direction == Invoice.Direction.RECEIVABLE) == is_credit
        add(aid, "debit" if debit else "credit", note.amount)
    from .services import box_flows
    flows = box_flows(boxes, start, end)
    for box in boxes:
        add(box.account_id, "debit", flows[box.pk]["in"])
        add(box.account_id, "credit", flows[box.pk]["out"])
    rows = []
    for account in accounts:
        values = movement[account.pk]
        rows.append({"account": account, "opening": account.opening_balance,
                     "debit": values["debit"], "credit": values["credit"],
                     "closing": account.opening_balance + values["debit"] - values["credit"]})
    if request.GET.get("export") == "xlsx":
        if not request.user.has_perm("reports.export_report_account_ledger"):
            raise PermissionDenied
        return tables_response("account_ledger.xlsx", [(_("Account ledger"),
            [_("Account code"), _("Account"), _("Type"), _("Opening balance"), _("Debit"), _("Credit"), _("Closing balance")],
            [[r["account"].code, str(r["account"]), r["account"].get_account_type_display(), r["opening"],
              r["debit"], r["credit"], r["closing"]] for r in rows])])
    return render(request, "finance/accounting_list.html", {"title": _("Account ledger / trial summary"),
                                                             "rows": rows, "kind": "account_ledger",
                                                             "d1": start, "d2": end, "can_export": request.user.has_perm("reports.export_report_account_ledger"),
                                                             "can_print": request.user.has_perm("reports.print_report_account_ledger")})
