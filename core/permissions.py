"""One place that describes every screen and its permissions.
MATRIX drives the role editor, the per-user permission page and the seeded roles."""
from django.contrib.auth.models import Permission

ACTIONS = ["view", "add", "change", "delete"]


def crud(app, model, actions=ACTIONS):
    return {a: f"{app}.{a}_{model}" for a in actions}


def single(app, code):
    return {"view": f"{app}.{code}"}


# (section title, [(row label, {action: "app.codename"})])
MATRIX = [
    ("Dashboard", [
        ("Financial summary cards", single("core", "dash_kpis")),
        ("Total students card", single("core", "dash_students")),
        ("Bus subscribers card", single("core", "dash_bus")),
        ("Latest receivables", single("core", "dash_payments")),
        ("Latest expenses", single("core", "dash_expenses")),
        ("Top debtors", single("core", "dash_debtors")),
        ("Cashbox balances", single("core", "dash_cashboxes")),
        ("Financial results on dashboard", single("core", "view_financial_results")),
        ("Today's receipts and expenses", single("core", "dash_today")),
        ("Month to date vs previous month", single("core", "dash_mtd")),
        ("Collections vs expenses trend", single("core", "dash_trend")),
        ("Revenue by fee category", single("core", "dash_revenue_cat")),
        ("Expenses by category", single("core", "dash_expense_cat")),
        ("Collection rate per grade", single("core", "dash_rate_grade")),
        ("Collection rate per section", single("core", "dash_rate_section")),
        ("Bus summary", single("core", "dash_bus_summary")),
        ("Arrears ageing", single("core", "dash_ageing")),
    ]),
    ("Operations", [
        ("Students", crud("students", "student")),
        ("Bulk update students", single("core", "bulk_update_students")),
        ("Term rollover", single("core", "rollover_students")),
        ("Student other fees", crud("finance", "studentcharge")),
        ("Receipt books", crud("finance", "receiptbook")),
        ("Receivables", crud("finance", "payment")),
        ("Void receivables", single("finance", "void_payment")),
        ("Expenses", crud("finance", "expense")),
        ("Cashbox transfers", crud("finance", "cashboxtransfer")),
        ("Confirm / reject transfers", single("finance", "confirm_cashboxtransfer")),
        ("Cash count & closing", crud("finance", "cashcount")),
        ("Reopen a closed day", single("finance", "reopen_cashcount")),
        ("Advances (issue)", crud("finance", "advance")),
        ("Advance settlements", crud("finance", "advancesettlement")),
        ("Balances screen", single("core", "view_balances")),
        ("All cashbox balances", single("core", "view_cashbox_balances")),
        ("Assigned cashbox balances only", single("core", "view_own_cashbox_balances")),
        ("Other revenue sources", crud("finance", "revenuesource", ["view", "add", "change", "delete", "print", "export"])),
        ("Other revenue entries", crud("finance", "revenueentry", ["view", "add", "change", "delete", "print", "export"])),
        ("Debtors & creditors", crud("finance", "party", ["view", "add", "change", "delete", "print", "export"])),
        ("Invoices", crud("finance", "invoice", ["view", "add", "change", "delete", "print", "export"])),
        ("Credit & debit notes", crud("finance", "invoicenote", ["view", "add", "change", "delete", "print", "export"])),
        ("Creditor collections", crud("finance", "partypayment", ["view", "add", "change", "delete", "print", "export"])),
        ("Mini chart of accounts", crud("finance", "account", ["view", "add", "change", "delete", "print", "export"])),
    ]),
    ("Reports", [
        ("Daily summary", single("reports", "view_report_daily")),
        ("Monthly summary", single("reports", "view_report_monthly")),
        ("Annual summary", single("reports", "view_report_yearly")),
        ("Grade summary", single("reports", "view_report_grades")),
        ("Arrears", single("reports", "view_report_arrears")),
        ("Income & expenses", single("reports", "view_report_financial")),
        ("Debtor & creditor balances", single("reports", "view_report_party_balances")),
        ("Party statements", single("reports", "view_report_party_statement")),
        ("Other revenue sources", single("reports", "view_report_revenue_sources")),
        ("Invoice ageing", single("reports", "view_report_invoice_ageing")),
        ("Account ledger / trial summary", single("reports", "view_report_account_ledger")),
        ("Party balances report: print", single("reports", "print_report_party_balances")),
        ("Party balances report: export", single("reports", "export_report_party_balances")),
        ("Party statement: print", single("reports", "print_report_party_statement")),
        ("Party statement: export", single("reports", "export_report_party_statement")),
        ("Other revenue report: print", single("reports", "print_report_revenue_sources")),
        ("Other revenue report: export", single("reports", "export_report_revenue_sources")),
        ("Invoice ageing: print", single("reports", "print_report_invoice_ageing")),
        ("Invoice ageing: export", single("reports", "export_report_invoice_ageing")),
        ("Account ledger: print", single("reports", "print_report_account_ledger")),
        ("Account ledger: export", single("reports", "export_report_account_ledger")),
        ("Cashbox balances & ledgers", single("reports", "view_report_cashboxes")),
        ("Transfer register", single("reports", "view_report_transfers")),
        ("Cash count differences", single("reports", "view_report_cashcounts")),
        ("Cashier performance", single("reports", "view_report_cashier_perf")),
        ("Cashier day sheet", single("reports", "view_report_day_sheet")),
    ]),
    ("Settings", [
        ("General settings", crud("core", "schoolsettings", ["view", "change"])),
        ("Academic years", crud("core", "academicyear")),
        ("Academic terms", crud("core", "academicterm")),
        ("Grade levels", crud("core", "gradelevel")),
        ("Payment methods", crud("core", "paymentmethod")),
        ("Fee & expense categories", crud("core", "feecategory")),
        ("Expense items", crud("core", "expenseitem")),
        ("Cashiers", crud("core", "cashier")),
        ("Cashboxes", crud("core", "cashbox")),
        ("Learning sections", crud("core", "section")),
        ("Fee schedules", crud("core", "feeschedule")),
    ]),
    ("Administration", [
        ("Users", crud("auth", "user")),
        ("Roles", crud("auth", "group")),
        ("Backup & restore", single("core", "manage_backup")),
        ("Full Excel export / import", single("core", "excel_full")),
        ("Audit log", single("core", "view_audit")),
        ("Edit entries in a locked period", single("core", "edit_locked_period")),
    ]),
]

