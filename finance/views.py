from datetime import date as _date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _

from core import audit, locks, scope
from core import appearance as _ap
from core.filters import Filters, ids as qids, strs
from core.models import AcademicTerm, Cashbox, ExpenseItem, FeeCategory, GradeLevel, PaymentMethod, Section
from core.numbers import parse_decimal
from students.models import Student
from .forms import (ReceiptBookForm, PaymentForm, ExpenseForm, TransferForm, AdvanceForm, CashCountForm)
from .models import (ReceiptBook, Payment, PaymentAllocation, Expense, ExpenseAttachment, CashboxTransfer, CashCount,
                     Advance, AdvanceSettlement, Invoice, InvoiceSettlement)
from . import services as S


def _date_param(request, key, default):
    try:
        return _date.fromisoformat(request.GET.get(key, ""))
    except ValueError:
        return default


def _period(request, default_from=None):
    today = _date.today()
    d1, d2 = _date_param(request, "from", default_from or today.replace(day=1)), _date_param(request, "to", today)
    return (d2, d1) if d2 < d1 else (d1, d2)


# ---- Receipt books ----------------------------------------------------------
@login_required
@permission_required("finance.view_receiptbook", raise_exception=True)
def book_list(request):
    return render(request, "finance/books.html", {"books": ReceiptBook.objects.select_related("collector")})


@login_required
def book_form(request, pk=None):
    if not request.user.has_perm("finance.change_receiptbook" if pk else "finance.add_receiptbook"):
        raise PermissionDenied
    inst = get_object_or_404(ReceiptBook, pk=pk) if pk else None
    form = ReceiptBookForm(request.POST or None, instance=inst)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, _("Saved."))
        return redirect("book_list")
    return render(request, "finance/book_form.html", {"form": form, "editing": bool(pk)})


@login_required
@permission_required("finance.delete_receiptbook", raise_exception=True)
def book_delete(request, pk):
    book = get_object_or_404(ReceiptBook, pk=pk)
    if request.method == "POST":
        if book.payments.exists():
            messages.error(request, _("This book has receivables and cannot be deleted. Deactivate it instead."))
        else:
            book.delete(); messages.success(request, _("Deleted."))
    return redirect("book_list")


# ---- Receivables ------------------------------------------------------------
def filtered_payments(request, F=None):
    F = F or Filters(request)
    p = F.params
    qs = Payment.objects.select_related("student__grade", "student__section", "method", "receipt_book", "term", "cashbox")
    qs = F.apply_students(qs, "student__", terms=False, year=False)
    if F.terms:
        qs = qs.filter(term__in=F.terms)
    if F.year:
        qs = qs.filter(term__year_id=F.year)
    if F.q:
        cond = Q(student__full_name__icontains=F.q) | Q(student__code__icontains=F.q) | Q(reference__icontains=F.q)
        if F.q.isdigit():
            cond |= Q(receipt_no=int(F.q))
        qs = qs.filter(cond)
    for key, field in (("method", "method_id"), ("cashbox", "cashbox_id"), ("book", "receipt_book_id")):
        v = qids(p, key)
        if v:
            qs = qs.filter(**{f"{field}__in": v})
    cats = qids(p, "category")
    if cats:
        qs = qs.filter(pk__in=PaymentAllocation.objects.filter(category__in=cats).values("payment_id"))
    status = strs(p, "status", {"valid", "void"}) or ["valid"]       # void receivables are hidden unless asked for
    if status == ["void"]:
        qs = qs.filter(is_void=True)
    elif status == ["valid"]:
        qs = qs.filter(is_void=False)
    d1, d2 = p.get("from", ""), p.get("to", "")
    try:
        if d1: qs = qs.filter(date__gte=_date.fromisoformat(d1))
        if d2: qs = qs.filter(date__lte=_date.fromisoformat(d2))
    except ValueError:
        pass
    return qs.order_by("-date", "-id"), {"status": status, "d1": d1, "d2": d2, "methods": qids(p, "method"), "cashboxes": qids(p, "cashbox"),
                                         "categories": cats}


@login_required
@permission_required("finance.view_payment", raise_exception=True)
def payment_list(request):
    F = Filters(request)
    qs, x = filtered_payments(request, F)
    agg = PaymentAllocation.objects.filter(payment__in=qs.filter(is_void=False).values("pk"))
    if x.get("categories"):                       # category filter: the total counts only those fee items
        agg = agg.filter(category__in=x["categories"])
    totals = {"count": qs.filter(is_void=False).count(), "amount": S._sum(agg),
              "students": qs.values("student").distinct().count(), "void": qs.filter(is_void=True).count(),
              "by_method": list(agg.values("payment__method__name").annotate(t=Sum("amount")).order_by("-t"))}
    rows = qs.prefetch_related("allocations")
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        return tables_response("receivables.xlsx", [(_("Receivables"),
            [_("Date"), _("Receipt"), _("Student ID"), _("Student"), _("Grade level"), _("Section"), _("Term"), _("Payment method"),
             _("Cashbox"), _("Status"), _("Amount")],
            [[p.date, f"{p.receipt_book.book_number}/{p.receipt_no}", p.student.code, p.student.full_name, str(p.student.grade),
              str(p.student.section), p.term.label if p.term else "", str(p.method), str(p.cashbox or ""),
              _("Void") if p.is_void else _("Valid"), p.total] for p in rows] +
            [["", _("Total"), "", "", "", "", "", "", "", "", totals["amount"]]])])
    print_mode = request.GET.get("print") == "1"
    page = Paginator(rows, 50).get_page(request.GET.get("page")) if not print_mode else None
    return render(request, "finance/payments.html", {
        "payments": rows if print_mode else page, "page": page, "qs_keep": F.querystring(), "totals": totals, "F": F, "x": x,
        "print_mode": print_mode, "grades": GradeLevel.objects.all(), "terms": AcademicTerm.objects.select_related("year"),
        "sections": scope.sections_for(request.user), "methods": PaymentMethod.objects.all(),
        "cashboxes": scope.cashboxes_for(request.user), "status_choices": [("valid", _("Valid")), ("void", _("Void"))]})


