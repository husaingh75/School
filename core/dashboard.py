"""Interactive dashboard: one permission-checked, section-scoped, cached JSON endpoint per widget.

Every widget has its own permission (core.dash_*), so the server never computes or returns a widget the user may not see.
Two kinds of numbers:
* balances (KPIs, collection rates, ageing, debtors, bus) are cumulative for the students in the filter
  (section / grade / year / term) and do not depend on the date range;
* flows (today, month-to-date, trend, revenue / expenses by category, latest lists) use the date range
  (period buttons today / week / month / year, or From-To).
All amounts come from finance.services, so they reconcile with the lists and reports.
"""
import hashlib
from datetime import date, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.urls import reverse
from django.utils.translation import gettext as _

from finance import services as S
from . import appearance, scope
from .filters import Filters

ZERO = Decimal("0")
CACHE_SECONDS = 60

# key, permission, title, css size (columns on xl), group
WIDGETS = [
    ("kpis", "dash_kpis", "Financial summary", "col-12", "kpi"),
    ("today", "dash_today", "Today", "col-md-6 col-xl-4", "kpi"),
    ("mtd", "dash_mtd", "Month to date vs previous month", "col-md-6 col-xl-4", "kpi"),
    ("cashboxes", "dash_cashboxes", "Cashbox balances", "col-md-12 col-xl-4", "list"),
    ("trend", "dash_trend", "Collections vs expenses", "col-xl-8", "chart"),
    ("ageing", "dash_ageing", "Arrears ageing", "col-md-6 col-xl-4", "list"),
    ("revenue_cat", "dash_revenue_cat", "Revenue by fee category", "col-md-6", "list"),
    ("expense_cat", "dash_expense_cat", "Expenses by category", "col-md-6", "list"),
    ("rate_grade", "dash_rate_grade", "Collection rate per grade", "col-md-6", "list"),
    ("rate_section", "dash_rate_section", "Collection rate per section", "col-md-6", "list"),
    ("bus_summary", "dash_bus_summary", "Bus summary", "col-md-6 col-xl-4", "kpi"),
    ("debtors", "dash_debtors", "Top students with the highest balances", "col-xl-8", "table"),
    ("latest_payments", "dash_payments", "Latest receivables", "col-xl-6", "table"),
    ("latest_expenses", "dash_expenses", "Latest expenses", "col-xl-6", "table"),
]
WIDGET_KEYS = {w[0]: w for w in WIDGETS}
PERIODS = ("today", "week", "month", "year")


def allowed(user):
    sensitive = {"kpis", "today", "mtd", "cashboxes", "trend", "ageing", "revenue_cat", "bus_summary",
                 "expense_cat", "rate_grade", "rate_section", "debtors", "latest_payments", "latest_expenses"}
    out = []
    for w in WIDGETS:
        if not user.has_perm(f"core.{w[1]}"):
            continue
        if w[0] == "cashboxes":
            if not (user.has_perm("core.view_cashbox_balances") or user.has_perm("core.view_own_cashbox_balances")):
                continue
        elif w[0] in sensitive and not user.has_perm("core.view_financial_results"):
            continue
        out.append(w)
    return out


# ---- filters ------------------------------------------------------------------------------------
class DashFilters(Filters):
    def __init__(self, request):
        super().__init__(request)
        from .models import AcademicYear
        p, today = self.params, date.today()
        self.period = p.get("period") if p.get("period") in PERIODS else "year"
        self.year_obj = AcademicYear.objects.filter(pk=self.year or 0).first() or AcademicYear.current()
        d1 = d2 = None
        try:
            d1 = date.fromisoformat(p.get("from", ""))
            d2 = date.fromisoformat(p.get("to", ""))
        except ValueError:
            d1 = d2 = None
        if d1 and d2 and d1 <= d2:
            self.period = "custom"
        elif self.period == "today":
            d1 = d2 = today
        elif self.period == "week":
            d1, d2 = today - timedelta(days=6), today
        elif self.period == "month":
            d1, d2 = today.replace(day=1), today
        else:
            if self.year_obj:
                d1, d2 = self.year_obj.start_date, self.year_obj.end_date
            else:
                d1, d2 = date(today.year, 1, 1), date(today.year, 12, 31)
        self.d1, self.d2 = d1, d2

    def students(self, active=True):
        from students.models import Student
        qs = self.apply_students(Student.objects.all(), year=False)
        if self.year_obj:
            from students.models import in_year_q
            qs = qs.filter(in_year_q(self.year_obj.pk))
        return qs.filter(status=Student.Status.ACTIVE) if active else qs

    def allocations(self, d1=None, d2=None):
        qs = self.apply_students(S.allocations(), "payment__student__", terms=False, year=False)
        if self.terms:
            qs = qs.filter(payment__term__in=self.terms)
        return qs.filter(payment__date__range=(d1 or self.d1, d2 or self.d2))

    def expenses(self, d1=None, d2=None):
        from finance.models import Expense
        qs = Expense.objects.for_user(self.user)
        if self.sections:
            qs = qs.filter(section__in=self.sections)
        return qs.filter(date__range=(d1 or self.d1, d2 or self.d2))

    def other_revenues(self, d1=None, d2=None):
        from finance.models import RevenueEntry
        qs = RevenueEntry.objects.filter(cashbox__in=scope.cashboxes_for(self.user))
        return qs.filter(date__range=(d1 or self.d1, d2 or self.d2))

    def link_qs(self, dates=True, **extra):
        """Query string for drill-down links (same filters)."""
        from django.http import QueryDict
        q = QueryDict(mutable=True)
        for k, v in (("section", self.sections), ("grade", self.grades), ("term", self.terms)):
            if v:
                q.setlist(k, [str(x) for x in v])
        if self.year:
            q["year"] = str(self.year)
        if dates:
            q["from"], q["to"] = self.d1.isoformat(), self.d2.isoformat()
        for k, v in extra.items():
            q[k] = str(v)
        return q.urlencode()


