"""Excel helpers: styled workbooks, templates, bulk import, full export / import.
Header cells (row 1) are fixed English keys so files stay machine-readable in any UI language."""
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.db import transaction
from core.numbers import parse_decimal
from django.http import HttpResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core import scope
from core.models import (SchoolSettings, AcademicYear, GradeLevel, PaymentMethod, FeeCategory, ExpenseItem, Cashier,
                         Section, FeeSchedule, Cashbox)
from students.models import Student, StudentTermLink
from finance.models import (ReceiptBook, Payment, PaymentAllocation, StudentCharge, Expense, CashierTransfer,
                            Advance, AdvanceSettlement, CashboxTransfer, CashCount)

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

STUDENT_COLS = ["code", "full_name", "grade", "enrollment_date", "gender", "birth_date", "guardian_name",
                "guardian_relation", "guardian_phone", "guardian_phone2", "guardian_email", "address",
                "base_tuition", "discount", "bus_enabled", "bus_fee", "bus_start_date", "status", "academic_year", "notes", "bus_number", "term", "bus_discount", "ledger_mode", "section"]
# student_year / student_term pick the term ledger when a student number has several (optional otherwise)
PAYMENT_COLS = ["student_code", "date", "method", "book_number", "receipt_no", "category", "amount", "reference", "notes",
                "cashbox", "is_void", "void_reason", "student_year", "student_term"]
CHARGE_COLS = ["student_code", "category", "amount", "date", "description", "student_year", "student_term"]
STUDENT_EXAMPLE = ["S100", "Ahmed Ali", "Grade 1", "2026-09-01", "M", "2019-05-12", "Ali Hassan", "Father", "01000000000",
                   "", "", "Cairo", 12000, 1000, "yes", 2500, "2026-09-01", "active", "", "", "B1", 1, 0, "", "AR"]
PAYMENT_EXAMPLE = ["S100", "2026-09-10", "Cash", "1", 1, "Tuition", 5000, "", "", "", "", ""]
EXPENSE_COLS = ["number", "date", "category", "item", "amount", "method", "cashier", "description", "cashbox", "section",
                "revenue_item", "vat_amount"]


# ---------------------------------------------------------------- writing
def _style(ws, widths=None):
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E79")
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws.freeze_panes = "A2"
    for i, col in enumerate(ws.columns, 1):
        w = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[get_column_letter(i)].width = min(max(w + 3, 12), 40)


def _cell(v):
    if isinstance(v, Decimal):
        return float(v)
    return v


def sheet(wb, title, headers, rows):
    """Writes a sheet; amounts use the configured decimal places and dates the configured date format (display only)."""
    from datetime import date as _d, datetime as _dt
    from core import appearance
    ap = appearance.get()
    money_fmt = "#,##0" + ("." + "0" * ap["decimals"] if ap["decimals"] else "")
    date_fmt = appearance.EXCEL_DATE.get(ap["date"], "yyyy-mm-dd")
    ws = wb.create_sheet(title)
    ws.append(list(headers))
    for r in rows:
        ws.append([_cell(v) for v in r])
        for c, v in zip(ws[ws.max_row], r):
            if isinstance(v, Decimal):
                c.number_format = money_fmt
            elif isinstance(v, (_d, _dt)):
                c.number_format = date_fmt
    _style(ws)
    return ws


def new_wb():
    wb = Workbook(); wb.remove(wb.active); return wb


def wb_response(wb, filename):
    buf = BytesIO(); wb.save(buf)
    r = HttpResponse(buf.getvalue(), content_type=XLSX)
    r["Content-Disposition"] = f'attachment; filename="{filename}"'
    return r


def tables_response(filename, sheets):
    """sheets: [(title, headers, rows)] -> xlsx download (used by report exports)."""
    wb = new_wb()
    for title, headers, rows in sheets:
        sheet(wb, str(title)[:31].replace("/", "-"), [str(h) for h in headers], rows)
    return wb_response(wb, filename)


# -------------------------------------------------------------- templates
def _lists_sheet(wb):
    ws = wb.create_sheet("Valid values")
    cols = [("grade", [g.name for g in GradeLevel.objects.all()] + [g.name_en for g in GradeLevel.objects.all() if g.name_en]),
            ("method", [m.name for m in PaymentMethod.objects.all()] + [m.name_en for m in PaymentMethod.objects.all() if m.name_en]),
            ("category", [c.name for c in FeeCategory.objects.filter(kind="fee")] + [c.name_en for c in FeeCategory.objects.filter(kind="fee") if c.name_en]),
            ("book_number", [b.book_number for b in ReceiptBook.objects.all()]),
            ("status", ["active", "withdrawn", "graduated"]), ("bus_enabled", ["yes", "no"]),
            ("section", [x.code for x in Section.objects.filter(is_active=True)] + [x.name for x in Section.objects.filter(is_active=True)]),
            ("cashbox", [b.name for b in Cashbox.objects.filter(is_active=True)])]
    for i, (h, vals) in enumerate(cols, 1):
        ws.cell(1, i, h)
        for j, v in enumerate(vals, 2):
            ws.cell(j, i, v)
    _style(ws)


def template_wb(kind):
    wb = new_wb()
    cols, example = (STUDENT_COLS, STUDENT_EXAMPLE) if kind == "students" else (PAYMENT_COLS, PAYMENT_EXAMPLE)
    sheet(wb, "Students" if kind == "students" else "Payments", cols, [])
    sheet(wb, "Example", cols, [example])
    _lists_sheet(wb)
    return wb