def _scoped_payment(request, pk):
    return get_object_or_404(Payment.objects.for_user(request.user), pk=pk)


@login_required
def payment_form(request, pk=None):
    if not request.user.has_perm("finance.change_payment" if pk else "finance.add_payment"):
        raise PermissionDenied
    inst = get_object_or_404(Payment.objects.for_user(request.user).prefetch_related("allocations"), pk=pk) if pk else None
    if inst and inst.is_void:
        messages.error(request, _("A void receivable cannot be edited."))
        return redirect("payment_detail", pk=pk)
    initial, posted_amounts = {}, {}
    if inst:
        initial = {"student": inst.student.pick_label, "date": inst.date, "method": inst.method_id,
                   "receipt_book": inst.receipt_book_id, "receipt_no": inst.receipt_no, "reference": inst.reference,
                   "notes": inst.notes, "cashbox": inst.cashbox_id}
        posted_amounts = {a.category_id: f"{a.amount:.2f}" for a in inst.allocations.all()}
    else:
        pre = Student.objects.for_user(request.user).filter(pk=request.GET.get("student") or 0).first()
        if pre:
            initial["student"] = pre.pick_label
        my_book = (ReceiptBook.objects.filter(is_active=True, collector=request.user).first()
                   or ReceiptBook.objects.filter(is_active=True).first())
        if my_book:
            initial.update(receipt_book=my_book.pk, receipt_no=my_book.next_no)
    form = PaymentForm(request.POST or None, initial=initial, instance=inst, user=request.user)
    if request.method == "POST" and form.is_valid():
        c = form.cleaned_data
        probe = Payment(method=c["method"], receipt_book=c["receipt_book"], created_by=inst.created_by if inst else request.user)
        new_box = c["cashbox"] or S.default_cashbox_for_payment(probe)
        err = locks.check(request.user, c["date"], [new_box]) or (locks.check(request.user, inst.date, [inst.cashbox]) if inst else None)
        if err:
            form.add_error(None, err)
        else:
            try:
                with transaction.atomic():
                    if inst:
                        p = inst
                        old = {"total": str(p.total)}
                        if p.student_id != form.student_obj.pk:
                            p.term = None             # another ledger: its term is derived again on save
                        p.student, p.date, p.method = form.student_obj, c["date"], c["method"]
                        p.receipt_book, p.receipt_no, p.reference, p.notes = c["receipt_book"], c["receipt_no"], c["reference"], c["notes"]
                        p.cashbox = c["cashbox"]          # None -> re-derived from method / recipient on save
                        p.save(); p.allocations.all().delete()
                    else:
                        p = Payment.objects.create(student=form.student_obj, date=c["date"], method=c["method"],
                                                   receipt_book=c["receipt_book"], receipt_no=c["receipt_no"], cashbox=c["cashbox"],
                                                   reference=c["reference"], notes=c["notes"], created_by=request.user)
                    PaymentAllocation.objects.bulk_create(
                        [PaymentAllocation(payment=p, category=cat, amount=a) for cat, a in form.allocations])
                    audit.log("allocations", p, {"lines": [[str(cat), str(a)] for cat, a in form.allocations],
                                                 **({"old_total": old["total"]} if inst else {})})
            except IntegrityError:
                form.add_error("receipt_no", _("This receipt number is already used."))
            else:
                messages.success(request, _("Receivable saved."))
                return redirect("payment_detail", pk=p.pk)

    students = list(Student.objects.for_user(request.user).filter(status=Student.Status.ACTIVE).select_related("grade", "term__year"))
    if inst and inst.student not in students:
        students.append(inst.student)
    books = {b.pk: {"next": b.next_no, "start": b.start_no, "end": b.end_no}
             for b in ReceiptBook.objects.filter(is_active=True)}
    cats = list(FeeCategory.objects.filter(kind="fee", is_active=True))
    data = {"codes": {s.code: s.pk for s in students}, "labels": {s.pick_label: s.pk for s in students},
            "dues": S.category_dues(students), "books": books}
    amounts = [{"cat": c, "value": request.POST.get(f"amt_{c.pk}", posted_amounts.get(c.pk, "") if request.method != "POST" else "")} for c in cats]
    return render(request, "finance/payment_form.html", {
        "form": form, "students": students, "amounts": amounts, "req": form.required_names, "data": data, "has_books": bool(books), "editing": bool(inst), "payment": inst})


@login_required
@permission_required("finance.view_payment", raise_exception=True)
def payment_detail(request, pk):
    p = get_object_or_404(Payment.objects.for_user(request.user).select_related(
        "student__grade", "student__section", "method", "receipt_book", "created_by", "cashbox", "voided_by", "term"), pk=pk)
    return render(request, "finance/receipt.html", {"p": p, "allocs": p.allocations.select_related("category"),
                                                    "can_delete": (request.user.has_perm("finance.delete_payment")
                                                                   and _ap.get()["allow_receipt_delete"]),
                                                    "half": request.GET.get("size") == "half"})