def _m(v):
    return appearance.money(v)


def _pct(part, whole):
    return float(part / whole * 100) if whole else 0.0


def _url(name, user, perm, qs="", *args):
    if perm and not user.has_perm(perm):
        return ""
    return reverse(name, args=args) + (f"?{qs}" if qs else "")


def _bars(items, user=None):
    top = float(max([abs(i["v"]) for i in items] + [1]))
    for i in items:
        i["pct"] = round(float(abs(i["v"])) / top * 100, 1)
        i["d"] = i.get("d") or _m(i["v"])
        i["v"] = float(i["v"])
    return items


# ---- widgets ------------------------------------------------------------------------------------
def w_kpis(F):
    u = F.user
    k = S.kpis(F.students(), F.expenses())
    from reports.services import financial
    period_results = financial(
        F.d1, F.d2, "day" if (F.d2 - F.d1).days <= 62 else "month",
        allocs=F.allocations(), exps=F.expenses(), other_revenues=F.other_revenues())
    cards = []
    if u.has_perm("core.dash_students"):
        cards.append({"label": _("Total students"), "d": str(k["students"]), "icon": "people", "c": "#1f4e79",
                      "link": _url("student_list", u, "students.view_student", F.link_qs(dates=False))})
    if u.has_perm("core.dash_bus"):
        cards.append({"label": _("Bus subscribers"), "d": str(k["bus_students"]), "icon": "bus-front", "c": "#0ba5ec",
                      "link": _url("bus_review", u, "students.view_student", F.link_qs(dates=False))})
    cards += [
        {"label": _("Total expected fees"), "d": _m(k["expected"]), "icon": "receipt", "c": "#6941c6"},
        {"label": _("Total collected"), "d": _m(k["collected"]), "icon": "cash-stack", "c": "#12b76a",
         "sub": f'{k["collection_rate"]:.1f}% ' + _("collection rate"), "rate": float(k["collection_rate"])},
        {"label": _("Total remaining balances"), "d": _m(k["remaining"]), "icon": "hourglass-split", "c": "#f04438",
         "sub": f'{k["debtors_count"]} ' + _("students with balances"),
         "link": _url("arrears_report", u, "reports.view_report_arrears", F.link_qs(dates=False))},
        {"label": _("Total discounts applied"), "d": _m(k["discounts"]), "icon": "percent", "c": "#f79009"},
        {"label": _("Remaining tuition balance"), "d": _m(k["remaining_tuition"]), "icon": "mortarboard", "c": "#1f4e79"},
        {"label": _("Remaining bus balance"), "d": _m(k["remaining_bus"]), "icon": "bus-front", "c": "#0ba5ec"},
        {"label": _("Remaining other fees balance"), "d": _m(k["remaining_other"]), "icon": "collection", "c": "#7a5af8"},
    ]
    cards.append({"label": _("Total revenues") + " (" + _("period") + ")", "d": _m(period_results["income"]), "icon": "cash-stack", "c": "#12b76a",
                  "link": _url("financial_report", u, "reports.view_report_financial", F.link_qs(), "monthly")})
    cards.append({"label": _("Total expenses") + " (" + _("period") + ")", "d": _m(period_results["expenses"]), "icon": "wallet2", "c": "#f04438",
                  "link": _url("expense_page", u, "finance.view_expense", F.link_qs())})
    cards.append({"label": _("Net result") + " (" + _("period") + ")", "d": _m(period_results["net"]), "icon": "plus-slash-minus", "c": "#1f4e79",
                  "link": _url("financial_report", u, "reports.view_report_financial", F.link_qs(), "monthly")})
    return {"type": "cards", "cards": cards, "empty": not k["students"] and not period_results["expenses"] and not period_results["income"]}


