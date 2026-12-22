"""Settings -> Required fields: which fields of the student form and of the receivable (receipt voucher) form are
mandatory. One place used by the settings tab, the forms (backend validation + the HTML `required` attribute) and
the templates (red asterisk).

Every field is one of:
* locked   - always required, the system cannot work without it (shown ticked and disabled in Settings);
* toggled  - the school decides. When an optional field is left empty, the fallback in brackets is used.
"""
from django.utils.translation import gettext_lazy as _

# name -> (label, required by default, locked, fallback when empty)
STUDENT = {
    "full_name": (_("Full name"), True, True, ""),
    "grade": (_("Grade level"), True, True, ""),
    "code": (_("Student ID"), True, False, _("next free number")),
    "section": (_("Section"), True, False, _("default section")),
    "enrollment_date": (_("Enrollment start date"), True, False, _("today")),
    "term": (_("Term"), False, False, _("active term")),
    "academic_year": (_("Academic year"), False, False, _("current year")),
    "guardian_name": (_("Guardian name"), False, False, ""),
    "guardian_phone": (_("Guardian phone"), False, False, ""),
    "guardian_relation": (_("Relation"), False, False, ""),
    "guardian_phone2": (_("Alternative phone"), False, False, ""),
    "guardian_email": (_("Email"), False, False, ""),
    "address": (_("Address"), False, False, ""),
    "gender": (_("Gender"), False, False, ""),
    "birth_date": (_("Birth date"), False, False, ""),
    "notes": (_("Notes"), False, False, ""),
    "bus_number": (_("Bus number"), False, False, _("only checked when the bus is on")),
    "bus_start_date": (_("Bus start date"), False, False, _("enrollment date")),
}
RECEIPT = {
    "student": (_("Student"), True, True, ""),
    "date": (_("Date"), True, True, ""),
    "allocations": (_("Allocations (at least one amount)"), True, True, ""),
    "method": (_("Payment method"), True, False, _("first cash method")),
    "receipt_book": (_("Receipt book"), True, False, _("your active book")),
    "receipt_no": (_("Receipt no."), True, False, _("next free number in the book")),
    "cashbox": (_("Cashbox"), False, False, _("automatic")),
    "reference": (_("Reference (bank/card)"), False, False, ""),
    "notes": (_("Notes"), False, False, ""),
}
FORMS = {"student": STUDENT, "receipt": RECEIPT}
# required only when the bus subscription is on
CONDITIONAL = {"student": {"bus_number", "bus_start_date"}}


def defaults(key):
    return {n for n, (_l, req, _lk, _f) in FORMS[key].items() if req}


def required(key):
    """Set of required field names for form `key` ('student' | 'receipt')."""
    from .models import SchoolSettings
    spec = FORMS[key]
    saved = (SchoolSettings.load().required_fields or {}).get(key)
    chosen = set(saved) if isinstance(saved, list) else defaults(key)
    return {n for n in spec if spec[n][2] or n in chosen}


def save(posted):
    """posted: {key: iterable of names}. Locked names are always kept; unknown names are dropped."""
    from .models import SchoolSettings
    s = SchoolSettings.load()
    data = dict(s.required_fields or {})
    for key, spec in FORMS.items():
        names = set(posted.get(key, []))
        data[key] = sorted(n for n in spec if spec[n][2] or n in names)
    s.required_fields = data
    s.save()


def apply(form, key):
    """Set `required` on the form fields (Django adds the HTML attribute). Conditional fields stay optional in HTML
    (the form checks them in clean() and the page's script toggles the attribute)."""
    req = required(key)
    cond = CONDITIONAL.get(key, set())
    for name in FORMS[key]:
        if name in form.fields and not FORMS[key][name][2]:
            form.fields[name].required = name in req and name not in cond
    form.required_names = req
    return req


def rows(key):
    """For the settings tab: [(name, label, required now, locked, fallback)]."""
    req = required(key)
    return [(n, l, n in req, lk, fb) for n, (l, _d, lk, fb) in FORMS[key].items()]