# ----------------------------------------------------------- full export
def export_all():
    wb = new_wb()
    s = SchoolSettings.load()
    import json
    sheet(wb, "School", ["school_name", "school_name_en", "address", "phone", "currency_code", "currency_symbol", "receipt_footer",
                         "required_fields"],
          [[s.school_name, s.school_name_en, s.address, s.phone, s.currency_code, s.currency_symbol, s.receipt_footer,
            json.dumps(s.required_fields or {})]])
    sheet(wb, "Years", ["name", "start_date", "end_date", "is_current"],
          [[y.name, y.start_date, y.end_date, "yes" if y.is_current else "no"] for y in AcademicYear.objects.all()])
    sheet(wb, "Sections", ["code", "name", "name_en", "sort_order", "is_active", "is_default"],
          [[x.code, x.name, x.name_en, x.sort_order, _yn(x.is_active), _yn(x.is_default)] for x in Section.objects.all()])
    sheet(wb, "Grades", ["name", "name_en", "sort_order", "default_tuition", "is_active"],
          [[g.name, g.name_en, g.sort_order, g.default_tuition, _yn(g.is_active)] for g in GradeLevel.objects.all()])
    sheet(wb, "Methods", ["name", "name_en", "is_cash", "opening_balance", "is_active"],
          [[m.name, m.name_en, _yn(m.is_cash), m.opening_balance, _yn(m.is_active)] for m in PaymentMethod.objects.all()])
    sheet(wb, "FeeSchedules", ["section", "grade", "tuition", "bus_fee"],
          [[f.section.code, f.grade.name, f.tuition, f.bus_fee] for f in FeeSchedule.objects.select_related("section", "grade")])
    sheet(wb, "Categories", ["kind", "system_code", "name", "name_en", "default_amount", "is_active", "monthly_budget"],
          [[c.kind, c.system_code, c.name, c.name_en, c.default_amount, _yn(c.is_active), c.monthly_budget] for c in FeeCategory.objects.all()])
    sheet(wb, "ExpenseItems", ["category", "name", "name_en", "is_active"],
          [[i.category.name, i.name, i.name_en, _yn(i.is_active)] for i in ExpenseItem.objects.select_related("category")])
    sheet(wb, "Cashiers", ["name", "username", "opening_balance", "is_active"],
          [[c.name, c.user.username if c.user else "", c.opening_balance, _yn(c.is_active)] for c in Cashier.objects.select_related("user")])
    sheet(wb, "Cashboxes", ["name", "name_en", "kind", "opening_balance", "users", "cashier", "method", "section", "sort_order", "is_active"],
          [[b.name, b.name_en, b.kind, b.opening_balance, ",".join(u.username for u in b.users.all()), b.cashier.name if b.cashier else "",
            b.method.name if b.method else "", b.section.code if b.section else "", b.sort_order, _yn(b.is_active)]
           for b in Cashbox.objects.select_related("cashier", "method", "section").prefetch_related("users")])
    links = [["category", c.name, "", r.name] for c in FeeCategory.objects.filter(kind="expense").prefetch_related("linked_revenue") for r in c.linked_revenue.all()]
    links += [["item", i.category.name, i.name, r.name] for i in ExpenseItem.objects.select_related("category").prefetch_related("revenue_items") for r in i.revenue_items.all()]
    sheet(wb, "RevenueLinks", ["link", "expense_category", "expense_item", "revenue_item"], links)
    sheet(wb, "ReceiptBooks", ["book_number", "start_no", "end_no", "collector", "is_active"],
          [[b.book_number, b.start_no, b.end_no, b.collector.username if b.collector else "", _yn(b.is_active)]
           for b in ReceiptBook.objects.select_related("collector")])
    sheet(wb, "Students", STUDENT_COLS, [
        [s.code, s.full_name, s.grade.name, s.enrollment_date, s.gender, s.birth_date, s.guardian_name, s.guardian_relation,
         s.guardian_phone, s.guardian_phone2, s.guardian_email, s.address, s.base_tuition, s.discount, _yn(s.bus_enabled),
         s.bus_fee, s.bus_start_date, s.status, s.academic_year.name if s.academic_year else "", s.notes,
         s.bus_number, s.term.number if s.term else "", s.bus_discount, s.ledger_mode, s.section.code]
        for s in Student.objects.select_related("grade", "academic_year", "term", "section").order_by("id")])
    sheet(wb, "StudentTermLinks", ["student_code", "student_year", "student_term", "linked_year", "linked_term"],
          [[l.student.code, *_ledger_key(l.student), l.term.year.name, l.term.number]
           for l in StudentTermLink.objects.select_related("student__term__year", "student__academic_year", "term__year")])
    sheet(wb, "Charges", CHARGE_COLS,
          [[c.student.code, c.category.name, c.amount, c.date, c.description, *_ledger_key(c.student)]
           for c in StudentCharge.objects.select_related("student__term__year", "student__academic_year", "category")])
    rows = []
    for p in (Payment.objects.select_related("student__term__year", "student__academic_year", "method", "receipt_book", "cashbox")
              .prefetch_related("allocations__category").order_by("date", "id")):
        for a in p.allocations.all():
            rows.append([p.student.code, p.date, p.method.name, p.receipt_book.book_number, p.receipt_no,
                         a.category.name, a.amount, p.reference, p.notes, p.cashbox.name if p.cashbox else "", _yn(p.is_void), p.void_reason,
                         *_ledger_key(p.student)])
    sheet(wb, "Payments", PAYMENT_COLS, rows)
    sheet(wb, "Expenses", EXPENSE_COLS,
          [[e.number, e.date, e.category.name, e.item.name if e.item else "", e.amount, e.method.name if e.method else "",
            e.cashier.name if e.cashier else "", e.description, e.cashbox.name if e.cashbox else "", e.section.code if e.section else "",
            e.revenue_item.name if e.revenue_item else "", e.vat_amount]
           for e in Expense.objects.filter(settlement=None).select_related("category", "item", "method", "cashier", "cashbox", "section", "revenue_item")])
    sheet(wb, "CashboxTransfers", ["number", "date", "from_box", "to_box", "amount", "status", "reference", "note"],
          [[t.number, t.date, t.from_box.name, t.to_box.name, t.amount, t.status, t.reference, t.note]
           for t in CashboxTransfer.objects.select_related("from_box", "to_box").order_by("date", "id")])
    sheet(wb, "Advances", ["reference", "date", "cashier", "custodian", "amount", "purpose", "cashbox"],
          [[a.reference, a.date, a.cashier.name if a.cashier else "", a.custodian.username, a.amount, a.purpose, a.cashbox.name if a.cashbox else ""]
           for a in Advance.objects.select_related("cashier", "custodian", "cashbox")])
    sheet(wb, "Settlements", ["advance", "date", "returned_amount", "note"],
          [[st.advance.reference, st.date, st.returned_amount, st.note] for st in AdvanceSettlement.objects.select_related("advance")])
    sheet(wb, "SettlementLines", ["advance", "settlement_date", "category", "item", "amount", "description"],
          [[e.advance.reference, e.settlement.date, e.category.name, e.item.name if e.item else "", e.amount, e.description]
           for e in Expense.objects.exclude(settlement=None).select_related("advance", "settlement", "category", "item")])
    sheet(wb, "CashCounts", ["cashbox", "date", "expected", "counted", "difference", "reason", "status", "adjustment_posted"],
          [[c.cashbox.name, c.date, c.expected, c.counted, c.difference, c.reason, c.status, _yn(c.adjustment_posted)]
           for c in CashCount.objects.select_related("cashbox").order_by("date", "id")])
    return wb


