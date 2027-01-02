from django import forms
from django.contrib.auth.models import User, Group
from django.utils.translation import gettext_lazy as _
from .models import (SchoolSettings, GradeLevel, PaymentMethod, FeeCategory, AcademicYear, ExpenseItem, Cashier, AcademicTerm,
                     Section, FeeSchedule, Cashbox, UserAccess, RoleAccess)
from . import appearance
from finance.models import Account


class StyledMixin:
    access_names = ()          # fields rendered by core/_access_fields.html instead of the generic loop

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for f in self.fields.values():
            w = f.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs["class"] = "form-check-input"
            elif isinstance(w, forms.Select):
                w.attrs["class"] = "form-select"
            else:
                w.attrs["class"] = "form-control"


APPEARANCE_FIELDS = ["system_font", "system_font_size", "report_font", "report_font_size", "report_font_rules",
                     "decimal_places", "date_format"]
CASH_CONTROL_FIELDS = ["transfer_confirmation", "overdraft_rule", "post_count_differences", "lock_before", "session_timeout",
                       "auto_backup", "backup_keep", "login_lockout", "login_max_attempts", "allow_receipt_delete"]


class GeneralForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = SchoolSettings
        exclude = APPEARANCE_FIELDS + CASH_CONTROL_FIELDS


class CashControlForm(StyledMixin, forms.ModelForm):
    """Cash control, locked period and security settings."""
    class Meta:
        model = SchoolSettings
        fields = CASH_CONTROL_FIELDS
        widgets = {"lock_before": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "overdraft_rule": forms.Select(choices=[("block", _("Block the operation")), ("warn", _("Allow with a warning"))])}

    def save(self, commit=True):
        obj = super().save(commit)
        appearance.invalidate()
        return obj


RULE_ROWS = 4


class AppearanceForm(StyledMixin, forms.ModelForm):
    """Fonts (system + reports with per-report overrides), decimal places and date format."""
    class Meta:
        model = SchoolSettings
        fields = ["system_font", "system_font_size", "report_font", "report_font_size", "decimal_places", "date_format"]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        F = [(k, _(l) if k == "" else l) for k, l in appearance.font_choices()]
        self.fields["system_font"] = forms.ChoiceField(label=_("System font"), choices=F, required=False, widget=forms.Select(attrs={"class": "form-select"}))
        self.fields["report_font"] = forms.ChoiceField(label=_("Reports font"), choices=F, required=False, widget=forms.Select(attrs={"class": "form-select"}))
        self.fields["system_font_size"] = forms.IntegerField(label=_("System font size (px)"), min_value=11, max_value=24, widget=forms.NumberInput(attrs={"class": "form-control"}))
        self.fields["report_font_size"] = forms.IntegerField(label=_("Reports font size (px)"), min_value=0, max_value=24, required=False,
                                                             help_text=_("0 = same as the system font size"), widget=forms.NumberInput(attrs={"class": "form-control"}))
        self.fields["decimal_places"] = (
            forms.TypedChoiceField(label=_("Decimal places for amounts"), choices=[(i, f"{i}  (1{'.' + '0' * i if i else ''})") for i in range(5)],
                                   coerce=int, widget=forms.Select(attrs={"class": "form-select"})))
        self.fields["date_format"] = forms.ChoiceField(label=_("Date format"), choices=[(d, f"{lbl}") for d, lbl, _x in appearance.DATE_FORMATS],
                                                       widget=forms.Select(attrs={"class": "form-select"}))
        rules = (self.instance.report_font_rules or []) if self.instance.pk else []
        rchoices = [("all", _("All reports"))] + [(k, _(l)) for k, l in appearance.REPORTS]
        for i in range(RULE_ROWS):
            r = rules[i] if i < len(rules) else {}
            self.fields[f"rule{i}_reports"] = forms.MultipleChoiceField(label=_("Reports"), choices=rchoices, required=False, initial=r.get("reports", []),
                                                                         widget=forms.SelectMultiple(attrs={"class": "form-select", "size": 5}))
            self.fields[f"rule{i}_font"] = forms.ChoiceField(label=_("Font"), choices=F, required=False, initial=r.get("font", ""), widget=forms.Select(attrs={"class": "form-select"}))
            self.fields[f"rule{i}_size"] = forms.IntegerField(label=_("Size (px)"), min_value=0, max_value=24, required=False, initial=r.get("size") or 0,
                                                              widget=forms.NumberInput(attrs={"class": "form-control"}))

    def rule_rows(self):
        return [(self[f"rule{i}_reports"], self[f"rule{i}_font"], self[f"rule{i}_size"]) for i in range(RULE_ROWS)]

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.report_font_size = self.cleaned_data.get("report_font_size") or 0
        rules = []
        for i in range(RULE_ROWS):
            reps = self.cleaned_data.get(f"rule{i}_reports") or []
            font, size = self.cleaned_data.get(f"rule{i}_font") or "", self.cleaned_data.get(f"rule{i}_size") or 0
            if reps and (font or size):
                rules.append({"reports": reps, "font": font, "size": size})
        obj.report_font_rules = rules
        if commit:
            obj.save()
        return obj


class TermForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = AcademicTerm
        fields = ["year", "number", "name", "is_current"]


class YearForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = AcademicYear
        fields = ["name", "start_date", "end_date", "is_current"]
        widgets = {"start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class GradeForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = GradeLevel
        fields = ["name", "name_en", "sort_order", "default_tuition", "is_active"]


class MethodForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = PaymentMethod
        fields = ["name", "name_en", "is_cash", "is_active"]
        help_texts = {"is_cash": _("Non-cash methods get their own cashbox (bank / wallet); set its opening balance in Settings → Cashboxes.")}


class CategoryForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = FeeCategory
        fields = ["kind", "name", "name_en", "default_amount", "monthly_budget", "account", "is_active"]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["account"].queryset = Account.objects.filter(
            account_type__in=[Account.Type.REVENUE, Account.Type.EXPENSE], is_active=True)
        self.fields["account"].required = False

    def clean(self):
        c = super().clean()
        account, kind = c.get("account"), c.get("kind")
        expected = Account.Type.REVENUE if kind == FeeCategory.Kind.FEE else Account.Type.EXPENSE
        if account and account.account_type != expected:
            self.add_error("account", _("Choose an account matching the category type."))
        return c


class ExpenseItemForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = ExpenseItem
        fields = ["category", "name", "name_en", "account", "is_active"]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["category"].queryset = FeeCategory.objects.filter(kind="expense", is_active=True)
        self.fields["account"].queryset = Account.objects.filter(account_type=Account.Type.EXPENSE, is_active=True)
        self.fields["account"].required = False


class CashierForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Cashier
        fields = ["name", "user", "is_active"]
        help_texts = {"name": _("Each cashier has a till cashbox; set its opening balance in Settings → Cashboxes.")}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["user"].queryset = User.objects.filter(is_active=True).order_by("username")
        self.fields["user"].label_from_instance = lambda u: f"{u.username} — {u.get_full_name()}" if u.get_full_name() else u.username


ACCESS_FIELDS = ["all_sections", "sections", "default_section", "hide_year", "hide_term", "hide_section"]


def access_fields(form, initial_obj, with_default=True):
    """Adds the section scope + hide switches to a user or role form."""
    secs = Section.objects.all()
    form.fields["all_sections"] = forms.BooleanField(label=_("All sections"), required=False,
                                                     help_text=_("Sees every section, now and in the future."))
    form.fields["sections"] = forms.ModelMultipleChoiceField(secs, required=False, label=_("Sections"),
                                                             widget=forms.CheckboxSelectMultiple)
    if with_default:
        form.fields["default_section"] = forms.ModelChoiceField(secs, required=False, label=_("Default section"),
                                                                help_text=_("Used for new students and when the section switch is hidden."))
    for k, lbl in (("hide_year", _("Hide academic year")), ("hide_term", _("Hide term")), ("hide_section", _("Hide section"))):
        form.fields[k] = forms.BooleanField(label=lbl, required=False)
    if initial_obj is not None:
        for k in ACCESS_FIELDS:
            if k in form.fields:
                form.initial[k] = list(initial_obj.sections.all()) if k == "sections" else getattr(initial_obj, k)
    for k in ACCESS_FIELDS:
        if k in form.fields:
            w = form.fields[k].widget
            if isinstance(w, forms.CheckboxSelectMultiple):
                w.attrs["class"] = "form-check-input"
            elif isinstance(w, forms.CheckboxInput):
                w.attrs["class"] = "form-check-input"
            elif isinstance(w, forms.Select):
                w.attrs["class"] = "form-select"


def save_access(obj, data):
    for k in ("all_sections", "hide_year", "hide_term", "hide_section", "default_section"):
        if k in data:
            setattr(obj, k, data[k])
    obj.save()
    obj.sections.set(data.get("sections") or [])


class UserForm(StyledMixin, forms.ModelForm):
    password = forms.CharField(label=_("Password"), widget=forms.PasswordInput, required=False,
                               help_text=_("Leave blank to keep the current password."))
    groups = forms.ModelMultipleChoiceField(Group.objects.all(), required=False, label=_("Roles"))
    must_change_password = forms.BooleanField(label=_("Must change password at next sign-in"), required=False)

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "is_active", "groups", "password"]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        acc = UserAccess.objects.filter(user=self.instance).first() if self.instance.pk else None
        access_fields(self, acc)
        if acc:
            self.initial["must_change_password"] = acc.must_change_password
        self.fields["must_change_password"].widget.attrs["class"] = "form-check-input"
        self.access_names = ACCESS_FIELDS

    def clean_password(self):
        pw = self.cleaned_data.get("password")
        if pw:
            from django.contrib.auth.password_validation import validate_password
            validate_password(pw, self.instance if self.instance.pk else None)
        return pw

    def clean(self):
        c = super().clean()
        d, secs = c.get("default_section"), c.get("sections")
        if d and not c.get("all_sections") and secs is not None and d not in secs:
            self.add_error("default_section", _("The default section must be one of the user's sections."))
        return c

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        elif not user.pk:
            user.set_unusable_password()
        if commit:
            user.save()
            self.save_m2m()
            acc, _c = UserAccess.objects.get_or_create(user=user)
            acc.must_change_password = self.cleaned_data.get("must_change_password", False)
            save_access(acc, self.cleaned_data)
        return user


