"""Cash control screens: cashbox overview, daily cash count / closing (+ reopen), day sheet and the cashbox reports."""
from datetime import date as _date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _

from core import appearance as _ap, scope
from core.filters import Filters, ids as qids, strs
from core.models import AcademicTerm, Cashbox, GradeLevel, PaymentMethod
from .forms import CashCountForm
from .models import CashCount, CashboxTransfer, PaymentAllocation
from .views import _date_param, _period
from . import services as S


def _need_any(user, *perms):
    if not any(user.has_perm(p) for p in perms):
        raise PermissionDenied


def _box(request, pk):
    if not (request.user.has_perm("core.view_cashbox_balances")
            or request.user.has_perm("core.view_own_cashbox_balances")):
        raise PermissionDenied
    return get_object_or_404(scope.cashboxes_with_balance_access(request.user), pk=pk)


@login_required
def cashbox_list(request):
    """Every cashbox the user may see: balance now, pending transfers, today's closing state."""
    u = request.user
    _need_any(u, "core.view_cashbox", "core.view_balances", "finance.view_cashcount", "finance.add_cashcount")
    boxes = list(scope.cashboxes_for(u).prefetch_related("users"))
    can_balance = u.has_perm("core.view_cashbox_balances") or u.has_perm("core.view_own_cashbox_balances")
    visible_balances = scope.cashboxes_with_balance_access(u) if can_balance else Cashbox.objects.none()
    balance_ids = set(visible_balances.values_list("pk", flat=True))
    boxes = [b for b in boxes if can_balance is False or b.pk in balance_ids]
    today = _date.today()
    bal = {r["box"].pk: r["balance"] for r in S.cashbox_balances(boxes)} if can_balance else {}
    last = {}
    for c in CashCount.objects.filter(cashbox__in=boxes, status=CashCount.Status.CLOSED).order_by("cashbox_id", "-date"):
        last.setdefault(c.cashbox_id, c)
    rows = [{"box": b, "balance": bal.get(b.pk), "pending": S.pending_out(b) if can_balance else None,
             "last": last.get(b.pk) if can_balance else None,
             "closed_today": bool(last.get(b.pk) and last[b.pk].date >= today)} for b in boxes]
    total = sum((r["balance"] for r in rows if r["box"].is_active), S.ZERO) if u.has_perm("core.view_cashbox_balances") else None
    return render(request, "finance/cashboxes.html", {"rows": rows, "total": total, "today": today,
                                                       "show_balances": can_balance,
                                                       "show_total": u.has_perm("core.view_cashbox_balances"),
                                                       "own_only": can_balance and not u.has_perm("core.view_cashbox_balances")})