@login_required
@permission_required("finance.void_payment", raise_exception=True)
def payment_void(request, pk):
    p = _scoped_payment(request, pk)
    if request.method == "POST" and not p.is_void:
        reason = request.POST.get("reason", "").strip()
        err = locks.check(request.user, p.date, [p.cashbox])
        if not reason:
            messages.error(request, _("Enter the reason for voiding."))
        elif err:
            messages.error(request, err)
        else:
            p.is_void, p.void_reason, p.voided_by, p.voided_at = True, reason[:255], request.user, timezone.now()
            p.save()
            messages.success(request, _("Receivable voided. The receipt number stays used; the amount no longer counts."))
    return redirect("payment_detail", pk=pk)


@login_required
@permission_required("finance.delete_payment", raise_exception=True)
def payment_delete(request, pk):
    p = _scoped_payment(request, pk)
    if request.method == "POST":
        if not _ap.get()["allow_receipt_delete"]:      # applies to everyone, administrators included
            messages.error(request, _("Deleting receivables is turned off in Settings. Void the receivable instead."))
            return redirect("payment_detail", pk=pk)
        err = locks.check(request.user, p.date, [p.cashbox])
        if err:
            messages.error(request, err)
            return redirect("payment_detail", pk=pk)
        p.delete(); messages.success(request, _("Receivable deleted. The receipt number is free again."))
    return redirect("payment_list")


# ---- Expenses -----------------------------------------------------------------
def _expense_ctx_common(user):
    return {"items": ExpenseItem.objects.filter(is_active=True).select_related("category").prefetch_related("revenue_items"),
            "cash_ids": list(PaymentMethod.objects.filter(is_cash=True).values_list("pk", flat=True)),
            "item_revenue": {str(i.pk): (i.default_revenue_item().pk if i.default_revenue_item() else "")
                             for i in ExpenseItem.objects.filter(is_active=True).select_related("category")}}


def _save_expense(request, form, inst=None):
    c = form.cleaned_data
    e = inst or Expense(created_by=request.user)
    old_invoice = Invoice.objects.filter(pk=e.party_invoice_id).first() if e.party_invoice_id else None
    e.date, e.category, e.item, e.amount = c["date"], c["category"], c["item"], c["amount"]
    e.method, e.cashbox, e.description = c["method"], c["cashbox"], c["description"]
    e.cashier = e.cashbox.cashier if (e.cashbox and e.cashbox.cashier_id) else None
    e.section, e.revenue_item, e.vat_amount = c.get("section"), c.get("revenue_item"), c.get("vat_amount") or Decimal("0")
    e.party_invoice = c.get("party_invoice")
    with transaction.atomic():
        e.save()
        if e.party_invoice_id:
            InvoiceSettlement.objects.update_or_create(
                expense=e, defaults={"invoice": e.party_invoice, "amount": e.amount})
        else:
            InvoiceSettlement.objects.filter(expense=e).delete()
        if old_invoice:
            old_invoice.refresh_status()
        if e.party_invoice_id:
            e.party_invoice.refresh_status()
    f = c.get("attachment")
    if f:
        ExpenseAttachment.objects.create(expense=e, filename=f.name[:150], content_type=form.attachment_type, size=f.size,
                                         data=f.read(), uploaded_by=request.user)
    return e


def _expense_guard(request, form, inst=None):
    """Locks + overdraft rule for cash boxes. Returns True when the expense may be saved."""
    c = form.cleaned_data
    err = locks.check(request.user, c["date"], [c["cashbox"]]) or (locks.check(request.user, inst.date, [inst.cashbox]) if inst else None)
    if err:
        form.add_error(None, err); return False
    box = c["cashbox"]
    if box is not None and box.is_cash:
        back = inst.amount if (inst and inst.cashbox_id == box.pk) else Decimal("0")
        ok, avail = S.check_outflow(box, c["amount"], back)
        if not ok:
            msg = _("Insufficient balance. Available: %(a)s") % {"a": _ap.money(avail)}
            if S.overdraft_blocks():
                form.add_error("amount", msg); return False
            messages.warning(request, _("Note: the balance of %(c)s is now negative.") % {"c": box})
    return True


def filtered_expenses(request, F=None):
    F = F or Filters(request)
    p = F.params
    qs = Expense.objects.for_user(request.user).select_related("category", "item", "method", "cashbox", "advance", "section", "revenue_item")
    raw = p.getlist("section")
    if raw:                                    # "0" = general / shared expenses (no section)
        cond = Q(section__in=[int(v) for v in raw if v.isdigit() and v != "0"])
        if "0" in raw:
            cond |= Q(section__isnull=True)
        qs = qs.filter(cond)
    for key, field in (("category", "category_id"), ("item", "item_id"), ("cashbox", "cashbox_id"), ("method", "method_id")):
        v = qids(p, key)
        if v:
            qs = qs.filter(**{f"{field}__in": v})
    rev = p.getlist("revenue")
    if rev:
        cond = Q(revenue_item__in=[int(r) for r in rev if r.isdigit() and r != "0"])
        if "0" in rev:
            cond |= Q(revenue_item__isnull=True)
        qs = qs.filter(cond)
    d1, d2 = p.get("from", ""), p.get("to", "")
    try:
        if d1: qs = qs.filter(date__gte=_date.fromisoformat(d1))
        if d2: qs = qs.filter(date__lte=_date.fromisoformat(d2))
    except ValueError:
        pass
    if F.q:
        qs = qs.filter(Q(description__icontains=F.q) | Q(number__icontains=F.q))
    return qs.order_by("-date", "-id"), {"d1": d1, "d2": d2, "cats": qids(p, "category"), "items": qids(p, "item"),
                                         "boxes": qids(p, "cashbox"), "methods": qids(p, "method"), "secs": p.getlist("section"), "rev": rev}


