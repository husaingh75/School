from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class SchoolSettings(models.Model):
    """Singleton row (pk=1) holding general settings."""
    school_name = models.CharField(_("School name"), max_length=200, default="My School")
    school_name_en = models.CharField(_("School name (English)"), max_length=200, blank=True)
    address = models.CharField(_("Address"), max_length=255, blank=True)
    phone = models.CharField(_("Phone"), max_length=50, blank=True)
    currency_code = models.CharField(_("Currency code"), max_length=8, default="EGP")
    currency_symbol = models.CharField(_("Currency symbol"), max_length=8, default="E£")
    receipt_footer = models.CharField(_("Receipt footer"), max_length=255, blank=True)
    # --- appearance & formats (Settings -> Appearance & formats) ---
    system_font = models.CharField(_("System font"), max_length=40, blank=True, default="")
    system_font_size = models.PositiveSmallIntegerField(_("System font size (px)"), default=16)
    report_font = models.CharField(_("Reports font"), max_length=40, blank=True, default="")
    report_font_size = models.PositiveSmallIntegerField(_("Reports font size (px)"), default=0,
                                                        help_text="0 = same as the system font size")
    report_font_rules = models.JSONField(default=list, blank=True)   # [{"reports": [..keys..], "font": "", "size": 0}]
    decimal_places = models.PositiveSmallIntegerField(_("Decimal places for amounts"), default=2)
    date_format = models.CharField(_("Date format"), max_length=10, default="Y-m-d")
    # --- cash control (Settings -> Cash control) ---
    transfer_confirmation = models.BooleanField(_("Transfers need confirmation by the receiving user"), default=False,
                                                help_text=_("When on, a transfer only moves money once a responsible user of the receiving cashbox confirms it."))
    overdraft_rule = models.CharField(_("When a cashbox would go negative"), max_length=5, default="block",
                                      choices=[("block", _("Block the operation")), ("warn", _("Allow with a warning"))])
    post_count_differences = models.BooleanField(_("Post cash-count differences to the cashbox"), default=True,
                                                 help_text=_("A shortage or overage found at closing adjusts the book balance to the counted cash."))
    lock_before = models.DateField(_("Locked period: no changes on or before"), null=True, blank=True,
                                   help_text=_("Entries dated on or before this date cannot be added, edited or deleted without the 'Edit locked period' permission."))
    auto_backup = models.BooleanField(_("Automatic daily backup"), default=False)
    backup_keep = models.PositiveSmallIntegerField(_("Automatic backups to keep"), default=14)
    session_timeout = models.PositiveSmallIntegerField(_("Sign out after inactivity (minutes, 0 = never)"), default=120)
    # --- sign-in lockout and receipts (Settings -> Cash control & security) ---
    login_lockout = models.BooleanField(_("Lock sign-in after too many wrong passwords"), default=False,
                                        help_text=_("The address that failed is blocked for 15 minutes."))
    login_max_attempts = models.PositiveSmallIntegerField(_("Wrong attempts allowed before the lock"), default=5,
                                                          validators=[MinValueValidator(1), MaxValueValidator(100)])
    allow_receipt_delete = models.BooleanField(_("Allow deleting receivables"), default=False,
                                               help_text=_("When off, receivables can only be voided, so a receipt number is never used twice. The receipt book and number of a saved receivable cannot be changed."))
    # --- Settings -> Required fields: {"student": [names], "receipt": [names]}; a missing key = defaults (core/required.py)
    required_fields = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = _("School settings")

    def save(self, *a, **kw):
        self.pk = 1
        super().save(*a, **kw)
        from . import appearance
        appearance.invalidate()

    @classmethod
    def load(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj


class AcademicYear(models.Model):
    name = models.CharField(_("Name"), max_length=20, unique=True)   # e.g. 2026/2027
    start_date = models.DateField(_("Start date"))
    end_date = models.DateField(_("End date"))
    is_current = models.BooleanField(_("Current"), default=False)

    class Meta:
        ordering = ["-start_date"]

    def save(self, *a, **kw):
        super().save(*a, **kw)
        if self.is_current:   # only one current year
            AcademicYear.objects.exclude(pk=self.pk).update(is_current=False)

    def __str__(self):
        return self.name

    @classmethod
    def current(cls):
        return cls.objects.filter(is_current=True).first() or cls.objects.first()


class AcademicTerm(models.Model):
    """Semester inside an academic year. The active unit is (current year, current term)."""
    year = models.ForeignKey(AcademicYear, verbose_name=_("Academic year"), on_delete=models.CASCADE, related_name="terms")
    number = models.PositiveSmallIntegerField(_("Term number"), default=1)
    name = models.CharField(_("Name"), max_length=50, blank=True, help_text="Optional. Default: Term N")
    is_current = models.BooleanField(_("Current"), default=False)

    class Meta:
        ordering = ["-year__start_date", "number"]
        constraints = [models.UniqueConstraint(fields=["year", "number"], name="term_unique_per_year")]

    @property
    def label(self):
        return self.name or f"{_('Term')} {self.number}"

    def __str__(self):
        return f"{self.year} - {self.label}"

    def save(self, *a, **kw):
        super().save(*a, **kw)
        if self.is_current:    # one active term; it also activates its year
            AcademicTerm.objects.exclude(pk=self.pk).update(is_current=False)
            if not self.year.is_current:
                self.year.is_current = True; self.year.save()

    @classmethod
    def current(cls):
        y = AcademicYear.current()
        if not y:
            return None
        return (cls.objects.filter(year=y, is_current=True).first() or cls.objects.filter(year=y).order_by("number").first())

    @classmethod
    def first_of(cls, year):
        return cls.objects.filter(year=year).order_by("number").first() if year else None


class UserPreference(models.Model):
    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="pref")
    theme = models.CharField(max_length=5, default="light")   # light | dark
    dash_layout = models.JSONField(default=list, blank=True)   # [{"k": key, "w": width, "on": bool}]
    # colour theme of the menus (core/themes.py): a preset key, or "custom" with the three colours below
    palette = models.CharField(_("Colour theme"), max_length=12, default="navy")
    side_bg = models.CharField(_("Menu background"), max_length=7, blank=True, default="")
    side_text = models.CharField(_("Menu text"), max_length=7, blank=True, default="")
    accent = models.CharField(_("Accent colour"), max_length=7, blank=True, default="")