@login_required
def cash_count(request, pk):
    """Close a day: expected balance vs counted cash; the difference (with a reason) is posted to the cashbox."""
    u = request.user
    _need_any(u, "finance.add_cashcount")
    box = _box(request, pk)
    src = request.POST if request.method == "POST" else request.GET
    try:
        d = _date.fromisoformat(src.get("date", ""))
    except ValueError:
        d = _date.today()
    existing = CashCount.objects.filter(cashbox=box, date=d).first()
    expected = S.cashbox_balance(box, d)
    if existing and existing.status == CashCount.Status.CLOSED and existing.adjustment_posted:
        expected -= existing.difference          # show the book balance before that day's adjustment
    form = CashCountForm(request.POST or None, expected=expected, initial={"date": d})
    if request.method == "POST" and form.is_valid():
        c = form.cleaned_data
        if existing and existing.status == CashCount.Status.CLOSED:
            messages.error(request, _("This day is already closed for this cashbox."))
            return redirect("cashbox_list")
        diff = c["counted"] - expected
        with transaction.atomic():
            obj = existing or CashCount(cashbox=box, date=d)
            if existing:
                obj.history = list(existing.history) + [{"expected": str(existing.expected), "counted": str(existing.counted),
                                                         "difference": str(existing.difference), "reason": existing.reason,
                                                         "closed_by": existing.closed_by.username if existing.closed_by else "",
                                                         "reopened_by": existing.reopened_by.username if existing.reopened_by else "",
                                                         "reopen_reason": existing.reopen_reason}]
            obj.expected, obj.counted, obj.difference, obj.reason = expected, c["counted"], diff, c["reason"]
            obj.status, obj.closed_by = CashCount.Status.CLOSED, u
            obj.adjustment_posted = bool(diff) and _ap.get().get("post_count_differences", True)
            obj.denominations = {k[5:]: v for k, v in request.POST.items() if k.startswith("deno_") and v.strip().isdigit()}
            obj.reopened_by, obj.reopened_at, obj.reopen_reason = None, None, ""
            obj.save()
        msg = _("Day %(d)s closed for %(b)s.") % {"d": d, "b": box}
        if diff:
            msg += " " + (_("Shortage: %(a)s") if diff < 0 else _("Overage: %(a)s")) % {"a": _ap.money(abs(diff))}
        messages.success(request, msg)
        return redirect("cashbox_list")
    sheet = S.day_sheet(box, d)
    history = CashCount.objects.filter(cashbox=box).select_related("closed_by", "reopened_by")[:15]
    return render(request, "finance/cash_count.html", {"box": box, "form": form, "expected": expected, "d": d, "sheet": sheet,
                                                       "existing": existing, "history": history,
                                                       "denoms": [200, 100, 50, 20, 10, 5, 1]})


@login_required
def cash_reopen(request, pk):
    if not request.user.has_perm("finance.reopen_cashcount"):
        raise PermissionDenied
    c = get_object_or_404(CashCount.objects.filter(cashbox__in=scope.cashboxes_for(request.user)), pk=pk, status=CashCount.Status.CLOSED)
    if request.method == "POST":
        reason = request.POST.get("reason", "").strip()
        if not reason:
            messages.error(request, _("Enter the reason for reopening."))
        else:
            c.status, c.reopened_by, c.reopened_at, c.reopen_reason = CashCount.Status.REOPENED, request.user, timezone.now(), reason[:255]
            c.save()
            later = CashCount.objects.filter(cashbox=c.cashbox, status="closed", date__gt=c.date).order_by("date").first()
            messages.success(request, _("Day %(d)s reopened for %(b)s.") % {"d": c.date, "b": c.cashbox})
            if later:
                messages.warning(request, _("Note: %(d)s is still closed, so earlier days stay locked until it is reopened too.") % {"d": later.date})
    return redirect(request.POST.get("next") or "cashbox_list")


@login_required
def day_sheet(request, pk):
    _need_any(request.user, "reports.view_report_day_sheet", "finance.view_cashcount", "finance.add_cashcount")
    box = _box(request, pk)
    d = _date_param(request, "date", _date.today())
    sheet = S.day_sheet(box, d)
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        f = sheet["flows"]
        return tables_response(f"day_sheet_{box.pk}_{d}.xlsx", [
            (_("Day sheet"), [_("Item"), _("Amount")], [[_("Opening balance"), sheet["opening"]], [_("Receivables"), f["receipts"]],
             [_("Transfers in"), f["transfers_in"]], [_("Advances returned"), f["advances_back"]], [_("Count adjustments"), f["adjust_in"] - f["adjust_out"]],
             [_("Expenses"), f["expenses"]], [_("Transfers sent"), f["transfers_out"]], [_("Advances issued"), f["advances_out"]],
             [_("Closing balance"), sheet["closing"]]]),
            (_("Receivables"), [_("Receipt"), _("Student"), _("Payment method"), _("Amount")],
             [[f"{p.receipt_book.book_number}/{p.receipt_no}", p.student.full_name, str(p.method), p.t] for p in sheet["payments"]]),
            (_("Other receipts"), [_("Receipt"), _("Date"), _("Type"), _("Party / source"), _("Amount")],
             [[r.number, r.date, _("Other revenue"), str(r.source), r.amount] for r in sheet["other_revenues"]]
             + [[p.number, p.date, _("Creditor collection"), str(p.party), p.amount] for p in sheet["party_collections"]]),
            (_("Expenses"), [_("Number"), _("Expense category"), _("Description"), _("Amount")],
             [[e.number, str(e.category), e.description, e.amount] for e in sheet["expenses"]])])
    return render(request, "finance/day_sheet.html", {"s": sheet, "box": box, "d": d, "prev": d - timedelta(days=1), "next": d + timedelta(days=1),
                                                      "boxes": scope.cashboxes_for(request.user, active_only=True)})