@login_required
@permission_required("finance.view_expense", raise_exception=True)
def expense_page(request):
    form = ExpenseForm(user=request.user)
    if request.method == "POST":
        if not request.user.has_perm("finance.add_expense"):
            raise PermissionDenied
        form = ExpenseForm(request.POST, request.FILES, user=request.user)
        if form.is_valid() and _expense_guard(request, form):
            _save_expense(request, form)
            messages.success(request, _("Expense saved."))
            return redirect("expense_page")
    F = Filters(request)
    expenses, x = filtered_expenses(request, F)
    today = _date.today()
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        return tables_response("expenses.xlsx", [(_("Expenses"),
            [_("Number"), _("Date"), _("Expense category"), _("Expense item"), _("Revenue item"), _("Section"), _("Payment method"),
             _("Cashbox"), _("Description"), _("VAT included"), _("Amount")],
            [[e.number or "", e.date, str(e.category), e.item.label if e.item else "", str(e.revenue_item or ""), str(e.section or _("General")),
              str(e.method or ""), str(e.cashbox or ""), e.description, e.vat_amount, e.amount] for e in expenses] +
            [["", "", _("Total"), "", "", "", "", "", "", S._sum(expenses, "vat_amount"), S._sum(expenses)]])])
    print_mode = request.GET.get("print") == "1"
    month_total = S._sum(Expense.objects.for_user(request.user).filter(date__year=today.year, date__month=today.month))
    visible = scope.cashboxes_for(request.user, active_only=True)
    page = Paginator(expenses.prefetch_related("attachments"), 100).get_page(request.GET.get("page")) if not print_mode else None
    sec_opts = ([("0", _("General / shared"))] + [(s.pk, str(s)) for s in scope.sections_for(request.user)])
    show_results = request.user.has_perm("core.view_financial_results")
    show_cash_balances = request.user.has_perm("core.view_cashbox_balances") or request.user.has_perm("core.view_own_cashbox_balances")
    ctx = {"form": form, "expenses": expenses if print_mode else page, "page": page, "print_mode": print_mode, "x": x, "F": F,
           "qs_keep": F.querystring(), "total": S._sum(expenses) if show_results else None,
           "month_total": month_total if show_results else None,
           "show_results": show_results,
           "balances": S.cashbox_balances(scope.cashboxes_with_balance_access(request.user)) if show_cash_balances else [],
           "categories": FeeCategory.objects.filter(kind="expense"),
           "all_items": ExpenseItem.objects.select_related("category"), "cashboxes": scope.cashboxes_for(request.user),
           "methods": PaymentMethod.objects.all(), "sec_opts": sec_opts,
           "rev_opts": [("0", _("Not linked"))] + [(c.pk, str(c)) for c in FeeCategory.objects.filter(kind="fee")]}
    ctx.update(_expense_ctx_common(request.user))
    return render(request, "finance/expenses.html", ctx)


def _scoped_expense(request, pk):
    return get_object_or_404(Expense.objects.for_user(request.user), pk=pk)


@login_required
def expense_edit(request, pk):
    if not request.user.has_perm("finance.change_expense"):
        raise PermissionDenied
    e = _scoped_expense(request, pk)
    if e.settlement_id:
        messages.error(request, _("This expense belongs to an advance settlement. Edit the settlement instead."))
        return redirect("advance_list")
    init = {"category": e.category_id, "item": e.item_id, "method": e.method_id, "cashbox": e.cashbox_id, "section": e.section_id,
            "revenue_item": e.revenue_item_id, "vat_amount": e.vat_amount, "date": e.date, "amount": e.amount, "description": e.description}
    init["party_invoice"] = e.party_invoice_id
    form = ExpenseForm(request.POST or None, request.FILES or None, initial=init, user=request.user, linked_expense=e)
    if request.method == "POST" and form.is_valid() and _expense_guard(request, form, e):
        _save_expense(request, form, e)
        messages.success(request, _("Saved."))
        return redirect("expense_page")
    ctx = {"form": form, "editing": True, "expense": e, "attachments": e.attachments.all()}
    ctx.update(_expense_ctx_common(request.user))
    return render(request, "finance/expense_edit.html", ctx)


@login_required
@permission_required("finance.delete_expense", raise_exception=True)
def expense_delete(request, pk):
    if request.method == "POST":
        e = _scoped_expense(request, pk)
        err = locks.check(request.user, e.date, [e.cashbox])
        if e.settlement_id:
            messages.error(request, _("This expense belongs to an advance settlement. Delete the settlement instead."))
        elif err:
            messages.error(request, err)
        else:
            invoice = e.party_invoice
            e.delete()
            if invoice:
                invoice.refresh_status()
            messages.success(request, _("Deleted."))
    return redirect("expense_page")


@login_required
@permission_required("finance.view_expense", raise_exception=True)
def attachment_view(request, pk):
    a = get_object_or_404(ExpenseAttachment.objects.select_related("expense"), pk=pk,
                          expense__in=Expense.objects.for_user(request.user))
    r = HttpResponse(bytes(a.data), content_type=a.content_type)
    r["Content-Disposition"] = f'inline; filename="attachment-{a.pk}{ {"application/pdf": ".pdf", "image/png": ".png", "image/webp": ".webp"}.get(a.content_type, ".jpg") }"'
    r["X-Content-Type-Options"] = "nosniff"
    return r