def _yn(b):
    return "yes" if b else "no"


# ---------------------------------------------------------------- reading
@dataclass
class Result:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list = field(default_factory=list)   # (sheet, row, message)

    def err(self, sh, row, msg):
        self.errors.append((sh, row, msg))

    def add(self, other):
        self.created += other.created; self.updated += other.updated
        self.skipped += other.skipped; self.errors += other.errors


def _rows(ws):
    it = ws.iter_rows(values_only=True)
    head = next(it, None)
    if not head:
        return
    keys = [str(h).strip().lower() if h is not None else "" for h in head]
    for n, row in enumerate(it, 2):
        d = {k: v for k, v in zip(keys, row) if k}
        if any(v not in (None, "") for v in d.values()):
            yield n, d


def _s(v):
    return "" if v is None else str(v).strip()


def _dec(v, default=None):
    if v in (None, ""):
        return default
    try:
        return parse_decimal(v) if isinstance(v, str) else Decimal(str(v)).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(f"invalid number: {v}")


def _date(v, default=None):
    if v in (None, ""):
        return default
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(str(v).strip(), f).date()
        except ValueError:
            pass
    raise ValueError(f"invalid date: {v} (use YYYY-MM-DD)")


def _bool(v, default=None):
    if v in (None, ""):
        return default
    return str(v).strip().lower() in ("1", "yes", "y", "true", "نعم", "x")


def _index(qs, *fields):
    out = {}
    for o in qs:
        for f in fields:
            val = getattr(o, f, "")
            if val:
                out[str(val).strip().lower()] = o
    return out


def _need(d, *keys):
    miss = [k for k in keys if _s(d.get(k)) == ""]
    if miss:
        raise ValueError("missing: " + ", ".join(miss))


# --- importers: each takes a worksheet, returns Result; they never commit on their own
def imp_school(ws, user=None):
    r = Result()
    for n, d in _rows(ws):
        s = SchoolSettings.load()
        for k in ("school_name", "school_name_en", "address", "phone", "currency_code", "currency_symbol", "receipt_footer"):
            if k in d and d[k] is not None:
                setattr(s, k, _s(d[k]))
        if _s(d.get("required_fields")):
            import json
            try:
                v = json.loads(_s(d["required_fields"]))
                if isinstance(v, dict):
                    s.required_fields = v
            except ValueError:
                r.err(ws.title, n, "invalid required_fields")
        s.save(); r.updated += 1
    return r


def _simple(ws, r, model, keyfn, fields, bools=(), decs=(), ints=(), dates=()):
    for n, d in _rows(ws):
        try:
            key = keyfn(d)
            vals = {}
            for f in fields:
                if f not in d or d[f] in (None, ""):
                    continue
                v = d[f]
                vals[f] = (_bool(v) if f in bools else _dec(v) if f in decs else int(v) if f in ints
                           else _date(v) if f in dates else _s(v))
            obj = model.objects.filter(**key).first()
            if obj:
                for k, v in vals.items():
                    setattr(obj, k, v)
                obj.save(); r.updated += 1
            else:
                model.objects.create(**key, **vals); r.created += 1
        except Exception as e:   # noqa - report any row problem, keep going
            r.err(ws.title, n, str(e))
    return r


def imp_years(ws, user=None):
    def key(d):
        _need(d, "name", "start_date", "end_date"); return {"name": _s(d["name"])}
    return _simple(ws, Result(), AcademicYear, key, ["start_date", "end_date", "is_current"], bools=["is_current"], dates=["start_date", "end_date"])


def imp_grades(ws, user=None):
    def key(d):
        _need(d, "name"); return {"name": _s(d["name"])}
    return _simple(ws, Result(), GradeLevel, key, ["name_en", "sort_order", "default_tuition", "is_active"],
                   bools=["is_active"], decs=["default_tuition"], ints=["sort_order"])


def imp_methods(ws, user=None):
    def key(d):
        _need(d, "name"); return {"name": _s(d["name"])}
    return _simple(ws, Result(), PaymentMethod, key, ["name_en", "is_cash", "opening_balance", "is_active"],
                   bools=["is_cash", "is_active"], decs=["opening_balance"])