def w_today(F):
    t = date.today()
    inc = S._sum(F.allocations(t, t)) + S._sum(F.other_revenues(t, t))
    exp = S._sum(F.expenses(t, t))
    n = F.allocations(t, t).values("payment_id").distinct().count()
    u, qs = F.user, F.link_qs(dates=False, **{"from": t.isoformat(), "to": t.isoformat()})
    return {"type": "cards", "cards": [
        {"label": _("Today's receipts"), "d": _m(inc), "sub": f"{n} " + _("Receipts"), "icon": "cash-coin", "c": "#12b76a",
         "link": _url("payment_list", u, "finance.view_payment", qs)},
        {"label": _("Today's expenses"), "d": _m(exp), "icon": "wallet2", "c": "#f04438", "link": _url("expense_page", u, "finance.view_expense", qs)},
        {"label": _("Net"), "d": _m(inc - exp), "icon": "plus-slash-minus", "c": "#1f4e79"}]}


def w_mtd(F):
    t = date.today()
    m1 = t.replace(day=1)
    p_end = m1 - timedelta(days=1)
    p1 = p_end.replace(day=1)
    p2 = p1.replace(day=min(t.day, p_end.day))
    cur_i = S._sum(F.allocations(m1, t)) + S._sum(F.other_revenues(m1, t))
    cur_e = S._sum(F.expenses(m1, t))
    prv_i = S._sum(F.allocations(p1, p2)) + S._sum(F.other_revenues(p1, p2))
    prv_e = S._sum(F.expenses(p1, p2))

    def ch(a, b):
        return None if not b else round(float((a - b) / b * 100), 1)
    return {"type": "compare", "rows": [
        {"label": _("Collections"), "cur": _m(cur_i), "prev": _m(prv_i), "change": ch(cur_i, prv_i), "good_up": True},
        {"label": _("Expenses"), "cur": _m(cur_e), "prev": _m(prv_e), "change": ch(cur_e, prv_e), "good_up": False},
        {"label": _("Net"), "cur": _m(cur_i - cur_e), "prev": _m(prv_i - prv_e), "change": ch(cur_i - cur_e, prv_i - prv_e), "good_up": True}],
        "cur_label": f"{m1:%Y-%m-%d} → {t:%Y-%m-%d}", "prev_label": f"{p1:%Y-%m-%d} → {p2:%Y-%m-%d}"}


def w_cashboxes(F):
    u = F.user
    boxes = [b for b in scope.cashboxes_with_balance_access(u).order_by("sort_order", "name") if b.is_active]
    rows = S.cashbox_balances(boxes)
    items = [{"label": str(r["box"]), "v": r["balance"], "sub": r["box"].get_kind_display(),
              "link": _url("balance_details", u, None, f"account=cashbox:{r['box'].pk}") if (u.has_perm("core.view_balances") or u.has_perm("reports.view_report_cashboxes")) else ""}
             for r in rows]
    show_total = u.has_perm("core.view_cashbox_balances")
    total = sum((r["balance"] for r in rows), ZERO) if show_total else None
    return {"type": "bars", "items": _bars(items), "total": _m(total) if total is not None else "",
            "total_label": _("Total") if show_total else "", "empty": not items}