@login_required
@permission_required("finance.change_expense", raise_exception=True)
def attachment_delete(request, pk):
    a = get_object_or_404(ExpenseAttachment, pk=pk, expense__in=Expense.objects.for_user(request.user))
    eid = a.expense_id
    if request.method == "POST":
        audit.log("delete", a, {"filename": [a.filename, None]}, model="finance.ExpenseAttachment")
        a.delete(); messages.success(request, _("Deleted."))
    return redirect("expense_edit", pk=eid)


# ---- Cashbox transfers ---------------------------------------------------------
def _can_decide(user, t):
    return user.has_perm("finance.confirm_cashboxtransfer") or t.to_box.users.filter(pk=user.pk).exists()


def filtered_transfers(request):
    p = request.GET
    visible = scope.cashboxes_for(request.user)
    qs = CashboxTransfer.objects.filter(Q(from_box__in=visible) | Q(to_box__in=visible)).select_related(
        "from_box", "to_box", "created_by", "decided_by").distinct()
    for key, field in (("from_box", "from_box_id"), ("to_box", "to_box_id")):
        v = qids(p, key)
        if v:
            qs = qs.filter(**{f"{field}__in": v})
    box = qids(p, "cashbox")
    if box:
        qs = qs.filter(Q(from_box__in=box) | Q(to_box__in=box))
    st = strs(p, "status", set(CashboxTransfer.Status.values))
    if st:
        qs = qs.filter(status__in=st)
    d1, d2 = p.get("from", ""), p.get("to", "")
    try:
        if d1: qs = qs.filter(date__gte=_date.fromisoformat(d1))
        if d2: qs = qs.filter(date__lte=_date.fromisoformat(d2))
    except ValueError:
        pass
    return qs.order_by("-date", "-id"), {"d1": d1, "d2": d2, "status": st, "from_box": qids(p, "from_box"), "to_box": qids(p, "to_box"), "boxes": box}


@login_required
def transfer_list(request):
    """Transfer register + new transfer. Needs the transfers view right or the Transfer register report right."""
    u = request.user
    if not (u.has_perm("finance.view_cashboxtransfer") or u.has_perm("reports.view_report_transfers")):
        raise PermissionDenied
    form = TransferForm(user=u)
    if request.method == "POST":
        if not u.has_perm("finance.add_cashboxtransfer"):
            raise PermissionDenied
        form = TransferForm(request.POST, user=u)
        if form.is_valid():
            t = form.save(commit=False)
            err = locks.check(u, t.date, [t.from_box, t.to_box])
            if err:
                form.add_error(None, err)
            else:
                t.created_by = u
                t.status = CashboxTransfer.Status.PENDING if _ap.get().get("transfer_confirmation") else CashboxTransfer.Status.CONFIRMED
                t.save()
                if form.warning:
                    messages.warning(request, form.warning)
                messages.success(request, (_("Transfer %(n)s saved and waiting for confirmation.") if t.status == "pending"
                                           else _("Transfer %(n)s saved.")) % {"n": t.number})
                return redirect("transfer_list")
    qs, x = filtered_transfers(request)
    tot = {"count": qs.count(), "confirmed": S._sum(qs.filter(status="confirmed")), "pending": S._sum(qs.filter(status="pending")),
           "rejected": S._sum(qs.filter(status="rejected"))}
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        return tables_response("transfer_register.xlsx", [(_("Transfer register"),
            [_("Number"), _("Date"), _("From cashbox"), _("To cashbox"), _("Amount"), _("Status"), _("Reference"), _("Notes"),
             _("Created by"), _("Decided by")],
            [[t.number, t.date, str(t.from_box), str(t.to_box), t.amount, t.get_status_display(), t.reference, t.note,
              t.created_by.username if t.created_by else "", t.decided_by.username if t.decided_by else ""] for t in qs] +
            [["", "", "", _("Total confirmed"), tot["confirmed"], "", "", "", "", ""]])])
    print_mode = request.GET.get("print") == "1"
    page = Paginator(qs, 100).get_page(request.GET.get("page")) if not print_mode else None
    rows = list(qs if print_mode else page.object_list)
    for t in rows:
        t.can_decide = t.status == "pending" and _can_decide(u, t)
    return render(request, "finance/transfers.html", {
        "form": form, "rows": rows, "page": page, "x": x, "tot": tot, "print_mode": print_mode, "qs_keep": request.GET.urlencode(),
        "boxes": scope.cashboxes_for(u), "statuses": CashboxTransfer.Status.choices,
        "open_modal": request.method == "POST", "confirmation": _ap.get().get("transfer_confirmation")})


def _scoped_transfer(request, pk):
    visible = scope.cashboxes_for(request.user)
    return get_object_or_404(CashboxTransfer.objects.filter(Q(from_box__in=visible) | Q(to_box__in=visible)).distinct(), pk=pk)


