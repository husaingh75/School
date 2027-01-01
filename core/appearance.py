"""Appearance & format helpers: fonts, report typography, decimals, date format (cached for a few seconds)."""
import time

FONTS = [
    ("", "Default"),
    ("segoe", "Segoe UI"), ("tahoma", "Tahoma"), ("arial", "Arial"), ("verdana", "Verdana"),
    ("times", "Times New Roman"), ("georgia", "Georgia"), ("courier", "Courier New"),
    ("naskh", "Noto Naskh Arabic"), ("trad", "Traditional Arabic"), ("sans", "System sans-serif"),
]
STACKS = {
    "": '"Segoe UI","Noto Naskh Arabic","Tahoma",system-ui,sans-serif',
    "segoe": '"Segoe UI","Tahoma",sans-serif', "tahoma": 'Tahoma,"Segoe UI",sans-serif',
    "arial": 'Arial,Helvetica,"Tahoma",sans-serif', "verdana": 'Verdana,Tahoma,sans-serif',
    "times": '"Times New Roman","Traditional Arabic",serif', "georgia": 'Georgia,"Traditional Arabic",serif',
    "courier": '"Courier New",monospace', "naskh": '"Noto Naskh Arabic","Traditional Arabic",Tahoma,serif',
    "trad": '"Traditional Arabic","Noto Naskh Arabic",serif', "sans": "system-ui,sans-serif",
}
DATE_FORMATS = [  # django format, label, excel format
    ("Y-m-d", "2026-12-31", "yyyy-mm-dd"), ("d/m/Y", "31/12/2026", "dd/mm/yyyy"),
    ("m/d/Y", "12/31/2026", "mm/dd/yyyy"), ("d-m-Y", "31-12-2026", "dd-mm-yyyy"),
    ("d M Y", "31 Dec 2026", "dd mmm yyyy"),
]
EXCEL_DATE = {d: x for d, _l, x in DATE_FORMATS}

# report keys (page -> key) used for the per-report typography overrides
REPORTS = [
    ("daily", "Daily summary"), ("monthly", "Monthly summary"), ("yearly", "Yearly summary"),
    ("financial", "Income & expenses report"), ("arrears", "Arrears report"), ("grades", "Grade summary"),
    ("statement", "Student statement"), ("balances", "Balances"), ("balance_details", "Balance details"),
    ("bus", "Bus review"), ("receivables", "Receivables list"), ("expenses", "Expenses list"),
    ("cashboxes", "Cashbox reports"), ("day_sheet", "Cashier day sheet"), ("audit", "Audit log"),
]
_URL2KEY = {"arrears_report": "arrears", "grade_summary": "grades", "student_statement": "statement", "statement": "statement",
            "balances": "balances", "balance_details": "balance_details", "bus_review": "bus",
            "payment_list": "receivables", "expense_page": "expenses", "financial_report": "financial",
            "cashbox_balances": "cashboxes", "transfer_list": "cashboxes", "count_report": "cashboxes",
            "cashier_performance": "cashboxes", "day_sheet": "day_sheet", "audit_log": "audit"}

_cache = {"t": 0, "v": None}
DEFAULTS = {"decimals": 2, "date": "Y-m-d", "sys_font": "", "sys_size": 16, "rep_font": "", "rep_size": 0, "rules": [],
            "session_timeout": 0, "auto_backup": False, "backup_keep": 14, "transfer_confirmation": False, "overdraft_rule": "block",
<<<<<<< HEAD
            "post_count_differences": True, "lock_before": None, "fonts": [],
            "login_lockout": False, "login_max_attempts": 5, "allow_receipt_delete": False}
=======
            "post_count_differences": True, "lock_before": None, "fonts": []}
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39


def stack(key):
    """CSS font-family list for a font key: a built-in key, or 'cf<id>' for an uploaded font."""
    if key and key.startswith("cf") and key[2:].isdigit():
        if any(f[0] == int(key[2:]) for f in get()["fonts"]):
            return f'"SchoolFont{int(key[2:])}",{STACKS[""]}'
        return STACKS[""]
    return STACKS.get(key, STACKS[""])


def font_choices():
    """Built-in fonts + active uploaded fonts (Settings -> Appearance & formats)."""
    return list(FONTS) + [(f"cf{pk}", name) for pk, name, _fmt in get()["fonts"]]


def invalidate():
    _cache["t"] = 0


def get():
    if _cache["v"] is not None and time.time() - _cache["t"] < 10:
        return _cache["v"]
    v = dict(DEFAULTS)
    try:
        from .models import SchoolSettings
        s = SchoolSettings.objects.filter(pk=1).first()
        if s:
            v.update(decimals=min(max(s.decimal_places, 0), 4), date=s.date_format or "Y-m-d", sys_font=s.system_font,
                     sys_size=s.system_font_size or 16, rep_font=s.report_font, rep_size=s.report_font_size or 0,
                     rules=s.report_font_rules or [], session_timeout=s.session_timeout, auto_backup=s.auto_backup,
                     backup_keep=s.backup_keep, transfer_confirmation=s.transfer_confirmation, overdraft_rule=s.overdraft_rule,
<<<<<<< HEAD
                     post_count_differences=s.post_count_differences, lock_before=s.lock_before,
                     login_lockout=s.login_lockout, login_max_attempts=s.login_max_attempts,
                     allow_receipt_delete=s.allow_receipt_delete)
=======
                     post_count_differences=s.post_count_differences, lock_before=s.lock_before)
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        from .models import CustomFont
        v["fonts"] = [(f.pk, f.name, f.fmt) for f in CustomFont.objects.filter(is_active=True).only("id", "name", "fmt")]
    except Exception:       # database not ready (migrating) -> defaults
        pass
    _cache.update(t=time.time(), v=v)
    return v


def decimals():
    return get()["decimals"]


def report_key(match):
    if not match:
        return None
    n = match.url_name
    if n == "summary_report":
        return match.kwargs.get("kind") if match.kwargs.get("kind") in ("daily", "monthly", "yearly") else "monthly"
    return _URL2KEY.get(n)


def css(key):
    a = get()
    from django.urls import reverse
    used = {a["sys_font"], a["rep_font"]} | {r.get("font", "") for r in a["rules"]}
    out = [f'@font-face{{font-family:"SchoolFont{pk}";src:url("{reverse("custom_font", args=[pk])}") format("{fmt}");font-display:swap}}'
           for pk, _n, fmt in a["fonts"] if f"cf{pk}" in used]
    out.append(f'body{{font-family:{stack(a["sys_font"])};font-size:{a["sys_size"]}px}}')
    if key:
        font, size = a["rep_font"], a["rep_size"]
        for r in a["rules"]:
            reps = r.get("reports") or []
            if "all" in reps or key in reps:
                font, size = r.get("font", font) or font, int(r.get("size") or 0) or size
        decl = ""
        if font:
            decl += f"font-family:{stack(font)};"
        if size:
            decl += f"font-size:{size}px;"
        if decl:
            out.append(f"main.content{{{decl}}}")
    return "".join(out)


def money(value):
    from decimal import Decimal
    try:
        return f"{Decimal(value):,.{decimals()}f}"
    except Exception:
        return str(value)
