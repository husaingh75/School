from datetime import date

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from core import required, scope
from core.forms import StyledMixin
from core.models import AcademicTerm, AcademicYear, GradeLevel
from .models import Student
from .numbering import next_code

D = lambda: forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class StudentForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Student
        exclude = ["created_at", "rolled_from", "ledger_mode"]
<<<<<<< HEAD
        widgets = {"birth_date": D(), "enrollment_date": D(), "admission_date": D(), "bus_start_date": D(), "notes": forms.Textarea(attrs={"rows": 2})}
=======
        widgets = {"birth_date": D(), "enrollment_date": D(), "bus_start_date": D(), "notes": forms.Textarea(attrs={"rows": 2})}
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39

    def __init__(self, *a, user=None, **kw):
        super().__init__(*a, **kw)
        self.user = user
        self.auto_code = False
        self.fields["section"].queryset = scope.sections_for(user, active_only=not self.instance.pk) if user else self.fields["section"].queryset
        if not self.instance.pk:
            d = default_section(user)
            if d is not None:
                self.fields["section"].initial = d.pk
        self.fields["term"].queryset = AcademicTerm.objects.select_related("year")
        a = scope.access(user)
        # hidden dimensions are not shown at all; new students get the active year / term / default section
        for flag, name in (("hide_year", "academic_year"), ("hide_term", "term")):
            if a[flag]:
                self.fields.pop(name, None)
        if a["hide_section"] or (not self.instance.pk and self.fields["section"].queryset.count() == 1):
            self.fields.pop("section", None)
        # Settings -> Required fields (HTML `required` attribute + server-side check)
        self.required_names = required.apply(self, "student")
<<<<<<< HEAD
        for name in ("enrollment_date", "admission_date"):       # either one may be left empty: filled from the other
            if name in self.fields:
                self.fields[name].required = False
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        for name in ("bus_discount", "discount", "bus_fee"):     # empty = 0
            if name in self.fields:
                self.fields[name].required = False
        if "code" in self.fields:
            self.fields["code"].help_text = _("Filled automatically with the next number; you can change it.") if not self.instance.pk else ""

    def _zero(self, name):
        from decimal import Decimal
        v = self.cleaned_data.get(name)
        return Decimal("0") if v in (None, "") else v

    def clean_bus_discount(self):
        return self._zero("bus_discount")

    def clean_discount(self):
        return self._zero("discount")

    def clean_bus_fee(self):
        return self._zero("bus_fee")

    def validate_unique(self):
        # the (code, term) rule is checked in clean() with a clear message (also when the term field is hidden)
        try:
            self.instance.validate_unique(exclude=self._get_validation_exclusions())
        except ValidationError as e:
            self._update_errors(e)

    def clean(self):
        c = super().clean()
        sec = c.get("section")
        if "section" in self.fields and sec is not None and not scope.can_use_section(self.user, sec.pk):
            self.add_error("section", _("You cannot use this section."))
        if "section" in self.fields and sec is None and "section" not in self.errors:
            c["section"] = default_section(self.user)
<<<<<<< HEAD
=======
        if "enrollment_date" in self.fields and not c.get("enrollment_date") and "enrollment_date" not in self.errors:
            c["enrollment_date"] = date.today()
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        if "term" in self.fields and not c.get("term") and not self.instance.pk:
            c["term"] = AcademicTerm.current()
        if "academic_year" in self.fields and not c.get("academic_year") and c.get("term"):
            c["academic_year"] = c["term"].year
<<<<<<< HEAD
        # admission date -> enrollment date: admitted before school starts => enrollment = school start (academic year
        # start in Settings), otherwise the same day. Whatever the user typed in either field is kept.
        if "enrollment_date" in self.fields and "enrollment_date" not in self.errors and "admission_date" not in self.errors:
            adm, enr = c.get("admission_date"), c.get("enrollment_date")
            yr = c.get("academic_year") or (c["term"].year if c.get("term") else None) or \
                (self.instance.academic_year if self.instance.pk else None) or AcademicYear.current()
            if adm and not enr:
                c["enrollment_date"] = Student.default_dates(adm, yr.start_date if yr else None)[1]
            elif enr and not adm:
                c["admission_date"] = enr
            elif not adm and not enr:
                c["admission_date"] = c["enrollment_date"] = date.today()
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        t, y = c.get("term"), c.get("academic_year")
        if t and y and t.year_id != y.pk:
            self.add_error("term", _("The term does not belong to the student's academic year."))
        # bus details are only checked while the bus is on
        if c.get("bus_enabled"):
            for name in ("bus_number", "bus_start_date"):
                if name in self.fields and name in self.required_names and not c.get(name) and name not in self.errors:
                    self.add_error(name, _("This field is required."))
        # student number: empty (or the suggested one) = automatic next free number
        if "code" in self.fields and "code" not in self.errors:
            code = (c.get("code") or "").strip()
            suggested = (self.data.get("code_suggested") or "").strip()
            self.auto_code = not self.instance.pk and (not code or code == suggested)
            term = c.get("term") if "term" in self.fields else (self.instance.term if self.instance.pk else AcademicTerm.current())
            if self.auto_code:
                if not code or code_taken(code, term, self.instance):
                    code = next_code()
            elif code_taken(code, term, self.instance):
                self.add_error("code", _("This student number is already used in this term."))
            c["code"] = code
        return c

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.pk:
            a = scope.access(self.user)
            if "academic_year" not in self.fields:
                obj.academic_year = AcademicYear.current()
            if "term" not in self.fields:
                obj.term = AcademicTerm.current()
            if not obj.section_id:
                obj.section = default_section(self.user)
            if not obj.code:
                obj.code = next_code()
        if obj.term_id and not obj.academic_year_id:
            obj.academic_year = obj.term.year
        if commit:
            obj.save()
        return obj


def default_section(user):
    """Default section for a new student: the user's own default (when allowed), else Settings' default section."""
    from core.models import Section
    if user is None:
        return Section.default()
    allowed = scope.sections_for(user, active_only=True)
    d = scope.access(user)["default_section"]
    return (allowed.filter(pk=d).first() if d else None) or allowed.filter(is_default=True).first() or allowed.first()


def code_taken(code, term, instance=None):
    """Is this student number already used in `term` by another ledger (own term or shared-ledger link)?"""
    from .models import StudentTermLink
    others = Student.objects.filter(code=code)
    if instance is not None and instance.pk:
        others = others.exclude(pk=instance.pk)
    if term is None:
        return others.filter(term__isnull=True).exists()
    return others.filter(term=term).exists() or StudentTermLink.objects.filter(student__in=others, term=term).exists()