@login_required
def transfer_edit(request, pk):
    if not request.user.has_perm("finance.change_cashboxtransfer"):
        raise PermissionDenied
    t = _scoped_transfer(request, pk)
    if t.status == CashboxTransfer.Status.REJECTED:
        messages.error(request, _("A rejected transfer cannot be edited."))
        return redirect("transfer_list")
    old_date, old_boxes = t.date, [t.from_box, t.to_box]
    form = TransferForm(request.POST or None, instance=t, user=request.user)
    if request.method == "POST" and form.is_valid():
        err = locks.check(request.user, form.cleaned_data["date"], [form.cleaned_data["from_box"], form.cleaned_data["to_box"]]) \
            or locks.check(request.user, old_date, old_boxes)
        if err:
            form.add_error(None, err)
        else:
            form.save()
            if form.warning:
                messages.warning(request, form.warning)
            messages.success(request, _("Saved."))
            return redirect("transfer_list")
    return render(request, "finance/transfer_edit.html", {"form": form, "t": t})


@login_required
@permission_required("finance.delete_cashboxtransfer", raise_exception=True)
def transfer_delete(request, pk):
    if request.method == "POST":
        t = _scoped_transfer(request, pk)
        err = locks.check(request.user, t.date, [t.from_box, t.to_box])
        if not err and t.status == "confirmed" and S.cashbox_balance(t.to_box) - t.amount < 0 and S.overdraft_blocks():
            err = _("The receiving cashbox %(b)s has already spent this money.") % {"b": t.to_box}
        if err:
            messages.error(request, err)
        else:
            t.delete(); messages.success(request, _("Deleted."))
    return redirect("transfer_list")


@login_required
def transfer_decide(request, pk, decision):
    t = get_object_or_404(CashboxTransfer.objects.select_related("from_box", "to_box"), pk=pk, status=CashboxTransfer.Status.PENDING)
    if decision not in ("confirm", "reject") or not _can_decide(request.user, t):
        raise PermissionDenied
    if request.method == "POST":
        if decision == "confirm":
            err = locks.check(request.user, t.date, [t.from_box, t.to_box])
            ok, avail = S.check_outflow(t.from_box, t.amount)
            if not err and not ok and S.overdraft_blocks():
                err = _("Insufficient balance. Available: %(a)s") % {"a": _ap.money(avail)}
            if err:
                messages.error(request, err)
                return redirect("transfer_list")
        t.status = CashboxTransfer.Status.CONFIRMED if decision == "confirm" else CashboxTransfer.Status.REJECTED
        t.decided_by, t.decided_at = request.user, timezone.now()
        t.decision_note = request.POST.get("note", "")[:255]
        t.save()
        messages.success(request, _("Transfer %(n)s confirmed.") % {"n": t.number} if decision == "confirm"
                         else _("Transfer %(n)s rejected.") % {"n": t.number})
    return redirect("transfer_list")


@login_required
def legacy_transfer_redirect(request, pk):
    """Old /finance/transfers/<id>/edit/ links pointed at cashier transfers; they now live in the cashbox register."""
    t = CashboxTransfer.objects.filter(legacy_id=pk).first()
    return redirect("transfer_edit", pk=t.pk) if t else redirect("transfer_list")


# ---- Advances (عهدة) ----------------------------------------------------------
@login_required
@permission_required("finance.view_advance", raise_exception=True)
def advance_list(request):
    visible = scope.cashboxes_for(request.user)
    advances = list(Advance.objects.filter(Q(cashbox__in=visible) | Q(custodian=request.user)).distinct()
                    .select_related("cashbox", "custodian").prefetch_related("settlements"))
    open_total = sum((a.outstanding for a in advances if not a.is_closed), Decimal("0"))
    return render(request, "finance/advances.html", {
        "advances": advances, "open_total": open_total, "open_count": sum(1 for a in advances if not a.is_closed)})


def _scoped_advance(request, pk):
    visible = scope.cashboxes_for(request.user)
    return get_object_or_404(Advance.objects.filter(Q(cashbox__in=visible) | Q(custodian=request.user)).distinct(), pk=pk)


@login_required
def advance_form(request, pk=None):
    if not request.user.has_perm("finance.change_advance" if pk else "finance.add_advance"):
        raise PermissionDenied
    inst = _scoped_advance(request, pk) if pk else None
    if inst and inst.settlements.exists():
        messages.error(request, _("This advance already has settlements and cannot be edited."))
        return redirect("advance_list")
    form = AdvanceForm(request.POST or None, instance=inst, user=request.user)
    if request.method == "POST" and form.is_valid():
        a = form.save(commit=False)
        err = locks.check(request.user, a.date, [a.cashbox]) or (locks.check(request.user, inst.date, [inst.cashbox]) if inst else None)
        if err:
            form.add_error(None, err)
        else:
            if not inst:
                a.created_by = request.user
            a.cashier = a.cashbox.cashier if a.cashbox and a.cashbox.cashier_id else None
            a.save()
            if form.warning:
                messages.warning(request, form.warning)
            messages.success(request, _("Advance saved.") if not inst else _("Saved."))
            return redirect("advance_list")
    return render(request, "finance/advance_form.html", {"form": form, "editing": bool(inst)})


@login_required
@permission_required("finance.delete_advance", raise_exception=True)
def advance_delete(request, pk):
    a = _scoped_advance(request, pk)
    if request.method == "POST":
        err = locks.check(request.user, a.date, [a.cashbox])
        if a.settlements.exists():
            messages.error(request, _("Delete its settlements first."))
        elif err:
            messages.error(request, err)
        else:
            a.delete(); messages.success(request, _("Deleted."))
    return redirect("advance_list")