def imp_categories(ws, user=None):
    def key(d):
        _need(d, "name")
        return {"system_code": _s(d["system_code"])} if _s(d.get("system_code")) else {"name": _s(d["name"]), "system_code": ""}
    return _simple(ws, Result(), FeeCategory, key, ["kind", "name", "name_en", "default_amount", "is_active", "monthly_budget"],
                   bools=["is_active"], decs=["default_amount", "monthly_budget"])


def imp_sections(ws, user=None):
    def key(d):
        _need(d, "code", "name"); return {"code": _s(d["code"])}
    return _simple(ws, Result(), Section, key, ["name", "name_en", "sort_order", "is_active", "is_default"],
                   bools=["is_active", "is_default"], ints=["sort_order"])


def _section_index():
    return _index(Section.objects.all(), "code", "name", "name_en")


def imp_fee_schedules(ws, user=None):
    r = Result()
    secs, grades = _section_index(), _index(GradeLevel.objects.all(), "name", "name_en")
    for n, d in _rows(ws):
        try:
            _need(d, "section", "grade")
            sec, g = secs.get(_s(d["section"]).lower()), grades.get(_s(d["grade"]).lower())
            if not sec: raise ValueError(f"unknown section: {d['section']}")
            if not g: raise ValueError(f"unknown grade: {d['grade']}")
            obj, new = FeeSchedule.objects.get_or_create(section=sec, grade=g)
            obj.tuition, obj.bus_fee = _dec(d.get("tuition"), Decimal("0")), _dec(d.get("bus_fee"), Decimal("0"))
            obj.save(); r.created += new; r.updated += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_cashboxes(ws, user=None):
    """Matched by linked cashier / payment method first (they get a box automatically), then by name."""
    from django.contrib.auth.models import User
    r = Result()
    secs = _section_index()
    cashiers, methods = _index(Cashier.objects.all(), "name"), _index(PaymentMethod.objects.all(), "name", "name_en")
    for n, d in _rows(ws):
        try:
            _need(d, "name", "kind")
            kind = _s(d["kind"]).lower()
            if kind not in Cashbox.Kind.values: raise ValueError(f"invalid kind: {d['kind']} (till / safe / bank / wallet)")
            c = cashiers.get(_s(d.get("cashier")).lower()) if _s(d.get("cashier")) else None
            m = methods.get(_s(d.get("method")).lower()) if _s(d.get("method")) else None
            if _s(d.get("cashier")) and not c: raise ValueError(f"unknown cashier: {d['cashier']}")
            if _s(d.get("method")) and not m: raise ValueError(f"unknown payment method: {d['method']}")
            box = (c and Cashbox.objects.filter(cashier=c).first()) or (m and Cashbox.objects.filter(method=m).first()) \
                or Cashbox.objects.filter(name=_s(d["name"])).first()
            new = box is None
            box = box or Cashbox()
            box.name, box.name_en, box.kind, box.cashier, box.method = _s(d["name"]), _s(d.get("name_en")), kind, c, m
            ob = _dec(d.get("opening_balance"))
            if ob is not None: box.opening_balance = ob
            if _s(d.get("section")):
                sec = secs.get(_s(d["section"]).lower())
                if not sec: raise ValueError(f"unknown section: {d['section']}")
                box.section = sec
            if _s(d.get("sort_order")): box.sort_order = int(float(_s(d["sort_order"])))
            box.is_active = _bool(d.get("is_active"), True)
            box.save()
            names = [x.strip() for x in _s(d.get("users")).split(",") if x.strip()]
            us = list(User.objects.filter(username__in=names))
            if len(us) != len(set(names)): raise ValueError("unknown user in users")
            if names: box.users.set(us)
            r.created += new; r.updated += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_revenue_links(ws, user=None):
    r = Result()
    cats = _index(FeeCategory.objects.filter(kind="expense"), "name", "name_en")
    revs = _index(FeeCategory.objects.exclude(kind="expense"), "name", "name_en")
    for n, d in _rows(ws):
        try:
            _need(d, "link", "expense_category", "revenue_item")
            cat, rev = cats.get(_s(d["expense_category"]).lower()), revs.get(_s(d["revenue_item"]).lower())
            if not cat: raise ValueError(f"unknown expense category: {d['expense_category']}")
            if not rev: raise ValueError(f"unknown revenue item: {d['revenue_item']}")
            if _s(d["link"]).lower() == "item":
                it = ExpenseItem.objects.filter(category=cat, name=_s(d.get("expense_item"))).first()
                if not it: raise ValueError(f"unknown expense item: {d.get('expense_item')}")
                it.revenue_items.add(rev)
            else:
                cat.linked_revenue.add(rev)
            r.updated += 1
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_books(ws, user=None):
    from django.contrib.auth.models import User
    r = Result()
    for n, d in _rows(ws):
        try:
            _need(d, "book_number", "start_no", "end_no")
            b = ReceiptBook.objects.filter(book_number=_s(d["book_number"])).first() or ReceiptBook(book_number=_s(d["book_number"]))
            new = b.pk is None
            b.start_no, b.end_no = int(d["start_no"]), int(d["end_no"])
            b.is_active = _bool(d.get("is_active"), True)
            if _s(d.get("collector")):
                b.collector = User.objects.filter(username=_s(d["collector"])).first()
            b.full_clean(); b.save()
            r.created += new; r.updated += (not new)
        except Exception as e:
            r.err(ws.title, n, getattr(e, "messages", [str(e)])[0] if hasattr(e, "messages") else str(e))
    return r


def _ledger_key(st):
    """(academic year name, term number) that identifies a student's term ledger in the Excel sheets."""
    y = st.term.year if st.term_id else st.academic_year
    return [y.name if y else "", st.term.number if st.term_id else ""]