# ---- reports --------------------------------------------------------------------------------------
@login_required
def cashbox_balances_report(request):
    """Balance of every cashbox at any date (totals reconcile with the dashboard's cashbox total)."""
    _need_any(request.user, "reports.view_report_cashboxes", "core.view_balances")
    if not (request.user.has_perm("core.view_cashbox_balances")
            or request.user.has_perm("core.view_own_cashbox_balances")):
        raise PermissionDenied
    at = _date_param(request, "date", _date.today())
    boxes = scope.cashboxes_with_balance_access(request.user)
    own_only = request.user.has_perm("core.view_own_cashbox_balances") and not request.user.has_perm("core.view_cashbox_balances")
    kinds = strs(request.GET, "kind", set(Cashbox.Kind.values))
    sel = qids(request.GET, "cashbox")
    if kinds:
        boxes = boxes.filter(kind__in=kinds)
    if sel:
        boxes = boxes.filter(pk__in=sel)
    if request.GET.get("inactive") != "1":
        boxes = boxes.filter(is_active=True)
    rows = S.cashbox_balances(list(boxes), at)
    by_kind = {}
    for r in rows:
        k = by_kind.setdefault(r["box"].kind, {"label": r["box"].get_kind_display(), "amount": S.ZERO, "count": 0})
        k["amount"] += r["balance"]; k["count"] += 1
    total = sum((r["balance"] for r in rows), S.ZERO) if not own_only else None
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        data = [[str(r["box"]), r["box"].get_kind_display(), r["opening"], r["balance"]] for r in rows]
        if not own_only:
            data.append([_("Total"), "", "", total])
        return tables_response(f"cashbox_balances_{at}.xlsx", [(_("Cashbox balances"), [_("Cashbox"), _("Type"), _("Opening balance"), _("Balance")], data)])
    return render(request, "finance/report_cashbox_balances.html", {
        "rows": rows, "total": total, "by_kind": list(by_kind.values()), "at": at, "kinds": kinds, "sel": sel,
        "kind_choices": Cashbox.Kind.choices, "boxes": boxes, "own_only": own_only})


