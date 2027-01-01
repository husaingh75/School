"""Excel helpers: styled workbooks, templates, bulk import, full export / import.
<<<<<<< HEAD
Header cells (row 1) are fixed English keys so files stay machine-readable in any UI language.
In the full export, "-" in a term / academic year / cashbox column means "none" (an empty cell means "automatic")."""
import json
=======
Header cells (row 1) are fixed English keys so files stay machine-readable in any UI language."""
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.db import transaction
<<<<<<< HEAD
from django.db.models import Q
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
from core.numbers import parse_decimal
from django.http import HttpResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
<<<<<<< HEAD
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
from openpyxl.utils import get_column_letter

from core import scope
from core.models import (SchoolSettings, AcademicYear, GradeLevel, PaymentMethod, FeeCategory, ExpenseItem, Cashier,
<<<<<<< HEAD
                         AcademicTerm, Section, FeeSchedule, Cashbox)
=======
                         Section, FeeSchedule, Cashbox)
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
from students.models import Student, StudentTermLink
from finance.models import (ReceiptBook, Payment, PaymentAllocation, StudentCharge, Expense, CashierTransfer,
                            Advance, AdvanceSettlement, CashboxTransfer, CashCount)

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

STUDENT_COLS = ["code", "full_name", "grade", "enrollment_date", "gender", "birth_date", "guardian_name",
                "guardian_relation", "guardian_phone", "guardian_phone2", "guardian_email", "address",
<<<<<<< HEAD
                "base_tuition", "discount", "bus_enabled", "bus_fee", "bus_start_date", "status", "academic_year", "notes", "bus_number", "term", "bus_discount", "ledger_mode", "section", "admission_date"]
=======
                "base_tuition", "discount", "bus_enabled", "bus_fee", "bus_start_date", "status", "academic_year", "notes", "bus_number", "term", "bus_discount", "ledger_mode", "section"]
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
# student_year / student_term pick the term ledger when a student number has several (optional otherwise)
PAYMENT_COLS = ["student_code", "date", "method", "book_number", "receipt_no", "category", "amount", "reference", "notes",
                "cashbox", "is_void", "void_reason", "student_year", "student_term"]
CHARGE_COLS = ["student_code", "category", "amount", "date", "description", "student_year", "student_term"]
STUDENT_EXAMPLE = ["S100", "Ahmed Ali", "Grade 1", "2026-09-01", "M", "2019-05-12", "Ali Hassan", "Father", "01000000000",
<<<<<<< HEAD
                   "", "", "Cairo", 12000, 1000, "yes", 2500, "2026-09-01", "active", "", "", "B1", 1, 0, "", "AR", "2026-08-15"]
PAYMENT_EXAMPLE = ["S100", "2026-09-10", "Cash", "1", 1, "Tuition", 5000, "", "", "", "", ""]
EXPENSE_COLS = ["number", "date", "category", "item", "amount", "method", "cashier", "description", "cashbox", "section",
                "revenue_item", "vat_amount"]
NONE = "-"
# columns that only the full export writes (the blank import templates stay short)
STUDENT_EXTRA = ["rolled_from_code", "rolled_from_year", "rolled_from_term"]
PAYMENT_EXTRA = ["receipt_term_year", "receipt_term", "voided_by", "voided_at", "created_by"]
=======
                   "", "", "Cairo", 12000, 1000, "yes", 2500, "2026-09-01", "active", "", "", "B1", 1, 0, "", "AR"]
PAYMENT_EXAMPLE = ["S100", "2026-09-10", "Cash", "1", 1, "Tuition", 5000, "", "", "", "", ""]
EXPENSE_COLS = ["number", "date", "category", "item", "amount", "method", "cashier", "description", "cashbox", "section",
                "revenue_item", "vat_amount"]
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39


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
<<<<<<< HEAD
    if isinstance(v, str):          # control characters typed or pasted into a field would abort the whole export
        return ILLEGAL_CHARACTERS_RE.sub("", v)
    return v


def _as_text(cell):
    """Text starting with "=" stays text: never a formula in Excel, and not lost when the file is read back."""
    if isinstance(cell.value, str) and cell.value.startswith("="):
        cell.data_type = "s"


=======
    return v


>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
            _as_text(c)
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
            _as_text(ws.cell(j, i, _cell(v)))
=======
            ws.cell(j, i, v)
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    _style(ws)


def template_wb(kind):
    wb = new_wb()
    cols, example = (STUDENT_COLS, STUDENT_EXAMPLE) if kind == "students" else (PAYMENT_COLS, PAYMENT_EXAMPLE)
    sheet(wb, "Students" if kind == "students" else "Payments", cols, [])
    sheet(wb, "Example", cols, [example])
    _lists_sheet(wb)
    return wb


# ----------------------------------------------------------- full export
<<<<<<< HEAD
def _settings_fields():
    return [f for f in SchoolSettings._meta.concrete_fields if not f.primary_key]


def _setting_cell(s, f):
    v = getattr(s, f.name)
    kind = f.get_internal_type()
    if kind == "JSONField":
        return json.dumps(v or ([] if f.name == "report_font_rules" else {}))
    if kind == "BooleanField":
        return _yn(v)
    return "" if v is None else v


def _iso(v):
    return v.isoformat() if v else ""


def _uname(u):
    return u.username if u else ""


def export_all(user=None):
    """Everything (user=None or a user with all sections). A user limited to some sections gets only their students,
    receivables and expenses and the cash movements of the cashboxes they can see; other boxes appear by name only."""
    ids = scope.allowed_ids(user) if user is not None else None
    students = Student.objects.all()
    links = StudentTermLink.objects.all()
    charges = StudentCharge.objects.all()
    payments = Payment.objects.all()
    expenses = Expense.objects.all()
    schedules = FeeSchedule.objects.all()
    advances = Advance.objects.all()
    transfers = CashboxTransfer.objects.all()
    counts = CashCount.objects.all()
    visible = None
    if ids is not None:
        visible = set(scope.cashboxes_for(user).values_list("pk", flat=True))
        students = students.for_user(user)
        links = links.filter(student__in=students)
        charges = charges.for_user(user)
        payments = payments.for_user(user)
        expenses = expenses.for_user(user)
        schedules = schedules.filter(section_id__in=ids)
        advances = advances.filter(cashbox_id__in=visible)
        transfers = transfers.filter(Q(from_box_id__in=visible) | Q(to_box_id__in=visible))
        counts = counts.filter(cashbox_id__in=visible)
    student_ids = None if ids is None else set(students.values_list("pk", flat=True))

    def sees(box_id):
        return visible is None or box_id in visible

    wb = new_wb()
    s = SchoolSettings.load()
    fields = _settings_fields()
    sheet(wb, "School", [f.name for f in fields], [[_setting_cell(s, f) for f in fields]])
    sheet(wb, "Years", ["name", "start_date", "end_date", "is_current"],
          [[y.name, y.start_date, y.end_date, _yn(y.is_current)] for y in AcademicYear.objects.all()])
    sheet(wb, "Terms", ["year", "number", "name", "is_current"],
          [[t.year.name, t.number, t.name, _yn(t.is_current)]
           for t in AcademicTerm.objects.select_related("year").order_by("year__start_date", "number")])
=======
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
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    sheet(wb, "Sections", ["code", "name", "name_en", "sort_order", "is_active", "is_default"],
          [[x.code, x.name, x.name_en, x.sort_order, _yn(x.is_active), _yn(x.is_default)] for x in Section.objects.all()])
    sheet(wb, "Grades", ["name", "name_en", "sort_order", "default_tuition", "is_active"],
          [[g.name, g.name_en, g.sort_order, g.default_tuition, _yn(g.is_active)] for g in GradeLevel.objects.all()])
<<<<<<< HEAD

    def method_opening(m):
        box = getattr(m, "cashbox", None)
        return m.opening_balance if visible is None or (box and box.pk in visible) else ""
    sheet(wb, "Methods", ["name", "name_en", "is_cash", "opening_balance", "is_active"],
          [[m.name, m.name_en, _yn(m.is_cash), method_opening(m), _yn(m.is_active)]
           for m in PaymentMethod.objects.select_related("cashbox")])
    sheet(wb, "FeeSchedules", ["section", "grade", "tuition", "bus_fee"],
          [[f.section.code, f.grade.name, f.tuition, f.bus_fee] for f in schedules.select_related("section", "grade")])
=======
    sheet(wb, "Methods", ["name", "name_en", "is_cash", "opening_balance", "is_active"],
          [[m.name, m.name_en, _yn(m.is_cash), m.opening_balance, _yn(m.is_active)] for m in PaymentMethod.objects.all()])
    sheet(wb, "FeeSchedules", ["section", "grade", "tuition", "bus_fee"],
          [[f.section.code, f.grade.name, f.tuition, f.bus_fee] for f in FeeSchedule.objects.select_related("section", "grade")])
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    sheet(wb, "Categories", ["kind", "system_code", "name", "name_en", "default_amount", "is_active", "monthly_budget"],
          [[c.kind, c.system_code, c.name, c.name_en, c.default_amount, _yn(c.is_active), c.monthly_budget] for c in FeeCategory.objects.all()])
    sheet(wb, "ExpenseItems", ["category", "name", "name_en", "is_active"],
          [[i.category.name, i.name, i.name_en, _yn(i.is_active)] for i in ExpenseItem.objects.select_related("category")])
<<<<<<< HEAD

    def cashier_row(c):
        box = getattr(c, "cashbox", None)
        mine = visible is None or (box and box.pk in visible)
        return [c.name, _uname(c.user) if mine else "", c.opening_balance if mine else "", _yn(c.is_active)]
    sheet(wb, "Cashiers", ["name", "username", "opening_balance", "is_active"],
          [cashier_row(c) for c in Cashier.objects.select_related("user", "cashbox")])

    used = None                      # hidden boxes that exported rows refer to
    if visible is not None:
        used = set(payments.values_list("cashbox_id", flat=True)) | set(expenses.values_list("cashbox_id", flat=True))
        used |= {x for pair in transfers.values_list("from_box_id", "to_box_id") for x in pair}
    boxes = []
    for b in Cashbox.objects.select_related("cashier", "method", "section").prefetch_related("users"):
        if not sees(b.pk) and b.pk not in used:
            continue
        boxes.append([b.name, b.name_en, b.kind, b.opening_balance if sees(b.pk) else "",
                      ",".join(u.username for u in b.users.all()) if sees(b.pk) else "", b.cashier.name if b.cashier else "",
                      b.method.name if b.method else "", b.section.code if b.section else "", b.sort_order, _yn(b.is_active)])
    sheet(wb, "Cashboxes", ["name", "name_en", "kind", "opening_balance", "users", "cashier", "method", "section", "sort_order", "is_active"], boxes)
    rlinks = [["category", c.name, "", r.name] for c in FeeCategory.objects.filter(kind="expense").prefetch_related("linked_revenue") for r in c.linked_revenue.all()]
    rlinks += [["item", i.category.name, i.name, r.name] for i in ExpenseItem.objects.select_related("category").prefetch_related("revenue_items") for r in i.revenue_items.all()]
    sheet(wb, "RevenueLinks", ["link", "expense_category", "expense_item", "revenue_item"], rlinks)
    sheet(wb, "ReceiptBooks", ["book_number", "start_no", "end_no", "collector", "is_active"],
          [[b.book_number, b.start_no, b.end_no, _uname(b.collector), _yn(b.is_active)]
           for b in ReceiptBook.objects.select_related("collector")])

    def origin(st):
        src = st.rolled_from
        if src is None or (student_ids is not None and src.pk not in student_ids):
            return ["", "", ""]
        return [src.code, *_ledger_key(src)]
    sheet(wb, "Students", STUDENT_COLS + STUDENT_EXTRA, [
        [s.code, s.full_name, s.grade.name, s.enrollment_date, s.gender, s.birth_date, s.guardian_name, s.guardian_relation,
         s.guardian_phone, s.guardian_phone2, s.guardian_email, s.address, s.base_tuition, s.discount, _yn(s.bus_enabled),
         s.bus_fee, s.bus_start_date, s.status, s.academic_year.name if s.academic_year else NONE, s.notes,
         s.bus_number, s.term.number if s.term else NONE, s.bus_discount, s.ledger_mode, s.section.code, s.admission_date, *origin(s)]
        for s in students.select_related("grade", "academic_year", "term", "section", "rolled_from__term__year",
                                         "rolled_from__academic_year").order_by("id")])
    sheet(wb, "StudentTermLinks", ["student_code", "student_year", "student_term", "linked_year", "linked_term"],
          [[l.student.code, *_ledger_key(l.student), l.term.year.name, l.term.number]
           for l in links.select_related("student__term__year", "student__academic_year", "term__year")])
    sheet(wb, "Charges", CHARGE_COLS,
          [[c.student.code, c.category.name, c.amount, c.date, c.description, *_ledger_key(c.student)]
           for c in charges.select_related("student__term__year", "student__academic_year", "category").order_by("id")])
    rows = []
    for p in (payments.select_related("student__term__year", "student__academic_year", "method", "receipt_book", "cashbox",
                                      "term__year", "voided_by", "created_by")
              .prefetch_related("allocations__category").order_by("date", "id")):
        for a in p.allocations.all():
            rows.append([p.student.code, p.date, p.method.name, p.receipt_book.book_number, p.receipt_no,
                         a.category.name, a.amount, p.reference, p.notes, p.cashbox.name if p.cashbox else NONE, _yn(p.is_void), p.void_reason,
                         *_ledger_key(p.student), p.term.year.name if p.term else "", p.term.number if p.term else NONE,
                         _uname(p.voided_by), _iso(p.voided_at), _uname(p.created_by)])
    sheet(wb, "Payments", PAYMENT_COLS + PAYMENT_EXTRA, rows)
    related = ("category", "item", "method", "cashier", "cashbox", "section", "revenue_item", "created_by")

    def names(e):
        return [e.method.name if e.method else "", e.cashbox.name if e.cashbox else NONE, e.section.code if e.section else "",
                e.revenue_item.name if e.revenue_item else "", e.vat_amount, _uname(e.created_by)]
    sheet(wb, "Expenses", EXPENSE_COLS + ["created_by"],
          [[e.number, e.date, e.category.name, e.item.name if e.item else "", e.amount, e.method.name if e.method else "",
            e.cashier.name if e.cashier else "", e.description, e.cashbox.name if e.cashbox else NONE, e.section.code if e.section else "",
            e.revenue_item.name if e.revenue_item else "", e.vat_amount, _uname(e.created_by)]
           for e in expenses.filter(settlement=None).select_related(*related).order_by("date", "id")])
    sheet(wb, "CashboxTransfers", ["number", "date", "from_box", "to_box", "amount", "status", "reference", "note",
                                   "created_by", "decided_by", "decided_at", "decision_note"],
          [[t.number, t.date, t.from_box.name, t.to_box.name, t.amount, t.status, t.reference, t.note,
            _uname(t.created_by), _uname(t.decided_by), _iso(t.decided_at), t.decision_note]
           for t in transfers.select_related("from_box", "to_box", "created_by", "decided_by").order_by("date", "id")])
    sheet(wb, "Advances", ["reference", "date", "cashier", "custodian", "amount", "purpose", "cashbox", "created_by"],
          [[a.reference, a.date, a.cashier.name if a.cashier else "", a.custodian.username, a.amount, a.purpose,
            a.cashbox.name if a.cashbox else "", _uname(a.created_by)]
           for a in advances.select_related("cashier", "custodian", "cashbox", "created_by").order_by("date", "id")])
    sheet(wb, "Settlements", ["advance", "date", "returned_amount", "note", "settlement_ref", "created_by"],
          [[st.advance.reference, st.date, st.returned_amount, st.note, st.pk, _uname(st.created_by)]
           for st in AdvanceSettlement.objects.filter(advance__in=advances).select_related("advance", "created_by").order_by("id")])
    sheet(wb, "SettlementLines", ["advance", "settlement_date", "category", "item", "amount", "description", "settlement_ref",
                                  "number", "method", "cashbox", "section", "revenue_item", "vat_amount", "created_by"],
          [[e.advance.reference, e.settlement.date, e.category.name, e.item.name if e.item else "", e.amount, e.description,
            e.settlement_id, e.number, *names(e)]
           for e in expenses.exclude(settlement=None).filter(advance__in=advances)
                            .select_related("advance", "settlement", *related).order_by("id")])
    sheet(wb, "CashCounts", ["cashbox", "date", "expected", "counted", "difference", "reason", "status", "adjustment_posted",
                             "denominations", "history", "closed_by", "closed_at", "reopened_by", "reopened_at", "reopen_reason"],
          [[c.cashbox.name, c.date, c.expected, c.counted, c.difference, c.reason, c.status, _yn(c.adjustment_posted),
            json.dumps(c.denominations or {}), json.dumps(c.history or []), _uname(c.closed_by), _iso(c.closed_at),
            _uname(c.reopened_by), _iso(c.reopened_at), c.reopen_reason]
           for c in counts.select_related("cashbox", "closed_by", "reopened_by").order_by("date", "id")])
=======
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
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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


<<<<<<< HEAD
def _user(name, default=None):
    from django.contrib.auth.models import User
    return (User.objects.filter(username=_s(name)).first() if _s(name) else None) or default


def _when(v):
    if v in (None, ""):
        return None
    try:
        return v if isinstance(v, datetime) else datetime.fromisoformat(_s(v))
    except ValueError:
        raise ValueError(f"invalid date and time: {v}")


class _Seen:
    """Sheets without an id may legitimately repeat a row (two identical charges). The n-th copy in the file is new
    only when the database holds fewer than n such records, so importing the same file again adds nothing."""

    def __init__(self):
        self.n = {}

    def existing(self, key, qs):
        """-> the record this row already is, or None when it has to be created."""
        i = self.n[key] = self.n.get(key, 0) + 1
        found = list(qs.order_by("pk")[:i])
        return found[i - 1] if len(found) == i else None


# --- importers: each takes a worksheet, returns Result; they never commit on their own
def imp_school(ws, user=None):
    from .forms import CASH_CONTROL_FIELDS
    from .models import CustomFont
    r = Result()
    may_control = user is None or user.has_perm("core.change_schoolsettings")
    for n, d in _rows(ws):
        s = SchoolSettings.load()
        for f in _settings_fields():
            if f.name not in d or (f.name in CASH_CONTROL_FIELDS and not may_control):
                continue
            raw, kind = d[f.name], f.get_internal_type()
            try:
                if kind == "DateField":
                    value = _date(raw)
                elif raw is None or _s(raw) == "":
                    continue
                elif kind == "JSONField":
                    value = json.loads(_s(raw))
                    if not isinstance(value, list if f.name == "report_font_rules" else dict):
                        raise ValueError("wrong type")
                elif kind == "BooleanField":
                    value = _bool(raw)
                elif "Integer" in kind:
                    value = int(float(_s(raw)))
                else:
                    value = _s(raw)
                    if f.name in ("system_font", "report_font") and value.startswith("cf") and \
                            not CustomFont.objects.filter(pk=value[2:] or 0).exists():
                        continue            # uploaded fonts travel with Backup & restore only
                if kind not in ("JSONField", "DateField", "BooleanField"):
                    value = f.clean(value, s)
                setattr(s, f.name, value)
            except Exception:
                r.err(ws.title, n, f"invalid {f.name}")
=======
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
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        s.save(); r.updated += 1
    return r


<<<<<<< HEAD
def imp_terms(ws, user=None):
    from core.models import AcademicTerm
    r = Result()
    current = None
    for n, d in _rows(ws):
        try:
            _need(d, "year", "number")
            y = AcademicYear.objects.filter(name=_s(d["year"])).first()
            if not y:
                raise ValueError(f"unknown academic year: {d['year']}")
            t = AcademicTerm.objects.filter(year=y, number=int(float(_s(d["number"])))).first()
            new = t is None
            t = t or AcademicTerm(year=y, number=int(float(_s(d["number"]))))
            t.name = _s(d.get("name"))
            t.is_current = False
            t.save()
            if _bool(d.get("is_current"), False):
                current = t
            r.created += new; r.updated += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    if current:
        current.is_current = True
        current.save()
    return r


=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
                model.objects.create(**{**vals, **key}); r.created += 1
=======
                model.objects.create(**key, **vals); r.created += 1
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
        if _s(d.get("system_code")):
            return {"system_code": _s(d["system_code"])}
        key = {"name": _s(d["name"]), "system_code": ""}
        if _s(d.get("kind")):          # a fee and an expense category may share a name
            key["kind"] = _s(d["kind"]).lower()
        return key
=======
        return {"system_code": _s(d["system_code"])} if _s(d.get("system_code")) else {"name": _s(d["name"]), "system_code": ""}
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
    return [y.name if y else "", st.term.number if st.term_id else NONE]
=======
    return [y.name if y else "", st.term.number if st.term_id else ""]
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39


def _term_of(year_name, term_no, years=None):
    from core.models import AcademicTerm
<<<<<<< HEAD
    if _s(year_name) == "" or _s(term_no) in ("", NONE):
=======
    if _s(year_name) == "" or _s(term_no) == "":
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
    if _s(term_no) == NONE and len(rows) > 1:
        rows = [r for r in rows if r.term_id is None] or rows
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
    origins = []
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    for n, d in _rows(ws):
        try:
            _need(d, "code", "full_name", "grade")
            g = grades.get(_s(d["grade"]).lower())
            if not g:
                raise ValueError(f"unknown grade: {d['grade']}")
            # the ledger: (code, year, term) when the year and term are given, else the only row with this code
<<<<<<< HEAD
            no_year, no_term = _s(d.get("academic_year")) == NONE, _s(d.get("term")) == NONE
            t_key = (_term_of(d.get("academic_year"), d.get("term"), years)
                     if _s(d.get("academic_year")) not in ("", NONE) and _s(d.get("term")) not in ("", NONE) else None)
            same = Student.objects.filter(code=_s(d["code"]))
            if no_term:
                st = same.filter(term=None).first()
            elif t_key is not None:
=======
            t_key = _term_of(d.get("academic_year"), d.get("term"), years) if _s(d.get("academic_year")) and _s(d.get("term")) else None
            same = Student.objects.filter(code=_s(d["code"]))
            if t_key is not None:
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
            for f in ("enrollment_date", "admission_date", "birth_date", "bus_start_date"):
=======
            for f in ("enrollment_date", "birth_date", "bus_start_date"):
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
            if no_year:
                st.academic_year = None
            elif _s(d.get("academic_year")):
=======
            if _s(d.get("academic_year")):
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
                y = years.get(_s(d["academic_year"]).lower())
                if not y:
                    raise ValueError(f"unknown academic year: {d['academic_year']}")
                st.academic_year = y
            if _s(d.get("bus_number")) != "":
                st.bus_number = _s(d["bus_number"])
<<<<<<< HEAD
            if no_term:
                st.term = None
            elif _s(d.get("term")) != "":          # term number inside the student's academic year
=======
            if _s(d.get("term")) != "":          # term number inside the student's academic year
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
            if new and _date(d.get("admission_date")) and not _date(d.get("enrollment_date")):
                yr = st.academic_year or cur
                st.enrollment_date = Student.default_dates(st.admission_date, yr.start_date if yr else None)[1]
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
            if st.discount > st.base_tuition:
                raise ValueError("discount exceeds base tuition")
            if st.bus_enabled and st.bus_discount > st.bus_fee:
                raise ValueError("bus discount exceeds bus fee")
            if _s(d.get("ledger_mode")) in ("shared", "new", "fees", ""):
                st.ledger_mode = _s(d.get("ledger_mode")) if "ledger_mode" in d else st.ledger_mode
            if st.term_id and Student.objects.filter(code=st.code, term_id=st.term_id).exclude(pk=st.pk).exists():
                raise ValueError(f"student code {st.code} is already used in this term")
            st.save()
<<<<<<< HEAD
            if _s(d.get("rolled_from_code")):
                origins.append((n, st, d))
            r.created += new; r.updated += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    for n, st, d in origins:        # after every ledger exists
        try:
            src = _find_student(Student.objects.all(), d["rolled_from_code"], d.get("rolled_from_year"), d.get("rolled_from_term"))
            if src and src.pk != st.pk:
                Student.objects.filter(pk=st.pk).update(rolled_from=src)
        except Exception as e:
            r.err(ws.title, n, str(e))
=======
            r.created += new; r.updated += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    return r


def imp_charges(ws, user=None):
    r = Result()
    cats = _index(FeeCategory.objects.filter(kind="fee", system_code=""), "name", "name_en")
<<<<<<< HEAD
    seen = _Seen()
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    for n, d in _rows(ws):
        try:
            _need(d, "student_code", "category", "amount")
            st = _find_student(Student.objects.for_user(user) if user is not None else Student.objects.all(),
                               d["student_code"], d.get("student_year"), d.get("student_term"))
            cat = cats.get(_s(d["category"]).lower())
            if not st: raise ValueError(f"unknown student: {d['student_code']}")
            if not cat: raise ValueError(f"unknown extra-charge category: {d['category']}")
<<<<<<< HEAD
            key = {"student": st, "category": cat, "amount": _dec(d["amount"]), "date": _date(d.get("date"), date.today()),
                   "description": _s(d.get("description"))}
            new = seen.existing(tuple(key.values()), StudentCharge.objects.filter(**key)) is None
            if new:
                StudentCharge.objects.create(**key)
=======
            _, new = StudentCharge.objects.get_or_create(student=st, category=cat, amount=_dec(d["amount"]),
                                                         date=_date(d.get("date"), date.today()), description=_s(d.get("description")))
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
            no_box = _s(d.get("cashbox")) == NONE
            box = boxes.get(_s(d.get("cashbox")).lower()) if _s(d.get("cashbox")) and not no_box else None
            if _s(d.get("cashbox")) and not no_box and not box: raise ValueError(f"unknown cashbox: {d['cashbox']}")
=======
            box = boxes.get(_s(d.get("cashbox")).lower()) if _s(d.get("cashbox")) else None
            if _s(d.get("cashbox")) and not box: raise ValueError(f"unknown cashbox: {d['cashbox']}")
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
            if not st: raise ValueError(f"unknown student: {d['student_code']}")
            if not m: raise ValueError(f"unknown payment method: {d['method']}")
            if not c: raise ValueError(f"unknown category: {d['category']}")
            if not b: raise ValueError(f"unknown receipt book: {d['book_number']} (register it first)")
            no = int(d["receipt_no"])
            if not b.start_no <= no <= b.end_no: raise ValueError(f"receipt {no} is outside book {b.book_number} range")
<<<<<<< HEAD
            after = {}                        # values the automatic rules would otherwise fill in
            if no_box:
                after["cashbox"] = None
            if _s(d.get("receipt_term")):
                after["term"] = _term_of(d.get("receipt_term_year"), d.get("receipt_term"))
            if _s(d.get("created_by")):
                after["created_by"] = _user(d["created_by"], user)
            if _s(d.get("voided_at")):
                after["voided_at"] = _when(d["voided_at"])
                after["voided_by"] = _user(d.get("voided_by"), user)
            head = (st.pk, _date(d["date"]), m.pk)
            g = groups.setdefault((b.pk, no), {"head": head, "st": st, "m": m, "b": b, "no": no, "date": head[1],
                                               "ref": _s(d.get("reference")), "notes": _s(d.get("notes")), "lines": [], "row": n,
                                               "box": box, "void": _bool(d.get("is_void"), False), "void_reason": _s(d.get("void_reason")),
                                               "after": after})
=======
            head = (st.pk, _date(d["date"]), m.pk)
            g = groups.setdefault((b.pk, no), {"head": head, "st": st, "m": m, "b": b, "no": no, "date": head[1],
                                               "ref": _s(d.get("reference")), "notes": _s(d.get("notes")), "lines": [], "row": n,
                                               "box": box, "void": _bool(d.get("is_void"), False), "void_reason": _s(d.get("void_reason"))})
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
        if g["after"]:
            Payment.objects.filter(pk=p.pk).update(**g["after"])
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
            no_box = _s(d.get("cashbox")) == NONE
            box = boxes.get(_s(d.get("cashbox")).lower()) if _s(d.get("cashbox")) and not no_box else None
            if _s(d.get("cashbox")) and not no_box and not box: raise ValueError(f"unknown cashbox: {d['cashbox']}")
            if box is None and not no_box:
                box = (Cashbox.objects.filter(cashier=cashier).first() if cashier else None) or \
                      (Cashbox.objects.filter(method=m).first() if m and not m.is_cash else None)
            if m and m.is_cash and not cashier and not box and not no_box: raise ValueError("cash expense needs a cashier or a cashbox")
=======
            box = boxes.get(_s(d.get("cashbox")).lower()) if _s(d.get("cashbox")) else None
            if _s(d.get("cashbox")) and not box: raise ValueError(f"unknown cashbox: {d['cashbox']}")
            if box is None:
                box = (Cashbox.objects.filter(cashier=cashier).first() if cashier else None) or \
                      (Cashbox.objects.filter(method=m).first() if m and not m.is_cash else None)
            if m and m.is_cash and not cashier and not box: raise ValueError("cash expense needs a cashier or a cashbox")
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
                        vat_amount=_dec(d.get("vat_amount"), Decimal("0")), created_by=_user(d.get("created_by"), user), number=_s(d.get("number")) or None)
=======
                        vat_amount=_dec(d.get("vat_amount"), Decimal("0")), created_by=user, number=_s(d.get("number")) or None)
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
    seen = _Seen()
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
            key = {"date": _date(d["date"]), "from_box": fa, "to_box": fb, "amount": amt, "note": _s(d.get("note"))}
            new = seen.existing(tuple(key.values()), CashboxTransfer.objects.filter(**key)) is None
            if new:
                CashboxTransfer.objects.create(**key, created_by=user, status=CashboxTransfer.Status.CONFIRMED)
=======
            _, new = CashboxTransfer.objects.get_or_create(date=_date(d["date"]), from_box=fa, to_box=fb, amount=amt, note=_s(d.get("note")),
                                                           defaults={"created_by": user, "status": CashboxTransfer.Status.CONFIRMED})
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
                                           reference=_s(d.get("reference")), note=_s(d.get("note")),
                                           created_by=_user(d.get("created_by"), user), decided_by=_user(d.get("decided_by")),
                                           decided_at=_when(d.get("decided_at")), decision_note=_s(d.get("decision_note")))
=======
                                           reference=_s(d.get("reference")), note=_s(d.get("note")), created_by=user)
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
            c = CashCount.objects.create(cashbox=box, date=dt, expected=exp, counted=cnt, difference=_dec(d.get("difference"), cnt - exp),
                                         reason=_s(d.get("reason")), status=st, adjustment_posted=_bool(d.get("adjustment_posted"), False),
                                         denominations=json.loads(_s(d.get("denominations")) or "{}"),
                                         history=json.loads(_s(d.get("history")) or "[]"),
                                         closed_by=_user(d.get("closed_by"), user), reopened_by=_user(d.get("reopened_by")),
                                         reopened_at=_when(d.get("reopened_at")), reopen_reason=_s(d.get("reopen_reason")))
            if _s(d.get("closed_at")):
                CashCount.objects.filter(pk=c.pk).update(closed_at=_when(d["closed_at"]))
=======
            CashCount.objects.create(cashbox=box, date=dt, expected=exp, counted=cnt, difference=_dec(d.get("difference"), cnt - exp),
                                     reason=_s(d.get("reason")), status=st, adjustment_posted=_bool(d.get("adjustment_posted"), False), closed_by=user)
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
                                   amount=_dec(d["amount"]), purpose=_s(d.get("purpose")), created_by=_user(d.get("created_by"), user))
=======
                                   amount=_dec(d["amount"]), purpose=_s(d.get("purpose")), created_by=user)
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
            r.created += 1
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_settlements(ws, user=None):
    r = Result()
<<<<<<< HEAD
    seen = _Seen()
    ws.parent.settlement_refs = refs = {}       # settlement_ref in this file -> record, used by the lines sheet
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    for n, d in _rows(ws):
        try:
            _need(d, "advance", "date")
            a = Advance.objects.filter(reference=_s(d["advance"])).first()
            if not a: raise ValueError(f"unknown advance: {d['advance']}")
<<<<<<< HEAD
            key = {"advance": a, "date": _date(d["date"]), "returned_amount": _dec(d.get("returned_amount"), Decimal("0")),
                   "note": _s(d.get("note"))}
            st = seen.existing(tuple(key.values()), AdvanceSettlement.objects.filter(**key))
            new = st is None
            if new:
                st = AdvanceSettlement.objects.create(**key, created_by=_user(d.get("created_by"), user))
            if _s(d.get("settlement_ref")):
                refs[_s(d["settlement_ref"])] = st
=======
            _, new = AdvanceSettlement.objects.get_or_create(advance=a, date=_date(d["date"]), returned_amount=_dec(d.get("returned_amount"), Decimal("0")),
                                                             note=_s(d.get("note")), defaults={"created_by": user})
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
            r.created += new; r.skipped += (not new)
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


def imp_settlement_lines(ws, user=None):
    r = Result()
<<<<<<< HEAD
    refs = getattr(ws.parent, "settlement_refs", {})
    seen = _Seen()
    cash_m = PaymentMethod.objects.filter(is_cash=True).first()
    methods = _index(PaymentMethod.objects.all(), "name", "name_en")
    boxes = _index(Cashbox.objects.all(), "name", "name_en")
    revs = _index(FeeCategory.objects.exclude(kind="expense"), "name", "name_en")
    secs = _section_index()
=======
    cash_m = PaymentMethod.objects.filter(is_cash=True).first()
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    for n, d in _rows(ws):
        try:
            _need(d, "advance", "settlement_date", "category", "amount")
            a = Advance.objects.filter(reference=_s(d["advance"])).first()
<<<<<<< HEAD
            st = refs.get(_s(d.get("settlement_ref"))) or (
                a and AdvanceSettlement.objects.filter(advance=a, date=_date(d["settlement_date"])).order_by("pk").first())
=======
            st = a and AdvanceSettlement.objects.filter(advance=a, date=_date(d["settlement_date"])).first()
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
            cat = FeeCategory.objects.filter(kind="expense", name=_s(d["category"])).first()
            if not st: raise ValueError("matching settlement not found")
            if not cat: raise ValueError(f"unknown expense category: {d['category']}")
            item = ExpenseItem.objects.filter(category=cat, name=_s(d["item"])).first() if _s(d.get("item")) else None
<<<<<<< HEAD
            number = _s(d.get("number"))
            if number and Expense.objects.filter(number=number, settlement=st).exists():
                r.skipped += 1; continue
            key = {"advance": a, "settlement": st, "date": st.date, "category": cat, "item": item, "amount": _dec(d["amount"]),
                   "description": _s(d.get("description"))}
            if not number or Expense.objects.filter(number=number).exists():
                match = dict(key)
                if not refs:           # older files do not say which settlement: look at all of that day's settlements
                    del match["settlement"]
                if seen.existing(tuple(match.values()), Expense.objects.filter(**match).exclude(settlement=None)):
                    r.skipped += 1; continue
                number = None              # taken by another expense here: give it the next free number
            found = {}
            for col, index in (("method", methods), ("cashbox", boxes), ("revenue_item", revs), ("section", secs)):
                text = _s(d.get(col))
                if text and text != NONE:
                    found[col] = index.get(text.lower())
                    if not found[col]: raise ValueError(f"unknown {col}: {text}")
            Expense.objects.create(**key, number=number, method=found.get("method") or cash_m, cashbox=found.get("cashbox"),
                                   section=found.get("section"), revenue_item=found.get("revenue_item"),
                                   vat_amount=_dec(d.get("vat_amount"), Decimal("0")), created_by=_user(d.get("created_by"), user))
            r.created += 1
=======
            _, new = Expense.objects.get_or_create(advance=a, settlement=st, date=st.date, category=cat, item=item,
                                                   amount=_dec(d["amount"]), description=_s(d.get("description")),
                                                   defaults={"method": cash_m, "created_by": user})
            r.created += new; r.skipped += (not new)
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        except Exception as e:
            r.err(ws.title, n, str(e))
    return r


<<<<<<< HEAD
FULL_ORDER = [("School", imp_school), ("Years", imp_years), ("Terms", imp_terms), ("Sections", imp_sections), ("Grades", imp_grades),
=======
FULL_ORDER = [("School", imp_school), ("Years", imp_years), ("Sections", imp_sections), ("Grades", imp_grades),
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
<<<<<<< HEAD
    if kind == "full" and scope.allowed_ids(user) is not None:
        res.err("-", 0, "Full import changes every section: it needs a user with access to all sections.")
        return res
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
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