def _term_of(year_name, term_no, years=None):
    from core.models import AcademicTerm
    if _s(year_name) == "" or _s(term_no) == "":
        return None
    y = (years or {}).get(_s(year_name).lower()) or AcademicYear.objects.filter(name=_s(year_name)).first()
    try:
        num = int(float(_s(term_no)))
    except ValueError:
        raise ValueError(f"invalid term: {term_no}")
    t = AcademicTerm.objects.filter(year=y, number=num).first() if y else None
    if not t:
        raise ValueError(f"unknown term {num} of year {year_name}")
    return t


def _find_student(qs, code, year_name="", term_no=""):
    """Student row (ledger) for a code; student_year + student_term choose among several term ledgers.
    Without them: the only ledger, else the ledger of the active term, else an error."""
    from core.models import AcademicTerm
    code = _s(code)
    t = _term_of(year_name, term_no)
    rows = list(qs.filter(code=code))
    if t is not None:
        hit = [r for r in rows if r.term_id == t.pk] or [r for r in rows if r.belongs_to_term(t)]
        return hit[0] if hit else None
    if len(rows) <= 1:
        return rows[0] if rows else None
    cur = AcademicTerm.current()
    hit = [r for r in rows if r.belongs_to_term(cur)]
    if hit:
        return hit[0]
    raise ValueError(f"student {code} has several term ledgers: fill student_year and student_term")


def imp_term_links(ws, user=None):
    r = Result()
    qs = Student.objects.for_user(user) if user is not None else Student.objects.all()
    for n, d in _rows(ws):
        try:
            _need(d, "student_code", "linked_year", "linked_term")
            st = _find_student(qs, d["student_code"], d.get("student_year"), d.get("student_term"))
            if not st: raise ValueError(f"unknown student: {d['student_code']}")
            t = _term_of(d["linked_year"], d["linked_term"])
            if Student.objects.filter(code=st.code, term=t).exclude(pk=st.pk).exists():
                raise ValueError(f"student {st.code} already has its own ledger in term {t}")
            _, new = StudentTermLink.objects.get_or_create(student=st, term=t)
            r.created += new; r.skipped += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_students(ws, user=None):
    r = Result()
    grades = _index(GradeLevel.objects.all(), "name", "name_en")
    years = _index(AcademicYear.objects.all(), "name")
    secs = _section_index()
    cur = AcademicYear.current()
    acc = scope.access(user)
    fallback = Section.objects.filter(pk=acc["default_section"]).first() if acc["default_section"] else None
    if fallback is None or not scope.can_use_section(user, fallback.pk):
        fallback = Section.default() if scope.allowed_ids(user) is None else scope.sections_for(user, active_only=True).first()
    for n, d in _rows(ws):
        try:
            _need(d, "code", "full_name", "grade")
            g = grades.get(_s(d["grade"]).lower())
            if not g:
                raise ValueError(f"unknown grade: {d['grade']}")
            # the ledger: (code, year, term) when the year and term are given, else the only row with this code
            t_key = _term_of(d.get("academic_year"), d.get("term"), years) if _s(d.get("academic_year")) and _s(d.get("term")) else None
            same = Student.objects.filter(code=_s(d["code"]))
            if t_key is not None:
                st = same.filter(term=t_key).first()
                if st is None and same.filter(term_links__term=t_key).exists():
                    raise ValueError(f"student code {d['code']} is already in term {t_key} (shared ledger)")
            else:
                st = _find_student(same, d["code"])
            if st is not None and not scope.can_use_section(user, st.section_id):
                raise ValueError(f"student code {d['code']} is already used")      # never reveal other sections' students
            new = st is None
            if new:
                st = Student(code=_s(d["code"]), enrollment_date=date.today(), academic_year=cur, section=fallback)
            if _s(d.get("section")):
                sec = secs.get(_s(d["section"]).lower())
                if not sec or not scope.can_use_section(user, sec.pk):
                    raise ValueError(f"unknown section: {d['section']}")
                st.section = sec
            if st.section_id is None:
                raise ValueError("no section available for this user")
            st.full_name, st.grade = _s(d["full_name"]), g
            for f in ("gender", "guardian_name", "guardian_relation", "guardian_phone", "guardian_phone2",
                      "guardian_email", "address", "notes"):
                if _s(d.get(f)) != "":
                    setattr(st, f, _s(d[f]))
            for f in ("enrollment_date", "birth_date", "bus_start_date"):
                v = _date(d.get(f))
                if v:
                    setattr(st, f, v)
            for f in ("base_tuition", "discount", "bus_fee", "bus_discount"):
                v = _dec(d.get(f))
                if v is not None:
                    setattr(st, f, v)
            b = _bool(d.get("bus_enabled"))
            if b is not None:
                st.bus_enabled = b
            if _s(d.get("status")):
                if _s(d["status"]).lower() not in Student.Status.values:
                    raise ValueError(f"invalid status: {d['status']}")
                st.status = _s(d["status"]).lower()
            if _s(d.get("academic_year")):
                y = years.get(_s(d["academic_year"]).lower())
                if not y:
                    raise ValueError(f"unknown academic year: {d['academic_year']}")
                st.academic_year = y
            if _s(d.get("bus_number")) != "":
                st.bus_number = _s(d["bus_number"])
            if _s(d.get("term")) != "":          # term number inside the student's academic year
                try:
                    num = int(float(_s(d["term"])))
                except ValueError:
                    raise ValueError(f"invalid term: {d['term']}")
                from core.models import AcademicTerm
                t = AcademicTerm.objects.filter(year=st.academic_year, number=num).first() if st.academic_year else None
                if not t:
                    raise ValueError(f"unknown term {num} for the student's academic year")
                st.term = t
            elif new and not st.term_id:
                from core.models import AcademicTerm
                st.term = AcademicTerm.first_of(st.academic_year)
            if st.discount > st.base_tuition:
                raise ValueError("discount exceeds base tuition")
            if st.bus_enabled and st.bus_discount > st.bus_fee:
                raise ValueError("bus discount exceeds bus fee")
            if _s(d.get("ledger_mode")) in ("shared", "new", "fees", ""):
                st.ledger_mode = _s(d.get("ledger_mode")) if "ledger_mode" in d else st.ledger_mode
            if st.term_id and Student.objects.filter(code=st.code, term_id=st.term_id).exclude(pk=st.pk).exists():
                raise ValueError(f"student code {st.code} is already used in this term")
            st.save()
            r.created += new; r.updated += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_charges(ws, user=None):
    r = Result()
    cats = _index(FeeCategory.objects.filter(kind="fee", system_code=""), "name", "name_en")
    for n, d in _rows(ws):
        try:
            _need(d, "student_code", "category", "amount")
            st = _find_student(Student.objects.for_user(user) if user is not None else Student.objects.all(),
                               d["student_code"], d.get("student_year"), d.get("student_term"))
            cat = cats.get(_s(d["category"]).lower())
            if not st: raise ValueError(f"unknown student: {d['student_code']}")
            if not cat: raise ValueError(f"unknown extra-charge category: {d['category']}")
            _, new = StudentCharge.objects.get_or_create(student=st, category=cat, amount=_dec(d["amount"]),
                                                         date=_date(d.get("date"), date.today()), description=_s(d.get("description")))
            r.created += new; r.skipped += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_payments(ws, user=None):
    """Rows that share (book_number, receipt_no) become ONE payment with several allocations.
    Existing receipts are skipped, so re-importing the same file is safe."""
    r = Result()
    methods = _index(PaymentMethod.objects.all(), "name", "name_en")
    cats = _index(FeeCategory.objects.filter(kind="fee"), "name", "name_en")
    books = {b.book_number: b for b in ReceiptBook.objects.all()}
    boxes = _index(Cashbox.objects.all(), "name", "name_en")
    students = Student.objects.for_user(user) if user is not None else Student.objects.all()
    groups = {}
    for n, d in _rows(ws):
        try:
            _need(d, "student_code", "date", "method", "book_number", "receipt_no", "category", "amount")
            amt = _dec(d["amount"])
            if amt <= 0: raise ValueError("amount must be positive")
            st = _find_student(students, d["student_code"], d.get("student_year"), d.get("student_term"))
            m, c, b = methods.get(_s(d["method"]).lower()), cats.get(_s(d["category"]).lower()), books.get(_s(d["book_number"]))
            box = boxes.get(_s(d.get("cashbox")).lower()) if _s(d.get("cashbox")) else None
            if _s(d.get("cashbox")) and not box: raise ValueError(f"unknown cashbox: {d['cashbox']}")
            if not st: raise ValueError(f"unknown student: {d['student_code']}")
            if not m: raise ValueError(f"unknown payment method: {d['method']}")
            if not c: raise ValueError(f"unknown category: {d['category']}")
            if not b: raise ValueError(f"unknown receipt book: {d['book_number']} (register it first)")
            no = int(d["receipt_no"])
            if not b.start_no <= no <= b.end_no: raise ValueError(f"receipt {no} is outside book {b.book_number} range")
            head = (st.pk, _date(d["date"]), m.pk)
            g = groups.setdefault((b.pk, no), {"head": head, "st": st, "m": m, "b": b, "no": no, "date": head[1],
                                               "ref": _s(d.get("reference")), "notes": _s(d.get("notes")), "lines": [], "row": n,
                                               "box": box, "void": _bool(d.get("is_void"), False), "void_reason": _s(d.get("void_reason"))})
            if g["head"] != head:
                raise ValueError("rows of the same receipt must have the same student, date and method")
            g["lines"].append((c, amt))
        except Exception as e:
            r.err(ws.title, n, str(e))
    for g in groups.values():
        if Payment.objects.filter(receipt_book=g["b"], receipt_no=g["no"]).exists():
            r.skipped += 1; continue
        p = Payment.objects.create(student=g["st"], date=g["date"], method=g["m"], receipt_book=g["b"], cashbox=g["box"],
                                   receipt_no=g["no"], reference=g["ref"], notes=g["notes"], created_by=user,
                                   is_void=g["void"], void_reason=g["void_reason"] if g["void"] else "")
        PaymentAllocation.objects.bulk_create([PaymentAllocation(payment=p, category=c, amount=a) for c, a in g["lines"]])
        r.created += 1
    return r