def w_trend(F):
    allocs, exps, other = F.allocations(), F.expenses(), F.other_revenues()
    days = (F.d2 - F.d1).days
    if days <= 62:
        keys = [F.d1 + timedelta(days=i) for i in range(days + 1)]
        inc = {r["payment__date"]: r["t"] for r in allocs.values("payment__date").annotate(t=Sum("amount"))}
        for r in other.values("date").annotate(t=Sum("amount")):
            inc[r["date"]] = inc.get(r["date"], ZERO) + r["t"]
        exp = {r["date"]: r["t"] for r in exps.values("date").annotate(t=Sum("amount"))}
        labels = [k.strftime("%m-%d") for k in keys]
    else:
        keys, y, m = [], F.d1.year, F.d1.month
        while (y, m) <= (F.d2.year, F.d2.month):
            keys.append(date(y, m, 1))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        norm = lambda d: {(k.date() if hasattr(k, "date") else k): v for k, v in d.items()}
        inc = norm({r["m"]: r["t"] for r in allocs.annotate(m=TruncMonth("payment__date")).values("m").annotate(t=Sum("amount"))})
        other_inc = norm({r["m"]: r["t"] for r in other.annotate(m=TruncMonth("date")).values("m").annotate(t=Sum("amount"))})
        for k, value in other_inc.items():
            inc[k] = inc.get(k, ZERO) + value
        exp = norm({r["m"]: r["t"] for r in exps.annotate(m=TruncMonth("date")).values("m").annotate(t=Sum("amount"))})
        labels = [k.strftime("%Y-%m") for k in keys]
    a = [float(inc.get(k, ZERO)) for k in keys]
    b = [float(exp.get(k, ZERO)) for k in keys]
    ti, te = sum(inc.values(), ZERO), sum(exp.values(), ZERO)
    return {"type": "trend", "labels": labels, "series": [
        {"name": _("Collections"), "color": "#12b76a", "data": a, "total": _m(ti)},
        {"name": _("Expenses"), "color": "#f04438", "data": b, "total": _m(te)}],
        "fmt": [[_m(x) for x in a], [_m(x) for x in b]], "empty": not (ti or te),
        "link": _url("financial_report", F.user, "reports.view_report_financial", F.link_qs(dates=False), "yearly")}


def w_revenue_cat(F):
    from .models import FeeCategory
    from finance.models import RevenueSource
    cats = {c.pk: c for c in FeeCategory.objects.all()}
    rows = F.allocations().values("category_id").annotate(t=Sum("amount")).order_by("-t")
    items = [{"label": str(cats[r["category_id"]]), "v": r["t"],
              "link": _url("payment_list", F.user, "finance.view_payment", F.link_qs(category=r["category_id"]))} for r in rows]
    others = F.other_revenues().values("source_id").annotate(t=Sum("amount")).order_by("-t")
    sources = {s.pk: s for s in RevenueSource.objects.filter(pk__in=[r["source_id"] for r in others])}
    items.extend({"label": str(sources[r["source_id"]]), "v": r["t"],
                  "link": _url("revenue_source_report", F.user, "reports.view_report_revenue_sources", F.link_qs())}
                 for r in others if r["source_id"] in sources)
    items.sort(key=lambda x: -x["v"])
    return {"type": "bars", "items": _bars(items), "color": "#12b76a", "empty": not items}


def w_expense_cat(F):
    from .models import FeeCategory
    cats = {c.pk: c for c in FeeCategory.objects.all()}
    rows = F.expenses().values("category_id").annotate(t=Sum("amount")).order_by("-t")
    items = [{"label": str(cats[r["category_id"]]), "v": r["t"],
              "link": _url("expense_page", F.user, "finance.view_expense", F.link_qs(category=r["category_id"]))} for r in rows]
    return {"type": "bars", "items": _bars(items), "color": "#f79009", "empty": not items}


def _rates(F, key):
    rows = S.student_balances(F.students().select_related("grade", "section"))
    agg = {}
    for r in rows:
        obj = getattr(r["student"], key)
        a = agg.setdefault(obj.pk, {"obj": obj, "exp": ZERO, "paid": ZERO, "n": 0})
        a["exp"] += r["expected"]; a["paid"] += r["paid"]; a["n"] += 1
    items = []
    for a in sorted(agg.values(), key=lambda a: getattr(a["obj"], "sort_order", 0) if key == "section" else a["obj"].pk):
        rate = _pct(a["paid"], a["exp"])
        items.append({"label": str(a["obj"]), "v": rate, "d": f"{rate:.1f}%", "sub": "\u2066" + f"{_m(a['paid'])} / {_m(a['exp'])}" + "\u2069",
                      "link": _url("grade_summary", F.user, "reports.view_report_grades", F.link_qs(dates=False, **({"by": "section"} if key == "section" else {})))})
    for i in items:
        i["pct"] = round(min(i["v"], 100), 1)
    return {"type": "bars", "items": items, "color": "#2e90fa", "fixed": True, "empty": not items}


def w_rate_grade(F):
    return _rates(F, "grade")


def w_rate_section(F):
    return _rates(F, "section")