ALL_CODES = {code for _s, rows in MATRIX for _l, cells in rows for code in cells.values()}


def selected_codes(perms_qs):
    return {f"{p.content_type.app_label}.{p.codename}" for p in perms_qs.select_related("content_type")}


def build_matrix(selected, inherited=frozenset()):
    """-> sections for the template. Each cell is None (not applicable) or (code, checked, from_role)."""
    out = []
    for title, rows in MATRIX:
        out.append((title, [(label, [(cells[a], cells[a] in selected, cells[a] in inherited) if a in cells else None
                                     for a in ACTIONS]) for label, cells in rows]))
    return out


def codes_to_permissions(codes):
    """Validate posted 'app.codename' strings against the matrix and return Permission objects."""
    wanted = [c for c in codes if c in ALL_CODES]
    pk = []
    for c in wanted:
        app, name = c.split(".", 1)
        p = Permission.objects.filter(content_type__app_label=app, codename=name).first()
        if p:
            pk.append(p.pk)
    return Permission.objects.filter(pk__in=pk)


def set_perms(target, codes, field):
    """Replace only the permissions that the matrix manages; leave any others alone."""
    mine = codes_to_permissions(codes)
    managed = codes_to_permissions(ALL_CODES)
    current = getattr(target, field)
    current.remove(*managed)
    current.add(*mine)


# Settings tab -> (app, model) whose Django permissions guard it
SETTINGS_TABS = {
    "general": ("core", "schoolsettings"), "appearance": ("core", "schoolsettings"),
    "years": ("core", "academicyear"), "terms": ("core", "academicterm"), "grades": ("core", "gradelevel"),
    "methods": ("core", "paymentmethod"), "categories": ("core", "feecategory"),
    "expense_items": ("core", "expenseitem"), "revenue_links": ("core", "expenseitem"), "cashiers": ("core", "cashier"),
    "cashboxes": ("core", "cashbox"), "sections": ("core", "section"), "fee_schedules": ("core", "feeschedule"),
    "cash_control": ("core", "schoolsettings"), "required_fields": ("core", "schoolsettings"), "users": ("auth", "user"),
}
DASH_CODES = [cells["view"] for _l, cells in MATRIX[0][1]]


def widget_overrides(user):
    """{code: 'allow' | 'deny' | ''} for the per-user dashboard card overrides."""
    from .models import UserAccess
    direct = selected_codes(user.user_permissions.all())
    denied = set(UserAccess.objects.filter(user=user).values_list("denied", flat=True).first() or [])
    return {c: ("deny" if c in denied else "allow" if c in direct else "") for c in DASH_CODES}


def set_widget_overrides(user, posted):
    """posted: {code: 'allow'|'deny'|''}. allow = direct grant, deny = explicit deny (beats any role), '' = role default."""
    from .models import UserAccess
    acc, _ = UserAccess.objects.get_or_create(user=user)
    denied = set(acc.denied) - set(DASH_CODES)
    allow = []
    for c in DASH_CODES:
        v = posted.get(c, "")
        if v == "deny":
            denied.add(c)
        elif v == "allow":
            allow.append(c)
    acc.denied = sorted(denied); acc.save()
    perms = codes_to_permissions(DASH_CODES)
    user.user_permissions.remove(*perms)
    user.user_permissions.add(*codes_to_permissions(allow))


def tab_allowed(user, tab, action="view"):
    app, model = SETTINGS_TABS[tab]
    return user.has_perm(f"{app}.{action}_{model}")


def allowed_tabs(user):
    return [t for t in SETTINGS_TABS if tab_allowed(user, t)]