@login_required
def advance_settle(request, pk, sid=None):
    """Settle (تصفية) an advance: record what was spent (as expenses) and the cash handed back."""
    if not request.user.has_perm("finance.change_advancesettlement" if sid else "finance.add_advancesettlement"):
        raise PermissionDenied
    adv = _scoped_advance(request, pk)
    st = get_object_or_404(AdvanceSettlement, pk=sid, advance=adv) if sid else None
    own_spent = st.spent if st else Decimal("0")
    own_ret = st.returned_amount if st else Decimal("0")
    available = adv.outstanding + own_spent + own_ret          # what this settlement may use
    errors, lines = [], []
    posted = {"date": request.POST.get("date", ""), "returned": request.POST.get("returned_amount", ""), "note": request.POST.get("note", "")}
    if request.method == "POST":
        cats = request.POST.getlist("cat"); itms = request.POST.getlist("item")
        amts = request.POST.getlist("amt"); descs = request.POST.getlist("desc")
        for cid, iid, am, ds in zip(cats, itms, amts, descs):
            if not (cid or iid or am.strip()):
                continue
            try:
                amt = parse_decimal(am, Decimal("0"))
                cat = FeeCategory.objects.get(pk=cid, kind="expense")
                it = ExpenseItem.objects.get(pk=iid, category=cat)
                if amt <= 0:
                    raise ValueError
                lines.append((cat, it, amt, ds.strip()))
            except Exception:
                errors.append(_("Each line needs a category, an item of that category and an amount above zero."))
                break
        try:
            d = _date.fromisoformat(posted["date"])
        except ValueError:
            d = None; errors.append(_("Choose a valid date."))
        try:
            ret = parse_decimal(posted["returned"], Decimal("0"))
            if ret < 0: raise ValueError
        except Exception:
            ret = None; errors.append(_("Invalid returned amount."))
        if not errors:
            spent = sum((l[2] for l in lines), Decimal("0"))
            if spent + ret <= 0:
                errors.append(_("Enter the spent expenses and/or the returned cash."))
            elif spent + ret > available:
                errors.append(_("Spent + returned (%(t)s) is more than the outstanding advance (%(a)s).") % {"t": _ap.money(spent + ret), "a": _ap.money(available)})
            err = locks.check(request.user, d, [adv.cashbox]) or (locks.check(request.user, st.date, [adv.cashbox]) if st else None)
            if err:
                errors.append(err)
        if not errors:
            cash_m = PaymentMethod.objects.filter(is_cash=True).first()
            with transaction.atomic():
                if st:
                    st.expenses.all().delete()
                    st.date, st.returned_amount, st.note = d, ret, posted["note"]; st.save()
                else:
                    st = AdvanceSettlement.objects.create(advance=adv, date=d, returned_amount=ret, note=posted["note"], created_by=request.user)
                for c, i, a, ds in lines:   # one by one so every expense gets its EXP number
                    Expense.objects.create(date=d, category=c, item=i, amount=a, method=cash_m, description=ds or adv.reference,
                                           advance=adv, settlement=st, created_by=request.user, revenue_item=i.default_revenue_item())
            messages.success(request, _("Settlement saved."))
            return redirect("advance_list")
    if request.method != "POST":
        posted = {"date": (st.date if st else _date.today()).isoformat(), "returned": (f"{st.returned_amount:.2f}" if st else ""), "note": st.note if st else ""}
        lines = [(e.category, e.item, e.amount, e.description) for e in st.expenses.select_related("category", "item")] if st else []
    cats = list(FeeCategory.objects.filter(kind="expense", is_active=True))
    items = [{"id": i.pk, "cat": i.category_id, "name": i.label} for i in ExpenseItem.objects.filter(is_active=True)]
    return render(request, "finance/advance_settle.html", {
        "adv": adv, "st": st, "available": available, "errors": errors, "posted": posted, "cats": cats, "items_json": items,
        "lines": [{"cat": c.pk, "item": i.pk, "amt": a, "desc": ds} for c, i, a, ds in lines]})


@login_required
@permission_required("finance.delete_advancesettlement", raise_exception=True)
def settlement_delete(request, pk):
    st = get_object_or_404(AdvanceSettlement, pk=pk, advance__in=Advance.objects.filter(cashbox__in=scope.cashboxes_for(request.user)))
    if request.method == "POST":
        err = locks.check(request.user, st.date, [st.advance.cashbox])
        if err:
            messages.error(request, err)
        else:
            st.delete(); messages.success(request, _("Deleted."))
    return redirect("advance_list")