class RoleAccessForm(forms.Form):
    """Section scope and hide switches of a role (shown above the permission matrix)."""
    def __init__(self, *a, group=None, **kw):
        super().__init__(*a, **kw)
        access_fields(self, RoleAccess.objects.filter(group=group).first() if group else None, with_default=False)

    def save(self, group):
        acc, _c = RoleAccess.objects.get_or_create(group=group)
        save_access(acc, self.cleaned_data)


class SectionForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Section
        fields = ["name", "name_en", "code", "sort_order", "is_active", "is_default"]


class FeeScheduleForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = FeeSchedule
        fields = ["section", "grade", "tuition", "bus_fee"]


class CashboxForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Cashbox
        fields = ["name", "name_en", "kind", "opening_balance", "account", "users", "cashier", "method", "section", "sort_order", "is_active"]
        widgets = {"users": forms.SelectMultiple(attrs={"size": 5})}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["users"].queryset = User.objects.filter(is_active=True).order_by("username")
        self.fields["users"].widget.attrs["class"] = "form-select"
        self.fields["method"].queryset = PaymentMethod.objects.filter(is_cash=False)
        self.fields["account"].queryset = Account.objects.filter(account_type=Account.Type.ASSET, is_active=True)
        self.fields["account"].required = False
        self.fields["opening_balance"].help_text = _("Changing the opening balance changes every balance of this cashbox; it is recorded in the audit log.")

    def clean_name(self):
        n = self.cleaned_data["name"].strip()
        if Cashbox.objects.filter(name__iexact=n).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(_("A cashbox with this name already exists."))
        return n

    def clean(self):
        c = super().clean()
        k = c.get("kind")
        if c.get("cashier") and k not in (Cashbox.Kind.TILL, Cashbox.Kind.SAFE):
            self.add_error("cashier", _("Only a cash till or safe can belong to a cashier."))
        if c.get("method") and k in (Cashbox.Kind.TILL, Cashbox.Kind.SAFE):
            self.add_error("method", _("A cash box cannot receive non-cash payment methods."))
        return c