def imp_expense_items(ws, user=None):
    r = Result()
    cats = _index(FeeCategory.objects.filter(kind="expense"), "name", "name_en")
    for n, d in _rows(ws):
        try:
            _need(d, "category", "name")
            cat = cats.get(_s(d["category"]).lower())
            if not cat: raise ValueError(f"unknown expense category: {d['category']}")
            obj = ExpenseItem.objects.filter(category=cat, name=_s(d["name"])).first()
            new = obj is None
            obj = obj or ExpenseItem(category=cat, name=_s(d["name"]))
            if _s(d.get("name_en")): obj.name_en = _s(d["name_en"])
            obj.is_active = _bool(d.get("is_active"), True)
            obj.save(); r.created += new; r.updated += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_cashiers(ws, user=None):
    from django.contrib.auth.models import User
    r = Result()
    for n, d in _rows(ws):
        try:
            _need(d, "name")
            obj = Cashier.objects.filter(name=_s(d["name"])).first()
            new = obj is None
            obj = obj or Cashier(name=_s(d["name"]))
            if _s(d.get("username")):
                u = User.objects.filter(username=_s(d["username"])).first()
                if not u: raise ValueError(f"unknown user: {d['username']}")
                obj.user = u
            ob = _dec(d.get("opening_balance"))
            if ob is not None: obj.opening_balance = ob
            obj.is_active = _bool(d.get("is_active"), True)
            obj.save(); r.created += new; r.updated += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_expenses(ws, user=None):
    """Existing numbers are skipped (safe to re-import). Cashbox: the cashbox column, else the legacy rule
    (cashier's till for cash, the payment method's box for non-cash)."""
    r = Result()
    cats = _index(FeeCategory.objects.filter(kind="expense"), "name", "name_en")
    revs = _index(FeeCategory.objects.exclude(kind="expense"), "name", "name_en")
    methods = _index(PaymentMethod.objects.all(), "name", "name_en")
    cashiers = _index(Cashier.objects.all(), "name")
    boxes = _index(Cashbox.objects.all(), "name", "name_en")
    secs = _section_index()
    for n, d in _rows(ws):
        try:
            _need(d, "date", "category", "amount")
            if _s(d.get("number")) and Expense.objects.filter(number=_s(d["number"])).exists():
                r.skipped += 1; continue
            cat = cats.get(_s(d["category"]).lower())
            if not cat: raise ValueError(f"unknown expense category: {d['category']}")
            item = None
            if _s(d.get("item")):
                item = ExpenseItem.objects.filter(category=cat, name=_s(d["item"])).first() or \
                       ExpenseItem.objects.filter(category=cat, name_en__iexact=_s(d["item"])).first()
                if not item: raise ValueError(f"unknown expense item: {d['item']}")
            m = methods.get(_s(d.get("method")).lower()) if _s(d.get("method")) else None
            if _s(d.get("method")) and not m: raise ValueError(f"unknown payment method: {d['method']}")
            cashier = cashiers.get(_s(d.get("cashier")).lower()) if _s(d.get("cashier")) else None
            if _s(d.get("cashier")) and not cashier: raise ValueError(f"unknown cashier: {d['cashier']}")
            box = boxes.get(_s(d.get("cashbox")).lower()) if _s(d.get("cashbox")) else None
            if _s(d.get("cashbox")) and not box: raise ValueError(f"unknown cashbox: {d['cashbox']}")
            if box is None:
                box = (Cashbox.objects.filter(cashier=cashier).first() if cashier else None) or \
                      (Cashbox.objects.filter(method=m).first() if m and not m.is_cash else None)
            if m and m.is_cash and not cashier and not box: raise ValueError("cash expense needs a cashier or a cashbox")
            sec = None
            if _s(d.get("section")):
                sec = secs.get(_s(d["section"]).lower())
                if not sec or not scope.can_use_section(user, sec.pk): raise ValueError(f"unknown section: {d['section']}")
            rev = None
            if _s(d.get("revenue_item")):
                rev = revs.get(_s(d["revenue_item"]).lower())
                if not rev: raise ValueError(f"unknown revenue item: {d['revenue_item']}")
            amt = _dec(d["amount"])
            if amt is None or amt <= 0: raise ValueError("amount must be positive")
            e = Expense(date=_date(d["date"]), category=cat, item=item, amount=amt, method=m, cashier=cashier, cashbox=box,
                        description=_s(d.get("description")), section=sec, revenue_item=rev,
                        vat_amount=_dec(d.get("vat_amount"), Decimal("0")), created_by=user, number=_s(d.get("number")) or None)
            if not _s(d.get("number")) and Expense.objects.filter(date=e.date, category=cat, item=item, amount=amt, description=e.description,
                                                                   cashbox=box).exists():
                r.skipped += 1; continue
            e.save(); r.created += 1
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_transfers(ws, user=None):
    """Legacy 'Transfers' sheet (cashier to cashier) from older exports: becomes a confirmed cashbox transfer between the tills."""
    r = Result()
    cashiers = _index(Cashier.objects.all(), "name")
    for n, d in _rows(ws):
        try:
            _need(d, "date", "from_cashier", "to_cashier", "amount")
            a, b = cashiers.get(_s(d["from_cashier"]).lower()), cashiers.get(_s(d["to_cashier"]).lower())
            if not a or not b: raise ValueError("unknown cashier")
            if a == b: raise ValueError("from and to cashier are the same")
            fa, fb = Cashbox.objects.filter(cashier=a).first(), Cashbox.objects.filter(cashier=b).first()
            if not fa or not fb: raise ValueError("cashier has no cashbox")
            amt = _dec(d["amount"])
            if amt <= 0: raise ValueError("amount must be positive")
            _, new = CashboxTransfer.objects.get_or_create(date=_date(d["date"]), from_box=fa, to_box=fb, amount=amt, note=_s(d.get("note")),
                                                           defaults={"created_by": user, "status": CashboxTransfer.Status.CONFIRMED})
            r.created += new; r.skipped += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_box_transfers(ws, user=None):
    r = Result()
    boxes = _index(Cashbox.objects.all(), "name", "name_en")
    for n, d in _rows(ws):
        try:
            _need(d, "date", "from_box", "to_box", "amount")
            if _s(d.get("number")) and CashboxTransfer.objects.filter(number=_s(d["number"])).exists():
                r.skipped += 1; continue
            a, b = boxes.get(_s(d["from_box"]).lower()), boxes.get(_s(d["to_box"]).lower())
            if not a or not b: raise ValueError("unknown cashbox")
            if a == b: raise ValueError("from and to cashbox are the same")
            amt = _dec(d["amount"])
            if amt is None or amt <= 0: raise ValueError("amount must be positive")
            st = _s(d.get("status")).lower() or CashboxTransfer.Status.CONFIRMED
            if st not in CashboxTransfer.Status.values: raise ValueError(f"invalid status: {d['status']}")
            CashboxTransfer.objects.create(number=_s(d.get("number")), date=_date(d["date"]), from_box=a, to_box=b, amount=amt, status=st,
                                           reference=_s(d.get("reference")), note=_s(d.get("note")), created_by=user)
            r.created += 1
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_cash_counts(ws, user=None):
    r = Result()
    boxes = _index(Cashbox.objects.all(), "name", "name_en")
    for n, d in _rows(ws):
        try:
            _need(d, "cashbox", "date", "expected", "counted")
            box = boxes.get(_s(d["cashbox"]).lower())
            if not box: raise ValueError(f"unknown cashbox: {d['cashbox']}")
            dt = _date(d["date"])
            if CashCount.objects.filter(cashbox=box, date=dt).exists():
                r.skipped += 1; continue
            exp, cnt = _dec(d["expected"]), _dec(d["counted"])
            st = _s(d.get("status")).lower() or CashCount.Status.CLOSED
            if st not in CashCount.Status.values: raise ValueError(f"invalid status: {d['status']}")
            CashCount.objects.create(cashbox=box, date=dt, expected=exp, counted=cnt, difference=_dec(d.get("difference"), cnt - exp),
                                     reason=_s(d.get("reason")), status=st, adjustment_posted=_bool(d.get("adjustment_posted"), False), closed_by=user)
            r.created += 1
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_advances(ws, user=None):
    from django.contrib.auth.models import User
    r = Result()
    cashiers = _index(Cashier.objects.all(), "name")
    boxes = _index(Cashbox.objects.all(), "name", "name_en")
    for n, d in _rows(ws):
        try:
            _need(d, "reference", "date", "custodian", "amount")
            c = cashiers.get(_s(d.get("cashier")).lower()) if _s(d.get("cashier")) else None
            u = User.objects.filter(username=_s(d["custodian"])).first()
            box = boxes.get(_s(d.get("cashbox")).lower()) if _s(d.get("cashbox")) else None
            if _s(d.get("cashier")) and not c: raise ValueError(f"unknown cashier: {d['cashier']}")
            if _s(d.get("cashbox")) and not box: raise ValueError(f"unknown cashbox: {d['cashbox']}")
            box = box or (Cashbox.objects.filter(cashier=c).first() if c else None)
            if not box: raise ValueError("advance needs a cashbox or a cashier")
            if not u: raise ValueError(f"unknown user: {d['custodian']}")
            if Advance.objects.filter(reference=_s(d["reference"])).exists():
                r.skipped += 1; continue
            Advance.objects.create(reference=_s(d["reference"]), date=_date(d["date"]), cashier=c, cashbox=box, custodian=u,
                                   amount=_dec(d["amount"]), purpose=_s(d.get("purpose")), created_by=user)
            r.created += 1
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_settlements(ws, user=None):
    r = Result()
    for n, d in _rows(ws):
        try:
            _need(d, "advance", "date")
            a = Advance.objects.filter(reference=_s(d["advance"])).first()
            if not a: raise ValueError(f"unknown advance: {d['advance']}")
            _, new = AdvanceSettlement.objects.get_or_create(advance=a, date=_date(d["date"]), returned_amount=_dec(d.get("returned_amount"), Decimal("0")),
                                                             note=_s(d.get("note")), defaults={"created_by": user})
            r.created += new; r.skipped += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_settlement_lines(ws, user=None):
    r = Result()
    cash_m = PaymentMethod.objects.filter(is_cash=True).first()
    for n, d in _rows(ws):
        try:
            _need(d, "advance", "settlement_date", "category", "amount")
            a = Advance.objects.filter(reference=_s(d["advance"])).first()
            st = a and AdvanceSettlement.objects.filter(advance=a, date=_date(d["settlement_date"])).first()
            cat = FeeCategory.objects.filter(kind="expense", name=_s(d["category"])).first()
            if not st: raise ValueError("matching settlement not found")
            if not cat: raise ValueError(f"unknown expense category: {d['category']}")
            item = ExpenseItem.objects.filter(category=cat, name=_s(d["item"])).first() if _s(d.get("item")) else None
            _, new = Expense.objects.get_or_create(advance=a, settlement=st, date=st.date, category=cat, item=item,
                                                   amount=_dec(d["amount"]), description=_s(d.get("description")),
                                                   defaults={"method": cash_m, "created_by": user})
            r.created += new; r.skipped += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