@login_required
def count_report(request):
    """Cash count / closing history with shortages and overages."""
    _need_any(request.user, "reports.view_report_cashcounts", "finance.view_cashcount")
    if not (request.user.has_perm("core.view_cashbox_balances")
            or request.user.has_perm("core.view_own_cashbox_balances")):
        raise PermissionDenied
    d1, d2 = _period(request, _date.today().replace(day=1))
    boxes = scope.cashboxes_with_balance_access(request.user)
    qs = CashCount.objects.filter(cashbox__in=boxes, date__range=(d1, d2)).select_related("cashbox", "closed_by", "reopened_by")
    sel = qids(request.GET, "cashbox")
    if sel:
        qs = qs.filter(cashbox__in=sel)
    kinds = strs(request.GET, "kind", {"short", "over", "ok"})
    if kinds:
        cond = Q(pk__in=[])
        if "short" in kinds: cond |= Q(difference__lt=0)
        if "over" in kinds: cond |= Q(difference__gt=0)
        if "ok" in kinds: cond |= Q(difference=0)
        qs = qs.filter(cond)
    st = strs(request.GET, "status", set(CashCount.Status.values))
    if st:
        qs = qs.filter(status__in=st)
    rows = list(qs.order_by("-date", "cashbox__name"))
    tot = {"short": sum((r.difference for r in rows if r.difference < 0), S.ZERO), "over": sum((r.difference for r in rows if r.difference > 0), S.ZERO),
           "count": len(rows), "with_diff": sum(1 for r in rows if r.difference)}
    tot["net"] = tot["short"] + tot["over"]
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        return tables_response("cash_counts.xlsx", [(_("Cash count differences"),
            [_("Date"), _("Cashbox"), _("Expected balance"), _("Counted cash"), _("Difference"), _("Reason for the difference"), _("Status"), _("Closed by")],
            [[r.date, str(r.cashbox), r.expected, r.counted, r.difference, r.reason, r.get_status_display(), r.closed_by.username if r.closed_by else ""] for r in rows]
            + [["", _("Total"), "", "", tot["net"], "", "", ""]])])
    return render(request, "finance/report_counts.html", {"rows": rows, "tot": tot, "d1": d1, "d2": d2, "sel": sel, "kinds": kinds, "st": st,
                                                          "boxes": boxes, "statuses": CashCount.Status.choices,
                                                          "kind_choices": [("short", _("Shortage")), ("over", _("Overage")), ("ok", _("No difference"))]})


@login_required
def cashier_performance(request):
    _need_any(request.user, "reports.view_report_cashier_perf")
    if not request.user.has_perm("core.view_financial_results"):
        raise PermissionDenied
    from django.contrib.auth.models import User
    F = Filters(request)
    d1, d2 = _period(request, _date.today().replace(day=1))
    allocs = F.apply_students(PaymentAllocation.objects.valid(), "payment__student__", terms=False, year=False)
    if F.terms:
        allocs = allocs.filter(payment__term__in=F.terms)
    methods = qids(F.params, "method")
    if methods:
        allocs = allocs.filter(payment__method__in=methods)
    users = qids(F.params, "user")
    data = S.cashier_performance(allocs, d1, d2)
    if users:
        keep = [i for i, u in enumerate(data["users"]) if u["user_id"] in users]
        data["users"] = [data["users"][i] for i in keep]
        for g in data["grid"]:
            g["cells"] = [g["cells"][i] for i in keep]
            g["count"] = sum(c["count"] for c in g["cells"]); g["amount"] = sum((c["amount"] for c in g["cells"]), S.ZERO)
        data["grid"] = [g for g in data["grid"] if g["count"]]
        data["total"] = {"count": sum(u["count"] for u in data["users"]), "amount": sum((u["amount"] for u in data["users"]), S.ZERO)}
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        return tables_response("cashier_performance.xlsx", [
            (_("By cashier"), [_("Cashier"), _("Receipts"), _("Amount"), _("Active days"), _("Average receipt")],
             [[u["user"], u["count"], u["amount"], u["days"], u["avg"]] for u in data["users"]] + [[_("Total"), data["total"]["count"], data["total"]["amount"], "", ""]]),
            (_("By day"), [_("Date")] + [u["user"] for u in data["users"]] + [_("Total")],
             [[g["date"]] + [c["amount"] for c in g["cells"]] + [g["amount"]] for g in data["grid"]])])
    collectors = User.objects.filter(Q(receiptbook__isnull=False) | Q(payment__isnull=False)).distinct().order_by("username")
    return render(request, "finance/report_cashier_perf.html", {
        "data": data, "d1": d1, "d2": d2, "F": F, "grades": GradeLevel.objects.all(), "terms": AcademicTerm.objects.select_related("year"),
        "sections": scope.sections_for(request.user), "methods": PaymentMethod.objects.all(), "sel_methods": methods,
        "collectors": [(u.pk, u.get_full_name() or u.username) for u in collectors], "sel_users": users})
