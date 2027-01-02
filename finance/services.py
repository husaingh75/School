"""Financial calculations in one place (dashboard, reports, statements and exports reuse them).
Small school => computing in Python from a few aggregate queries is simple and fast.

Single sources of truth
* student balance  = (base tuition - tuition discount) + (bus fee - bus discount, if on) + extra charges
                     - valid receivable allocations
* cashbox balance  = opening + receivables routed to it + confirmed transfers in + advance returns + posted count overages
                     - expenses paid from it - confirmed transfers out - advances issued - posted count shortages
Voided receivables are kept for the audit trail but never counted anywhere."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce

from core.models import Cashbox, FeeCategory
from students.models import Student
from .models import PaymentAllocation, StudentCharge

ZERO = Decimal("0")


def allocations():
    """Every allocation that counts (receivable not voided)."""
    return PaymentAllocation.objects.valid()


def _sum(qs, field="amount"):
    return qs.aggregate(t=Sum(field))["t"] or ZERO


def _rng(qs, field, d1=None, d2=None):
    if d1:
        qs = qs.filter(**{f"{field}__gte": d1})
    if d2:
        qs = qs.filter(**{f"{field}__lte": d2})
    return qs


def _cats():
    return FeeCategory.objects.filter(system_code="tuition").first(), FeeCategory.objects.filter(system_code="bus").first()


# ============================================================ students
def student_balances(students=None):
    """Return list of dicts: student, tuition, bus, extras, expected, discount, paid, balance."""
    students = students if students is not None else Student.objects.select_related("grade").all()
    students = list(students)
    ids = [s.pk for s in students]
    extras = defaultdict(lambda: ZERO)
    for r in StudentCharge.objects.filter(student_id__in=ids).values("student_id").annotate(t=Sum("amount")):
        extras[r["student_id"]] = r["t"]
    paid = defaultdict(lambda: ZERO)
    for r in allocations().filter(payment__student_id__in=ids).values("payment__student_id").annotate(t=Sum("amount")):
        paid[r["payment__student_id"]] = r["t"]
    rows = []
    for s in students:
        expected = s.net_tuition + s.bus_due + extras[s.pk]
        rows.append({
            "student": s, "tuition": s.net_tuition, "bus": s.bus_due, "extras": extras[s.pk],
            "expected": expected, "discount": Decimal(s.discount) + s.bus_discount_due, "paid": paid[s.pk],
            "tuition_discount": Decimal(s.discount), "bus_discount": s.bus_discount_due, "bus_fee": s.bus_gross,
            "balance": expected - paid[s.pk],
        })
    return rows


def totals(rows):
    """Sum a list of student_balances() rows (used by lists, reports and the dashboard so they always agree)."""
    t = {k: sum((r[k] for r in rows), ZERO) for k in ("tuition", "bus", "extras", "expected", "discount", "paid", "balance",
                                                       "tuition_discount", "bus_discount")}
    t["students"] = len({r["student"].code for r in rows})   # people: a student with two term ledgers counts once
    t["ledgers"] = len(rows)
    t["rate"] = (t["paid"] / t["expected"] * 100) if t["expected"] else ZERO
    return t


def kpis(students=None, expenses=None):
    """Dashboard financial cards. `students` defaults to every active student; `expenses` to every expense."""
    from .models import Expense
    qs = students if students is not None else Student.objects.filter(status=Student.Status.ACTIVE)
    rows = student_balances(qs.select_related("grade"))
    t = totals(rows)
    debtors = sorted((r for r in rows if r["balance"] > 0), key=lambda r: r["balance"], reverse=True)
    split = remaining_by_category([r["student"] for r in rows])
    return {
        "remaining_tuition": split["tuition"], "remaining_bus": split["bus"], "remaining_other": split["other"],
        "total_expenses": _sum(expenses if expenses is not None else Expense.objects.all()),
        "students": t["students"], "expected": t["expected"], "collected": t["paid"], "remaining": t["expected"] - t["paid"],
        "discounts": t["discount"], "collection_rate": t["rate"], "debtors_count": len(debtors), "top_debtors": debtors[:10],
        "bus_students": sum(1 for r in rows if r["bus"] > 0),
    }


def category_dues(students):
    """{student_id: {category_id: remaining}} - drives the 'amount due' hints on the receivable form."""
    students = list(students)
    ids = [s.pk for s in students]
    tuition, bus = _cats()
    charged = defaultdict(lambda: defaultdict(lambda: ZERO))
    for s in students:
        if tuition:
            charged[s.pk][tuition.pk] += s.net_tuition
        if bus:
            charged[s.pk][bus.pk] += s.bus_due
    for r in (StudentCharge.objects.filter(student_id__in=ids)
              .values("student_id", "category_id").annotate(t=Sum("amount"))):
        charged[r["student_id"]][r["category_id"]] += r["t"]
    paid = defaultdict(lambda: defaultdict(lambda: ZERO))
    for r in (allocations().filter(payment__student_id__in=ids)
              .values("payment__student_id", "category_id").annotate(t=Sum("amount"))):
        paid[r["payment__student_id"]][r["category_id"]] += r["t"]
    out = {}
    for s in students:
        cats = set(charged[s.pk]) | set(paid[s.pk])
        out[s.pk] = {str(c): str(charged[s.pk][c] - paid[s.pk][c]) for c in cats}
    return out


def statement(student):
    """Ledger lines + totals. balance = charges - discounts - receivables (same maths as student_balances)."""
    lines = []   # (date, order, description, charge, discount, payment, ref)
    d = student.fees_date
    tuition, bus = _cats()
    if student.base_tuition:
        lines.append((d, 0, tuition or "Tuition", Decimal(student.base_tuition), ZERO, ZERO, ""))
    if student.discount:
        lines.append((d, 1, tuition or "Tuition", ZERO, Decimal(student.discount), ZERO, ""))
    if student.bus_gross:
        lines.append((student.bus_start_date or d, 0, bus or "Bus", student.bus_gross, ZERO, ZERO, ""))
    if student.bus_discount_due:
        lines.append((student.bus_start_date or d, 1, bus or "Bus", ZERO, student.bus_discount_due, ZERO, ""))
    for c in student.charges.select_related("category"):
        lines.append((c.date, 0, c.category, c.amount, ZERO, ZERO, c.description))
    for p in student.payments.valid().select_related("receipt_book", "method", "term").prefetch_related("allocations__category"):
        for a in p.allocations.all():
            lines.append((p.date, 2, a.category, ZERO, ZERO, a.amount, f"{p.receipt_book.book_number}/{p.receipt_no}", p.term))
    lines = [l if len(l) == 8 else l + (None,) for l in lines]
    lines.sort(key=lambda x: (x[0], x[1]))
    rows, bal = [], ZERO
    for date_, order, desc, ch, di, pa, ref, term in lines:
        bal += ch - di - pa
        rows.append({"date": date_, "kind": {0: "charge", 1: "discount", 2: "payment"}[order], "term": term,
                     "desc": desc, "charge": ch, "discount": di, "payment": pa, "ref": ref, "balance": bal})
    tot = {"charge": sum((r["charge"] for r in rows), ZERO), "discount": sum((r["discount"] for r in rows), ZERO),
           "payment": sum((r["payment"] for r in rows), ZERO)}
    tot["balance"] = tot["charge"] - tot["discount"] - tot["payment"]
    return rows, tot


def annual_statement(student, year, students=None):
    """Consolidated statement of one student number for an academic year.
    -> {"ledgers": [{"student", "label", "shared", "rows", "tot"}], "tot": annual totals}.
    Each ledger (Student row) is counted once: a shared ledger that covers several terms appears once with all its
    terms in its label, independent term ledgers appear one after the other and add up to the annual total."""
    from students.models import in_year_q
    qs = students if students is not None else Student.objects.all()
    qs = (qs.filter(code=student.code).filter(in_year_q(year.pk if hasattr(year, "pk") else year))
          .select_related("term__year", "grade", "section").prefetch_related("term_links__term__year")
          .order_by("term__year__start_date", "term__number", "id"))
    ledgers = []
    for s in qs:
        rows, tot = statement(s)
        ledgers.append({"student": s, "label": s.ledger_label, "shared": bool(s.linked_terms), "rows": rows, "tot": tot})
    keys = ("charge", "discount", "payment", "balance")
    total = {k: sum((l["tot"][k] for l in ledgers), ZERO) for k in keys}
    return {"ledgers": ledgers, "tot": total}


def bus_rows(students):
    """Per bus subscriber: bus fee, paid towards the Bus category, remaining, days since the bus started."""
    students = [s for s in students if s.bus_enabled]
    _t, bus = _cats()
    paid = defaultdict(lambda: ZERO)
    if bus:
        for r in (allocations().filter(category=bus, payment__student_id__in=[s.pk for s in students])
                  .values("payment__student_id").annotate(t=Sum("amount"))):
            paid[r["payment__student_id"]] = r["t"]
    today, rows = date.today(), []
    for s in students:
        rem = s.bus_due - paid[s.pk]
        start = s.bus_start_date or s.fees_date
        rows.append({"student": s, "number": s.bus_number, "fee": s.bus_due, "discount": s.bus_discount_due, "paid": paid[s.pk], "remaining": rem,
                     "start": start, "days": (today - start).days if start and rem > 0 else 0})
    return rows


def remaining_by_category(students):
    """Remaining balance split into tuition / bus / other fees (they add up to the total remaining)."""
    students = list(students)
    ids = [s.pk for s in students]
    tuition, bus = _cats()
    out = {"tuition": ZERO, "bus": ZERO, "other": ZERO}
    paid = defaultdict(lambda: ZERO)
    for r in (allocations().filter(payment__student_id__in=ids).values("payment__student_id", "category_id").annotate(t=Sum("amount"))):
        paid[(r["payment__student_id"], r["category_id"])] = r["t"]
    other_charged = defaultdict(lambda: ZERO)
    for r in StudentCharge.objects.filter(student_id__in=ids).values("student_id", "category_id").annotate(t=Sum("amount")):
        other_charged[(r["student_id"], r["category_id"])] = r["t"]
    for s in students:
        out["tuition"] += s.net_tuition - (paid[(s.pk, tuition.pk)] if tuition else ZERO)
        out["bus"] += s.bus_due - (paid[(s.pk, bus.pk)] if bus else ZERO)
    tid, bid = (tuition.pk if tuition else None), (bus.pk if bus else None)
    for (sid, cid) in set(other_charged) | set(paid):
        if cid in (tid, bid):
            continue
        out["other"] += other_charged[(sid, cid)] - paid[(sid, cid)]
    return out


AGEING_BUCKETS = [(0, 30, "0-30"), (31, 60, "31-60"), (61, 90, "61-90"), (91, None, "90+")]


def last_payment_dates(student_ids):
    from .models import Payment
    from django.db.models import Max
    return {r["student_id"]: r["m"] for r in Payment.objects.valid().filter(student_id__in=student_ids)
            .values("student_id").annotate(m=Max("date"))}


def ageing(rows, today=None):
    """Arrears ageing: days since the last receivable (or since enrolment when nothing was paid), bucketed 0-30/31-60/61-90/90+.
    Adds last_payment / days / bucket to each row with a positive balance and returns the bucket totals."""
    today = today or date.today()
    debt = [r for r in rows if r["balance"] > 0]
    last = last_payment_dates([r["student"].pk for r in debt])
    buckets = {b[2]: {"label": b[2], "count": 0, "amount": ZERO} for b in AGEING_BUCKETS}
    for r in debt:
        r["last_payment"] = last.get(r["student"].pk)
        r["days"] = (today - (r["last_payment"] or r["student"].fees_date)).days
        for lo, hi, label in AGEING_BUCKETS:
            if r["days"] >= lo and (hi is None or r["days"] <= hi):
                r["bucket"] = label
                buckets[label]["count"] += 1
                buckets[label]["amount"] += r["balance"]
                break
        else:                       # negative days (future enrolment) -> newest bucket
            r["bucket"] = "0-30"; buckets["0-30"]["count"] += 1; buckets["0-30"]["amount"] += r["balance"]
    return list(buckets.values())


# ============================================================ cashboxes
def default_cashbox_for_payment(p):
    """Where a receivable lands when no cashbox was chosen: cash -> the till of the cashier whose user is the receipt
    book recipient (or who entered it); other methods -> the cashbox of the payment method. Same rule as before phase 3."""
    method = p.method
    if method is None:
        return None
    if method.is_cash:
        uid = (p.receipt_book.collector_id if p.receipt_book_id else None) or p.created_by_id
        return Cashbox.objects.filter(cashier__user_id=uid).first() if uid else None
    return Cashbox.objects.filter(method=method).first()


def default_cashbox_for_expense(method, user=None):
    """Expense paid with a non-cash method -> that method's cashbox; cash -> the user's own till (if any)."""
    if method is None:
        return None
    if not method.is_cash:
        return Cashbox.objects.filter(method=method).first()
    return Cashbox.objects.filter(cashier__user=user, is_active=True).first() if user else None


FLOW_KEYS = ("receipts", "other_revenues", "party_collections", "transfers_in", "advances_back", "adjust_in",
             "expenses", "transfers_out", "advances_out", "adjust_out")


def _grouped(qs, key, field="amount"):
    return {r[key]: r["t"] or ZERO for r in qs.values(key).annotate(t=Sum(field))}


def box_flows(boxes, d1=None, d2=None):
    """{box_id: {flow: amount, ..., "in", "out", "net"}} for many cashboxes with a handful of grouped queries."""
    from .models import Expense, CashboxTransfer, Advance, AdvanceSettlement, CashCount, RevenueEntry, PartyPayment
    ids = [b.pk if hasattr(b, "pk") else b for b in boxes]
    confirmed = CashboxTransfer.objects.filter(status=CashboxTransfer.Status.CONFIRMED)
    posted = CashCount.objects.filter(status=CashCount.Status.CLOSED, adjustment_posted=True, cashbox_id__in=ids)
    parts = {
        "receipts": _grouped(_rng(allocations().filter(payment__cashbox_id__in=ids), "payment__date", d1, d2), "payment__cashbox_id"),
        "other_revenues": _grouped(_rng(RevenueEntry.objects.filter(cashbox_id__in=ids), "date", d1, d2), "cashbox_id"),
        "party_collections": _grouped(_rng(PartyPayment.objects.filter(cashbox_id__in=ids), "date", d1, d2), "cashbox_id"),
        "transfers_in": _grouped(_rng(confirmed.filter(to_box_id__in=ids), "date", d1, d2), "to_box_id"),
        "transfers_out": _grouped(_rng(confirmed.filter(from_box_id__in=ids), "date", d1, d2), "from_box_id"),
        "expenses": _grouped(_rng(Expense.objects.filter(cashbox_id__in=ids), "date", d1, d2), "cashbox_id"),
        "advances_out": _grouped(_rng(Advance.objects.filter(cashbox_id__in=ids), "date", d1, d2), "cashbox_id"),
        "advances_back": _grouped(_rng(AdvanceSettlement.objects.filter(advance__cashbox_id__in=ids), "date", d1, d2),
                                  "advance__cashbox_id", "returned_amount"),
        "adjust_in": _grouped(_rng(posted.filter(difference__gt=0), "date", d1, d2), "cashbox_id", "difference"),
        "adjust_out": {k: -v for k, v in _grouped(_rng(posted.filter(difference__lt=0), "date", d1, d2), "cashbox_id", "difference").items()},
    }
    out = {}
    for i in ids:
        f = {k: parts[k].get(i, ZERO) for k in FLOW_KEYS}
        f["in"] = f["receipts"] + f["other_revenues"] + f["party_collections"] + f["transfers_in"] + f["advances_back"] + f["adjust_in"]
        f["out"] = f["expenses"] + f["transfers_out"] + f["advances_out"] + f["adjust_out"]
        f["net"] = f["in"] - f["out"]
        out[i] = f
    return out


def cashbox_balance(box, upto=None):
    return box.opening_balance + box_flows([box], None, upto)[box.pk]["net"]


def cashbox_balances(boxes=None, upto=None):
    """[{box, opening, balance}] - the balance of every cashbox at `upto` (None = today and everything after)."""
    boxes = list(boxes if boxes is not None else Cashbox.objects.all())
    f = box_flows(boxes, None, upto)
    return [{"box": b, "opening": b.opening_balance, "balance": b.opening_balance + f[b.pk]["net"]} for b in boxes]


def cashbox_report(boxes, d1, d2):
    """Opening / movements / closing per cashbox for a period (Balances screen, cashbox reports, Excel)."""
    boxes = list(boxes)
    before = cashbox_balances(boxes, d1 - timedelta(days=1))
    move = box_flows(boxes, d1, d2)
    rows = []
    for b, o in zip(boxes, before):
        m = dict(move[b.pk])
        m["adjust_net"] = m["adjust_in"] - m["adjust_out"]
        rows.append({"box": b, "opening": o["balance"], "move": m, "closing": o["balance"] + m["net"]})
    tot = {"opening": sum((r["opening"] for r in rows), ZERO), "closing": sum((r["closing"] for r in rows), ZERO)}
    for k in FLOW_KEYS + ("in", "out", "net", "adjust_net"):
        tot[k] = sum((r["move"][k] for r in rows), ZERO)
    return rows, tot


def check_outflow(box, amount, exclude_amount=ZERO):
    """-> (ok, available). Uses Settings -> overdraft rule only to tell the caller whether to block or warn."""
    if box is None or not amount:
        return True, None
    avail = cashbox_balance(box) + (exclude_amount or ZERO)
    return amount <= avail, avail


def pending_out(box, exclude=None):
    """Money already promised by pending (unconfirmed) transfers out of a box - not yet deducted, but not spendable either."""
    from .models import CashboxTransfer
    qs = CashboxTransfer.objects.filter(from_box=box, status=CashboxTransfer.Status.PENDING)
    if exclude:
        qs = qs.exclude(pk=exclude)
    return _sum(qs)


def overdraft_blocks():
    from core import appearance
    return appearance.get().get("overdraft_rule", "block") == "block"


# ---- older cashier / method API (kept: Balances, Balance details, Expenses, transfers and advances use it) ----------
def _legacy_flows(f):
    out = {"received": f["receipts"], "transfers_in": f["transfers_in"], "transfers_out": f["transfers_out"],
           "spent": f["expenses"], "advances_out": f["advances_out"], "advances_back": f["advances_back"],
           "adjustments": f["adjust_in"] - f["adjust_out"]}
    out["net"] = f["net"]
    return out


def cash_flows(cashier, d1=None, d2=None):
    """Cash movements of one cashier (= of the cashier's till cashbox) between d1 and d2."""
    box = getattr(cashier, "cashbox", None) if hasattr(cashier, "cashbox") else None
    if box is None:
        return _legacy_flows({k: ZERO for k in FLOW_KEYS + ("in", "out", "net")})
    return _legacy_flows(box_flows([box], d1, d2)[box.pk])


def cashier_balance(cashier, upto=None):
    box = getattr(cashier, "cashbox", None) if hasattr(cashier, "cashbox") else None
    return cashbox_balance(box, upto) if box else cashier.opening_balance


def cashier_balances():
    """Current balance of every cashier (= its till)."""
    from core.models import Cashier
    rows = []
    for c in Cashier.objects.select_related("user", "cashbox"):
        box = getattr(c, "cashbox", None) if hasattr(c, "cashbox") else None
        opening = box.opening_balance if box else c.opening_balance
        f = cash_flows(c)
        rows.append({"cashier": c, "box": box, "opening": opening, "collected": f["received"], "in": f["transfers_in"],
                     "out": f["transfers_out"], "spent": f["spent"], "advances": f["advances_out"] - f["advances_back"],
                     "balance": opening + f["net"]})
    return rows


def balances_report(d1, d2, boxes=None):
    """Opening / movements / closing per cashier till, per bank-or-wallet account, and advances held per user."""
    from core.models import Cashier, PaymentMethod
    from .models import Expense, Advance, AdvanceSettlement
    visible = None if boxes is None else {b.pk for b in boxes}
    before = d1 - timedelta(days=1)
    cash = []
    for c in Cashier.objects.select_related("user", "cashbox"):
        box = getattr(c, "cashbox", None) if hasattr(c, "cashbox") else None
        if box is None or (visible is not None and box.pk not in visible):
            continue
        o, m = cashbox_balance(box, before), cash_flows(c, d1, d2)
        cash.append({"cashier": c, "box": box, "opening": o, "move": m, "closing": o + m["net"]})
    accounts = []
    for m in PaymentMethod.objects.filter(is_cash=False).select_related("cashbox"):
        box = getattr(m, "cashbox", None) if hasattr(m, "cashbox") else None
        if box is None or (visible is not None and box.pk not in visible):
            continue
        o, f = cashbox_balance(box, before), box_flows([box], d1, d2)[box.pk]
        accounts.append({"method": m, "box": box, "opening": o, "incoming": f["in"], "outgoing": f["out"], "closing": o + f["net"]})
    from django.contrib.auth.models import User
    custody = []
    if visible is None:
        for u in User.objects.filter(advances__isnull=False).distinct():
            def held(a, b):
                issued = _sum(_rng(Advance.objects.filter(custodian=u), "date", a, b))
                spent = _sum(_rng(Expense.objects.filter(advance__custodian=u), "date", a, b))
                back = _sum(_rng(AdvanceSettlement.objects.filter(advance__custodian=u), "date", a, b), "returned_amount")
                return issued, spent, back
            oi, os_, ob = held(None, before)
            i, sp, bk = held(d1, d2)
            o = oi - os_ - ob
            custody.append({"user": u, "opening": o, "issued": i, "spent": sp, "returned": bk, "closing": o + i - sp - bk})
    return cash, accounts, custody


def ledger(kind, obj, d1, d2):
    """Every transaction of one cashbox ('cashbox'), cashier till ('cashier'), bank/wallet method ('method') or advance
    holder ('custody'), with a running balance. Returns (opening, rows, closing, totals); rows are limited to d1..d2."""
    from .models import Payment, Expense, CashboxTransfer, Advance, AdvanceSettlement, CashCount, RevenueEntry, PartyPayment
    ev = []  # (date, order, id, type, ref, desc, incoming, outgoing)

    def exp_events(qs):
        for x in qs.select_related("category", "item"):
            d = str(x.category) + (f" › {x.item.label}" if x.item_id else "") + (f" — {x.description}" if x.description else "")
            ev.append((x.date, 2, x.pk, "expense", x.number or "", d, ZERO, x.amount))

    if kind in ("cashier", "method"):
        obj = getattr(obj, "cashbox", None) if hasattr(obj, "cashbox") else None
        kind = "cashbox"
        if obj is None:
            return ZERO, [], ZERO, {"in": ZERO, "out": ZERO}
    if kind == "cashbox":
        opening0 = obj.opening_balance
        for p in (Payment.objects.valid().filter(cashbox=obj).select_related("student", "receipt_book")
                  .annotate(t=Sum("allocations__amount"))):
            ev.append((p.date, 0, p.pk, "payment", f"{p.receipt_book.book_number}/{p.receipt_no}", p.student.full_name, p.t or ZERO, ZERO))
        for r in RevenueEntry.objects.filter(cashbox=obj).select_related("source"):
            ev.append((r.date, 0, r.pk, "other_revenue", r.number, str(r.source), r.amount, ZERO))
        for p in PartyPayment.objects.filter(cashbox=obj).select_related("party"):
            ev.append((p.date, 0, p.pk, "party_collection", p.number, str(p.party), p.amount, ZERO))
        tr = CashboxTransfer.objects.filter(status=CashboxTransfer.Status.CONFIRMED)
        for t in tr.filter(to_box=obj).select_related("from_box"):
            ev.append((t.date, 1, t.pk, "transfer_in", t.number, f"{t.from_box}" + (f" — {t.note}" if t.note else ""), t.amount, ZERO))
        for t in tr.filter(from_box=obj).select_related("to_box"):
            ev.append((t.date, 1, t.pk, "transfer_out", t.number, f"{t.to_box}" + (f" — {t.note}" if t.note else ""), ZERO, t.amount))
        exp_events(Expense.objects.filter(cashbox=obj))
        for a in Advance.objects.filter(cashbox=obj).select_related("custodian"):
            ev.append((a.date, 3, a.pk, "advance_out", a.reference, a.custodian.get_full_name() or a.custodian.username, ZERO, a.amount))
        for s in AdvanceSettlement.objects.filter(advance__cashbox=obj, returned_amount__gt=0).select_related("advance__custodian"):
            ev.append((s.date, 4, s.pk, "advance_back", s.advance.reference, s.advance.custodian.get_full_name() or s.advance.custodian.username, s.returned_amount, ZERO))
        for c in CashCount.objects.filter(cashbox=obj, status=CashCount.Status.CLOSED, adjustment_posted=True).exclude(difference=0):
            ev.append((c.date, 9, c.pk, "count_adjust", "", c.reason, max(c.difference, ZERO), max(-c.difference, ZERO)))
    else:  # custody: obj is a User
        opening0 = ZERO
        for a in Advance.objects.filter(custodian=obj):
            ev.append((a.date, 0, a.pk, "advance_in", a.reference, a.purpose, a.amount, ZERO))
        exp_events(Expense.objects.filter(advance__custodian=obj))
        for s in AdvanceSettlement.objects.filter(advance__custodian=obj, returned_amount__gt=0).select_related("advance"):
            ev.append((s.date, 3, s.pk, "advance_back", s.advance.reference, s.note, ZERO, s.returned_amount))
    ev.sort(key=lambda e: (e[0], e[1], e[2]))
    bal, opening, rows = opening0, opening0, []
    for d, _o, _i, typ, ref, desc, inc, out in ev:
        if d < d1:
            bal += inc - out; opening = bal; continue
        if d > d2:
            break
        bal += inc - out
        rows.append({"date": d, "type": typ, "ref": ref, "desc": desc, "in": inc, "out": out, "balance": bal})
    totals_ = {"in": sum((r["in"] for r in rows), ZERO), "out": sum((r["out"] for r in rows), ZERO)}
    return opening, rows, opening + totals_["in"] - totals_["out"], totals_


def day_sheet(box, d):
    """Everything that happened in one cashbox on one day (prints on one page)."""
    from .models import Payment, Expense, CashboxTransfer, Advance, AdvanceSettlement, CashCount, RevenueEntry, PartyPayment
    opening = cashbox_balance(box, d - timedelta(days=1))
    f = box_flows([box], d, d)[box.pk]
    pays = Payment.objects.valid().filter(cashbox=box, date=d).select_related("student", "receipt_book", "method").annotate(t=Sum("allocations__amount"))
    by_method = defaultdict(lambda: {"count": 0, "amount": ZERO})
    for p in pays:
        x = by_method[str(p.method)]; x["count"] += 1; x["amount"] += p.t or ZERO
    tr = CashboxTransfer.objects.filter(date=d).filter(Q(from_box=box) | Q(to_box=box)).select_related("from_box", "to_box")
    return {
        "box": box, "date": d, "opening": opening, "flows": f, "closing": opening + f["net"],
        "payments": list(pays.order_by("receipt_book__book_number", "receipt_no")),
        "other_revenues": list(RevenueEntry.objects.filter(cashbox=box, date=d).select_related("source", "method")),
        "party_collections": list(PartyPayment.objects.filter(cashbox=box, date=d).select_related("party", "method")),
        "by_method": sorted(({"method": k, **v} for k, v in by_method.items()), key=lambda r: -r["amount"]),
        "expenses": list(Expense.objects.filter(cashbox=box, date=d).select_related("category", "item")),
        "transfers": list(tr), "advances": list(Advance.objects.filter(cashbox=box, date=d).select_related("custodian")),
        "returns": list(AdvanceSettlement.objects.filter(advance__cashbox=box, date=d, returned_amount__gt=0).select_related("advance")),
        "count": CashCount.objects.filter(cashbox=box, date=d).first(),
    }


def cashier_performance(allocs, d1, d2):
    """Receipts count / amount per day and per collecting user (receipt book recipient, else the user who entered it)."""
    from django.contrib.auth.models import User
    qs = _rng(allocs, "payment__date", d1, d2).annotate(rid=Coalesce("payment__receipt_book__collector_id", "payment__created_by_id"))
    rows = list(qs.values("payment__date", "rid").annotate(t=Sum("amount"), n=Count("payment", distinct=True)).order_by("payment__date"))
    users = {u.pk: u for u in User.objects.filter(pk__in={r["rid"] for r in rows if r["rid"]})}
    per_user = defaultdict(lambda: {"count": 0, "amount": ZERO, "days": set()})
    days = defaultdict(lambda: defaultdict(lambda: {"count": 0, "amount": ZERO}))
    for r in rows:
        u = per_user[r["rid"]]
        u["count"] += r["n"]; u["amount"] += r["t"]; u["days"].add(r["payment__date"])
        days[r["payment__date"]][r["rid"]] = {"count": r["n"], "amount": r["t"]}
    cols = sorted(per_user, key=lambda k: -per_user[k]["amount"])
    label = lambda k: (users[k].get_full_name() or users[k].username) if k in users else "—"
    summary = [{"user_id": k, "user": label(k), "count": per_user[k]["count"], "amount": per_user[k]["amount"],
                "days": len(per_user[k]["days"]), "avg": per_user[k]["amount"] / per_user[k]["count"] if per_user[k]["count"] else ZERO}
               for k in cols]
    grid = [{"date": d, "cells": [days[d].get(k, {"count": 0, "amount": ZERO}) for k in cols],
             "count": sum(v["count"] for v in days[d].values()), "amount": sum((v["amount"] for v in days[d].values()), ZERO)}
            for d in sorted(days)]
    tot = {"count": sum(s["count"] for s in summary), "amount": sum((s["amount"] for s in summary), ZERO)}
    return {"users": summary, "grid": grid, "total": tot}