FULL_ORDER = [("School", imp_school), ("Years", imp_years), ("Sections", imp_sections), ("Grades", imp_grades),
              ("FeeSchedules", imp_fee_schedules), ("Methods", imp_methods),
              ("Categories", imp_categories), ("ExpenseItems", imp_expense_items), ("RevenueLinks", imp_revenue_links),
              ("Cashiers", imp_cashiers), ("Cashboxes", imp_cashboxes),
              ("ReceiptBooks", imp_books), ("Students", imp_students), ("StudentTermLinks", imp_term_links), ("Charges", imp_charges),
              ("Payments", imp_payments), ("Expenses", imp_expenses), ("Transfers", imp_transfers), ("CashboxTransfers", imp_box_transfers),
              ("Advances", imp_advances), ("Settlements", imp_settlements), ("SettlementLines", imp_settlement_lines),
              ("CashCounts", imp_cash_counts)]


def run_import(fileobj, kind, user):
    """All-or-nothing: any row error rolls back the whole file. Returns Result."""
    res = Result()
    try:
        wb = load_workbook(fileobj, data_only=True)
    except Exception:
        res.err("-", 0, "Not a valid .xlsx file")
        return res
    with transaction.atomic():
        if kind == "full":
            found = [(n, f) for n, f in FULL_ORDER if n in wb.sheetnames]
            if not found:
                res.err("-", 0, "No known sheets found. Use a file created by Full export.")
        else:
            name, fn = {"students": ("Students", imp_students), "payments": ("Payments", imp_payments)}[kind]
            if name not in wb.sheetnames:
                res.err("-", 0, f"Sheet '{name}' not found")
            found = [(name, fn)]
        for name, fn in (found if not res.errors else []):
            res.add(fn(wb[name], user))
        if res.errors:
            transaction.set_rollback(True)
    return res