class RevenueLinkForm(forms.Form):
    """Bulk tool: assign a revenue item to existing expenses."""
    date_from = forms.DateField(label=_("From"), required=False, widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}))
    date_to = forms.DateField(label=_("To"), required=False, widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}))
    categories = forms.ModelMultipleChoiceField(FeeCategory.objects.filter(kind="expense"), required=False, label=_("Expense category"),
                                                widget=forms.SelectMultiple(attrs={"class": "form-select", "size": 4}))
    items = forms.ModelMultipleChoiceField(ExpenseItem.objects.all(), required=False, label=_("Expense item"),
                                           widget=forms.SelectMultiple(attrs={"class": "form-select", "size": 4}))
    only_unlinked = forms.BooleanField(label=_("Only expenses without a revenue item"), required=False, initial=True,
                                       widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    mode = forms.ChoiceField(label=_("Revenue item to assign"), choices=[("default", _("Use each expense's default from the links")),
                                                                         ("fixed", _("This revenue item")), ("clear", _("Remove the revenue item"))],
                             widget=forms.Select(attrs={"class": "form-select"}))
    revenue_item = forms.ModelChoiceField(FeeCategory.objects.exclude(kind="expense"), required=False, label=_("Revenue item"),
                                          widget=forms.Select(attrs={"class": "form-select"}))

    def clean(self):
        c = super().clean()
        if c.get("mode") == "fixed" and not c.get("revenue_item"):
            self.add_error("revenue_item", _("Choose the revenue item."))
        return c


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]


# ---- uploaded fonts ---------------------------------------------------------------------------------------
FONT_MAX = 5 * 1024 * 1024
# magic bytes -> (format for @font-face, content type)
FONT_MAGIC = [(b"\x00\x01\x00\x00", ("truetype", "font/ttf")), (b"true", ("truetype", "font/ttf")),
              (b"OTTO", ("opentype", "font/otf")), (b"wOFF", ("woff", "font/woff")), (b"wOF2", ("woff2", "font/woff2"))]
FONT_EXT = (".ttf", ".otf", ".woff", ".woff2")


ICON_MAX = 512 * 1024
ICON_MAGIC = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\x00\x00\x01\x00", "image/x-icon"), (b"\xff\xd8\xff", "image/jpeg"))


class IconUploadForm(forms.Form):
    file = forms.FileField(label=_("Icon image (PNG, ICO or JPG)"))

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["file"].widget.attrs.update({"class": "form-control", "accept": ".png,.ico,.jpg,.jpeg", "id": "id_icon_file"})

    def clean_file(self):
        """Type is decided by the content, not the file name. SVG is not accepted (it can carry script)."""
        f = self.cleaned_data["file"]
        if f.size > ICON_MAX:
            raise forms.ValidationError(_("The image is larger than 512 KB."))
        head = f.read(8); f.seek(0)
        self.content_type = next((t for m, t in ICON_MAGIC if head.startswith(m)), None)
        if self.content_type is None:
            raise forms.ValidationError(_("This file is not a PNG, ICO or JPG image."))
        return f


class FontUploadForm(forms.Form):
    name = forms.CharField(label=_("Font name"), max_length=60)
    file = forms.FileField(label=_("Font file (TTF, OTF, WOFF, WOFF2)"))

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["name"].widget.attrs["class"] = "form-control"
        self.fields["file"].widget.attrs.update({"class": "form-control", "accept": ",".join(FONT_EXT)})

    def clean_file(self):
        """Checked by size, extension and content (magic bytes), not only by name."""
        f = self.cleaned_data["file"]
        if f.size > FONT_MAX:
            raise forms.ValidationError(_("The file is larger than 5 MB."))
        if not f.name.lower().endswith(FONT_EXT):
            raise forms.ValidationError(_("Only TTF, OTF, WOFF or WOFF2 font files are allowed."))
        head = f.read(4); f.seek(0)
        kind = next((v for m, v in FONT_MAGIC if head.startswith(m)), None)
        if kind is None:
            raise forms.ValidationError(_("This file is not a valid font."))
        self.kind = kind
        return f