# ---- Balances ------------------------------------------------------------------
@login_required
@permission_required("core.view_balances", raise_exception=True)
def balances(request):
    if not (request.user.has_perm("core.view_cashbox_balances")
            or request.user.has_perm("core.view_own_cashbox_balances")):
        raise PermissionDenied
    d1, d2 = _period(request)
    own_only = (request.user.has_perm("core.view_own_cashbox_balances")
                and not request.user.has_perm("core.view_cashbox_balances"))
    visible = list(scope.cashboxes_with_balance_access(request.user))
    boxes, btot = S.cashbox_report(visible, d1, d2)
    all_boxes = not own_only and scope.allowed_ids(request.user) is None
    cash, accounts, custody = S.balances_report(d1, d2, None if all_boxes else visible)
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        cashbox_rows = [[str(r["box"]), r["box"].get_kind_display(), r["opening"], r["move"]["receipts"],
                         r["move"]["other_revenues"], r["move"]["party_collections"], r["move"]["transfers_in"],
                         r["move"]["advances_back"], r["move"]["adjust_in"] - r["move"]["adjust_out"], r["move"]["expenses"],
                         r["move"]["transfers_out"], r["move"]["advances_out"], r["closing"]] for r in boxes]
        if not own_only:
            cashbox_rows.append([_("Total"), "", btot["opening"], btot["receipts"], btot["other_revenues"],
                                 btot["party_collections"], btot["transfers_in"], btot["advances_back"],
                                 btot["adjust_in"] - btot["adjust_out"], btot["expenses"], btot["transfers_out"],
                                 btot["advances_out"], btot["closing"]])
        sheets = [(_("Cashboxes"), [_("Cashbox"), _("Type"), _("Opening balance"), _("Student receipts"), _("Other revenues"),
                                     _("Party collections"), _("Transfers in"), _("Advances returned"), _("Count adjustments"),
                                     _("Expenses"), _("Transfers sent"), _("Advances issued"), _("Closing balance")], cashbox_rows)]
        if not own_only:
            sheets += [
            (_("Cashiers"), [_("Cashier"), _("User"), _("Opening balance"), _("Cash received"), _("Transfers in"), _("Transfers sent"), _("Spent on expenses"),
                             _("Advances issued"), _("Advances returned"), _("Closing balance")],
             [[r["cashier"].name, r["cashier"].user.username if r["cashier"].user else "", r["opening"], r["move"]["received"], r["move"]["transfers_in"],
               r["move"]["transfers_out"], r["move"]["spent"], r["move"]["advances_out"], r["move"]["advances_back"], r["closing"]] for r in cash]),
            (_("Bank & wallets"), [_("Payment method"), _("Opening balance"), _("Incoming"), _("Outgoing"), _("Closing balance")],
             [[str(a["method"]), a["opening"], a["incoming"], a["outgoing"], a["closing"]] for a in accounts]),
            (_("Advances held"), [_("User"), _("Opening balance"), _("Issued"), _("Spent"), _("Returned"), _("Closing balance")],
             [[c["user"].get_full_name() or c["user"].username, c["opening"], c["issued"], c["spent"], c["returned"], c["closing"]] for c in custody])]
        return tables_response(f"balances_{d1}_{d2}.xlsx", sheets)
    return render(request, "finance/balances.html", {"d1": d1, "d2": d2, "boxes": boxes, "btot": btot, "cash": cash,
                                                     "accounts": accounts, "custody": custody, "own_only": own_only})


LEDGER_LABELS = lambda: {"payment": _("Fee collection"), "expense": _("Expense"), "transfer_in": _("Transfer received"),
                         "transfer_out": _("Transfer sent"), "advance_out": _("Advance issued"), "advance_in": _("Advance received"),
                         "advance_back": _("Advance returned"), "count_adjust": _("Cash count adjustment")}


@login_required
def balance_details(request):
    """Movement ledger of one cashbox (also reachable as a cashier till or a bank/wallet method, like before)."""
    from django.contrib.auth.models import User
    from core.models import Cashier
    u = request.user
    if not (u.has_perm("core.view_balances") or u.has_perm("reports.view_report_cashboxes")):
        raise PermissionDenied
    if not (u.has_perm("core.view_cashbox_balances") or u.has_perm("core.view_own_cashbox_balances")):
        raise PermissionDenied
    d1, d2 = _period(request)
    boxes = scope.cashboxes_with_balance_access(u).order_by("sort_order", "kind", "name")
    all_scope = scope.allowed_ids(u) is None and u.has_perm("core.view_cashbox_balances")
    cashiers = Cashier.objects.select_related("user").filter(cashbox__in=boxes).order_by("name")
    methods = PaymentMethod.objects.filter(is_cash=False, cashbox__in=boxes)
    holders = User.objects.filter(advances__isnull=False).distinct() if all_scope else User.objects.none()
    choices = ([("cashbox:%d" % b.pk, str(b), _("Cashboxes")) for b in boxes] +
               [("cashier:%d" % c.pk, c.name, _("Cashiers")) for c in cashiers] +
               [("method:%d" % m.pk, str(m), _("Bank & wallets")) for m in methods] +
               [("custody:%d" % h.pk, h.get_full_name() or h.username, _("Advances held")) for h in holders])
    sel = request.GET.get("account") or (choices[0][0] if choices else "")
    ctx = {"d1": d1, "d2": d2, "choices": choices, "sel": sel}
    try:
        kind, pk = sel.split(":")
        obj = {"cashbox": boxes, "cashier": cashiers, "method": methods, "custody": holders}[kind].get(pk=int(pk))
    except (ValueError, KeyError, Cashbox.DoesNotExist, Cashier.DoesNotExist, PaymentMethod.DoesNotExist, User.DoesNotExist):
        if sel and choices:
            raise Http404
        return render(request, "finance/balance_details.html", ctx)
    opening, rows, closing, totals = S.ledger(kind, obj, d1, d2)
    ctx.update({"obj_name": next(c[1] for c in choices if c[0] == sel), "opening": opening, "rows": rows, "closing": closing, "totals": totals})
    TL = LEDGER_LABELS()
    for r in rows:
        r["label"] = TL[r["type"]]
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        return tables_response(f"balance_details_{d1}_{d2}.xlsx", [(_("Balance details"),
            [_("Date"), _("Type"), _("Reference"), _("Description"), _("Incoming"), _("Outgoing"), _("Balance")],
            [["", _("Opening balance"), "", "", "", "", opening]] +
            [[r["date"], r["label"], r["ref"], r["desc"], r["in"], r["out"], r["balance"]] for r in rows] +
            [["", _("Closing balance"), "", "", totals["in"], totals["out"], closing]])])
    return render(request, "finance/balance_details.html", ctx)