def w_bus_summary(F):
    rows = S.bus_rows(F.students())
    fee = sum((r["fee"] for r in rows), ZERO)
    paid = sum((r["paid"] for r in rows), ZERO)
    rem = sum((r["remaining"] for r in rows), ZERO)
    late = sum(1 for r in rows if r["remaining"] > 0)
    buses = len({r["number"] for r in rows if r["number"]})
    return {"type": "cards", "cards": [
        {"label": _("Bus subscribers"), "d": str(len(rows)), "sub": f"{buses} " + _("buses"), "icon": "bus-front", "c": "#0ba5ec",
         "link": _url("bus_review", F.user, "students.view_student", F.link_qs(dates=False))},
        {"label": _("Bus fees due"), "d": _m(fee), "icon": "receipt", "c": "#6941c6"},
        {"label": _("Bus fees collected"), "d": _m(paid), "sub": f"{_pct(paid, fee):.1f}%", "icon": "cash-stack", "c": "#12b76a"},
        {"label": _("Remaining bus balance"), "d": _m(rem), "sub": f"{late} " + _("students with balances"), "icon": "hourglass-split", "c": "#f04438"}],
        "empty": not rows}


def w_ageing(F):
    rows = S.student_balances(F.students().select_related("grade"))
    buckets = S.ageing(rows)
    items = [{"label": f'{b["label"]} ' + _("days"), "v": b["amount"], "sub": f'{b["count"]} ' + _("students"),
              "link": _url("arrears_report", F.user, "reports.view_report_arrears", F.link_qs(dates=False, age=b["label"]))} for b in buckets]
    return {"type": "bars", "items": _bars(items), "color": "#f04438", "empty": not any(b["count"] for b in buckets)}


def w_debtors(F):
    k = S.kpis(F.students(), F.expenses())
    u = F.user
    show_sec = not F.access["hide_section"]
    cols = [_("Student"), _("Grade level")] + ([_("Section")] if show_sec else []) + [_("Expected"), _("Paid"), _("Remaining")]
    rows = [{"cells": [r["student"].full_name, str(r["student"].grade)] + ([str(r["student"].section)] if show_sec else [])
             + [_m(r["expected"]), _m(r["paid"]), _m(r["balance"])],
             "link": _url("student_statement", u, "students.view_student", "", r["student"].pk)} for r in k["top_debtors"]]
    return {"type": "table", "cols": cols, "num_from": len(cols) - 3, "rows": rows, "empty": not rows,
            "link": _url("arrears_report", u, "reports.view_report_arrears", F.link_qs(dates=False))}


def w_latest_payments(F):
    from finance.models import Payment
    u = F.user
    qs = F.apply_students(Payment.objects.valid(), "student__", terms=False, year=False)
    if F.terms:
        qs = qs.filter(term__in=F.terms)
    qs = qs.filter(date__range=(F.d1, F.d2)).select_related("student", "method", "receipt_book").annotate(t=Sum("allocations__amount")).order_by("-date", "-id")[:8]
    rows = [{"cells": [p.date.isoformat(), f"{p.receipt_book.book_number}/{p.receipt_no}", p.student.full_name, str(p.method), _m(p.t or 0)],
             "link": _url("payment_detail", u, "finance.view_payment", "", p.pk)} for p in qs]
    return {"type": "table", "cols": [_("Date"), _("Receipt"), _("Student"), _("Payment method"), _("Amount")], "num_from": 4, "rows": rows,
            "empty": not rows, "link": _url("payment_list", u, "finance.view_payment", F.link_qs())}


def w_latest_expenses(F):
    u = F.user
    qs = F.expenses().select_related("category", "item", "cashbox").order_by("-date", "-id")[:8]
    rows = [{"cells": [x.date.isoformat(), str(x.category) + (f" › {x.item.label}" if x.item else ""), str(x.cashbox or ""), _m(x.amount)],
             "link": _url("expense_edit", u, "finance.change_expense", "", x.pk) if not x.settlement_id else ""} for x in qs]
    return {"type": "table", "cols": [_("Date"), _("Expense category"), _("Cashbox"), _("Amount")], "num_from": 3, "rows": rows,
            "empty": not rows, "link": _url("expense_page", u, "finance.view_expense", F.link_qs())}


def compute(request, key, use_cache=True):
    """-> dict for one widget, or None when the user may not see it."""
    w = WIDGET_KEYS.get(key)
    if not w or w not in allowed(request.user):
        return None
    F = DashFilters(request)
    raw = "|".join([str(request.user.pk), key, request.get_full_path(), str(date.today()), request.LANGUAGE_CODE if hasattr(request, "LANGUAGE_CODE") else ""])
    ck = "dash:" + hashlib.sha1(raw.encode()).hexdigest()
    if use_cache:
        hit = cache.get(ck)
        if hit is not None:
            return hit
    data = globals()[f"w_{key}"](F)
    data["range"] = f"{F.d1:%Y-%m-%d} → {F.d2:%Y-%m-%d}"
    cache.set(ck, data, CACHE_SECONDS)
    return data