class SiteIcon(models.Model):
    """The browser-tab icon (favicon), one row. Kept in the database so every backup has it."""
    content_type = models.CharField(max_length=40)
    data = models.BinaryField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        default_permissions = ()      # managed with the general settings permission


class CustomFont(models.Model):
    """A font file uploaded in Settings -> Appearance & formats. Kept inside the database (so every backup has it)
    and served by /fonts/<id>/; it becomes selectable as the system font, the reports font or in a per-report rule."""
    name = models.CharField(_("Font name"), max_length=60)
    filename = models.CharField(max_length=120)
    fmt = models.CharField(max_length=10)                 # truetype | opentype | woff | woff2
    content_type = models.CharField(max_length=40)
    size = models.PositiveIntegerField(default=0)
    data = models.BinaryField()
    is_active = models.BooleanField(_("Active"), default=True)
    uploaded_by = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name

    @property
    def key(self):
        return f"cf{self.pk}"

    @property
    def family(self):
        return f"SchoolFont{self.pk}"          # internal CSS family name (never the user's text)


class GradeLevel(models.Model):
    name = models.CharField(_("Name (Arabic)"), max_length=100)
    name_en = models.CharField(_("Name (English)"), max_length=100, blank=True)
    sort_order = models.PositiveSmallIntegerField(_("Order"), default=0)
    default_tuition = models.DecimalField(_("Default tuition"), max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(_("Active"), default=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        from django.utils.translation import get_language
        return self.name_en if get_language() == "en" and self.name_en else self.name


class PaymentMethod(models.Model):
    name = models.CharField(_("Name (Arabic)"), max_length=100)
    name_en = models.CharField(_("Name (English)"), max_length=100, blank=True)
    is_cash = models.BooleanField(_("Cash (requires a cashier)"), default=False)
    opening_balance = models.DecimalField(_("Opening balance (bank / wallet)"), max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(_("Active"), default=True)

    def __str__(self):
        from django.utils.translation import get_language
        return self.name_en if get_language() == "en" and self.name_en else self.name


class FeeCategory(models.Model):
    """Used for both fee categories (income) and expense categories."""
    class Kind(models.TextChoices):
        FEE = "fee", _("Fee")
        EXPENSE = "expense", _("Expense")

    class System(models.TextChoices):
        NONE = "", _("—")
        TUITION = "tuition", _("Tuition (system)")
        BUS = "bus", _("Bus (system)")

    kind = models.CharField(_("Type"), max_length=10, choices=Kind.choices, default=Kind.FEE)
    system_code = models.CharField(max_length=10, choices=System.choices, blank=True, default="",
                                   help_text="tuition/bus are auto-charged from the student profile")
    name = models.CharField(_("Name (Arabic)"), max_length=100)
    name_en = models.CharField(_("Name (English)"), max_length=100, blank=True)
    default_amount = models.DecimalField(_("Default amount"), max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(_("Active"), default=True)
    # expense categories only: revenue items (fee categories) this kind of spending belongs to, and an optional budget
    linked_revenue = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="linked_expense_categories",
                                            verbose_name=_("Linked revenue items"))
    monthly_budget = models.DecimalField(_("Monthly budget"), max_digits=12, decimal_places=2, default=0,
                                         help_text=_("Expense categories only. 0 = no budget."))
    account = models.ForeignKey("finance.Account", verbose_name=_("Chart of accounts"), on_delete=models.PROTECT,
                                null=True, blank=True, related_name="fee_categories")

    class Meta:
        ordering = ["kind", "id"]
        verbose_name_plural = "fee categories"

    def __str__(self):
        from django.utils.translation import get_language
        return self.name_en if get_language() == "en" and self.name_en else self.name


class ExpenseItem(models.Model):
    """A specific expense (e.g. 'Electricity') grouped under an expense category (e.g. 'Utilities')."""
    category = models.ForeignKey(FeeCategory, verbose_name=_("Expense category"), on_delete=models.PROTECT,
                                 related_name="items", limit_choices_to={"kind": "expense"})
    name = models.CharField(_("Name (Arabic)"), max_length=100)
    name_en = models.CharField(_("Name (English)"), max_length=100, blank=True)
    is_active = models.BooleanField(_("Active"), default=True)
    revenue_items = models.ManyToManyField(FeeCategory, blank=True, related_name="linked_expense_items",
                                           verbose_name=_("Linked revenue items"), limit_choices_to={"kind": "fee"})
    account = models.ForeignKey("finance.Account", verbose_name=_("Expense account"), on_delete=models.PROTECT,
                                null=True, blank=True, related_name="expense_items")

    class Meta:
        ordering = ["category_id", "name"]

    def default_revenue_item(self):
        """Item link first, then the category link; None when nothing is linked."""
        r = self.revenue_items.order_by("id").first()
        return r or self.category.linked_revenue.order_by("id").first()

    @property
    def label(self):
        from django.utils.translation import get_language
        return self.name_en if get_language() == "en" and self.name_en else self.name

    def __str__(self):
        return f"{self.category} › {self.label}"


class Cashier(models.Model):
    """A cash drawer / person holding cash. Optionally linked to a system user."""
    name = models.CharField(_("Cashier name"), max_length=100)
    user = models.OneToOneField("auth.User", verbose_name=_("Linked system user"), on_delete=models.SET_NULL,
                                null=True, blank=True, related_name="cashier")
    opening_balance = models.DecimalField(_("Opening balance"), max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(_("Active"), default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.user.username})" if self.user_id else self.name


class AccessRight(models.Model):
    """No table: carries the custom permissions that are not tied to one data model."""
    class Meta:
        managed = False
        default_permissions = ()
        permissions = [
            ("dash_kpis", "Dashboard: financial summary cards"),
            ("dash_students", "Dashboard: total students card"),
            ("dash_bus", "Dashboard: bus subscribers card"),
            ("dash_payments", "Dashboard: latest payments"),
            ("dash_expenses", "Dashboard: latest expenses"),
            ("dash_debtors", "Dashboard: top debtors"),
            ("view_balances", "View balances screen"),
            ("manage_backup", "Backup and restore database"),
            ("excel_full", "Full Excel export and import"),
            ("dash_cashboxes", "Dashboard: cashbox balances"),
            ("dash_today", "Dashboard: today's receipts and expenses"),
            ("dash_mtd", "Dashboard: month to date vs previous month"),
            ("dash_trend", "Dashboard: collections vs expenses trend"),
            ("dash_revenue_cat", "Dashboard: revenue by fee category"),
            ("dash_expense_cat", "Dashboard: expenses by category"),
            ("dash_rate_grade", "Dashboard: collection rate per grade"),
            ("dash_rate_section", "Dashboard: collection rate per section"),
            ("dash_bus_summary", "Dashboard: bus summary"),
            ("dash_ageing", "Dashboard: arrears ageing"),
            ("bulk_update_students", "Bulk update students"),
            ("view_audit", "View the audit log"),
            ("edit_locked_period", "Edit entries in a locked period"),
            ("rollover_students", "Term rollover (copy students to another term)"),
            ("view_financial_results", "View financial results (income, expenses and net result)"),
            ("view_cashbox_balances", "View all cashbox balances"),
            ("view_own_cashbox_balances", "View assigned cashbox balances only"),
        ]


class Section(models.Model):
    """Learning section / stream (e.g. Arabic, English). Every student belongs to exactly one section."""
    name = models.CharField(_("Name (Arabic)"), max_length=100)
    name_en = models.CharField(_("Name (English)"), max_length=100, blank=True)
    code = models.CharField(_("Code"), max_length=10, unique=True)
    sort_order = models.PositiveSmallIntegerField(_("Order"), default=0)
    is_active = models.BooleanField(_("Active"), default=True)
    is_default = models.BooleanField(_("Default for new students"), default=False)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        from django.utils.translation import get_language
        return self.name_en if get_language() == "en" and self.name_en else self.name

    def save(self, *a, **kw):
        super().save(*a, **kw)
        if self.is_default:
            Section.objects.exclude(pk=self.pk).update(is_default=False)

    @classmethod
    def default(cls):
        return cls.objects.filter(is_default=True).first() or cls.objects.filter(is_active=True).first() or cls.objects.first()


class FeeSchedule(models.Model):
    """Default fees for a section + grade; they pre-fill a new student card (the student's own fees stay editable)."""
    section = models.ForeignKey(Section, verbose_name=_("Section"), on_delete=models.CASCADE, related_name="fee_schedules")
    grade = models.ForeignKey(GradeLevel, verbose_name=_("Grade level"), on_delete=models.CASCADE, related_name="fee_schedules")
    tuition = models.DecimalField(_("Base tuition fee"), max_digits=12, decimal_places=2, default=0)
    bus_fee = models.DecimalField(_("Bus fee"), max_digits=12, decimal_places=2, default=0)

    class Meta:
        ordering = ["section__sort_order", "grade__sort_order"]
        constraints = [models.UniqueConstraint(fields=["section", "grade"], name="fee_schedule_unique")]

    def __str__(self):
        return f"{self.section} / {self.grade}"


class Cashbox(models.Model):
    """A place that holds money: a cashier's till, the main safe, a bank account or an e-wallet.
    Every money movement (receivable, expense, transfer, advance, count adjustment) lands in exactly one cashbox."""
    class Kind(models.TextChoices):
        TILL = "till", _("Cashier till")
        SAFE = "safe", _("Main safe")
        BANK = "bank", _("Bank account")
        WALLET = "wallet", _("Wallet")

    name = models.CharField(_("Name (Arabic)"), max_length=100)
    name_en = models.CharField(_("Name (English)"), max_length=100, blank=True)
    kind = models.CharField(_("Type"), max_length=6, choices=Kind.choices, default=Kind.TILL, db_index=True)
    opening_balance = models.DecimalField(_("Opening balance"), max_digits=12, decimal_places=2, default=0)
    users = models.ManyToManyField("auth.User", verbose_name=_("Responsible users"), blank=True, related_name="cashboxes")
    cashier = models.OneToOneField(Cashier, verbose_name=_("Cashier"), null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="cashbox", help_text=_("Cash receivables collected by this cashier's user land here."))
    method = models.OneToOneField(PaymentMethod, verbose_name=_("Payment method"), null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="cashbox", help_text=_("Non-cash receivables paid with this method land here."))
    section = models.ForeignKey(Section, verbose_name=_("Section"), null=True, blank=True, on_delete=models.SET_NULL,
                                help_text=_("Optional. Empty = shared by all sections."))
    account = models.ForeignKey("finance.Account", verbose_name=_("Chart of accounts"), on_delete=models.PROTECT,
                                null=True, blank=True, related_name="cashboxes")
    sort_order = models.PositiveSmallIntegerField(_("Order"), default=0)
    is_active = models.BooleanField(_("Active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        ordering = ["sort_order", "kind", "name"]

    def __str__(self):
        from django.utils.translation import get_language
        return self.name_en if get_language() == "en" and self.name_en else self.name

    @property
    def is_cash(self):
        return self.kind in (self.Kind.TILL, self.Kind.SAFE)


class UserAccess(models.Model):
    """Per-user data scope and display switches (one row per user, created on demand)."""
    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="access")
    all_sections = models.BooleanField(_("All sections"), default=False)
    sections = models.ManyToManyField(Section, verbose_name=_("Sections"), blank=True, related_name="+")
    default_section = models.ForeignKey(Section, verbose_name=_("Default section"), null=True, blank=True,
                                        on_delete=models.SET_NULL, related_name="+")
    hide_year = models.BooleanField(_("Hide academic year"), default=False)
    hide_term = models.BooleanField(_("Hide term"), default=False)
    hide_section = models.BooleanField(_("Hide section"), default=False)
    denied = models.JSONField(default=list, blank=True)            # ["core.dash_kpis", ...] explicit deny overrides
    must_change_password = models.BooleanField(default=False)


class RoleAccess(models.Model):
    """Data scope and display switches granted by a role (group)."""
    group = models.OneToOneField("auth.Group", on_delete=models.CASCADE, related_name="access")
    all_sections = models.BooleanField(_("All sections"), default=False)
    sections = models.ManyToManyField(Section, verbose_name=_("Sections"), blank=True, related_name="+")
    hide_year = models.BooleanField(_("Hide academic year"), default=False)
    hide_term = models.BooleanField(_("Hide term"), default=False)
    hide_section = models.BooleanField(_("Hide section"), default=False)


class AuditLog(models.Model):
    """Who did what, when, with old -> new values. Written automatically for money and settings models."""
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    username = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=20, db_index=True)
    model = models.CharField(max_length=60, blank=True, db_index=True)
    object_id = models.CharField(max_length=40, blank=True)
    object_repr = models.CharField(max_length=200, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    ip = models.CharField(max_length=45, blank=True)

    class Meta:
        ordering = ["-at", "-id"]
