from decimal import Decimal
from django.db import models
from django.utils.translation import gettext_lazy as _


def in_terms_q(term_ids, prefix=""):
    """Q for 'the student (reached through `prefix`) belongs to one of these terms': its own (ledger) term, or a term
    it was linked to by a shared-ledger rollover (StudentTermLink)."""
    links = StudentTermLink.objects.filter(term__in=term_ids).values("student_id")
    return models.Q(**{f"{prefix}term__in": term_ids}) | models.Q(**{f"{prefix}pk__in": links})


def in_year_q(year_id, prefix=""):
    """Students of an academic year: own year, no year (treated as every year), or linked to a term of that year."""
    links = StudentTermLink.objects.filter(term__year_id=year_id).values("student_id")
    return (models.Q(**{f"{prefix}academic_year": year_id}) | models.Q(**{f"{prefix}academic_year__isnull": True})
            | models.Q(**{f"{prefix}pk__in": links}))


class StudentQuerySet(models.QuerySet):
    def for_user(self, user):
        """Only the students of the user's sections (see core.scope)."""
        from core.scope import restrict
        return restrict(self, user, "section")

    def in_terms(self, term_ids):
        return self.filter(in_terms_q(list(term_ids)))


class Student(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", _("Active")
        WITHDRAWN = "withdrawn", _("Withdrawn")
        SUSPENDED = "suspended", _("Suspended")
        GRADUATED = "graduated", _("Graduated")

    # the same student number is used again by the student's ledgers in other terms (unique per term, see Meta)
    code = models.CharField(_("Student ID"), max_length=20, db_index=True)
    full_name = models.CharField(_("Full name"), max_length=200, db_index=True)
    gender = models.CharField(_("Gender"), max_length=1, choices=[("M", _("Male")), ("F", _("Female"))], blank=True)
    birth_date = models.DateField(_("Birth date"), null=True, blank=True)
    grade = models.ForeignKey("core.GradeLevel", verbose_name=_("Grade level"), on_delete=models.PROTECT)
    section = models.ForeignKey("core.Section", verbose_name=_("Section"), on_delete=models.PROTECT, related_name="students")
    academic_year = models.ForeignKey("core.AcademicYear", verbose_name=_("Academic year"),
                                      on_delete=models.PROTECT, null=True, blank=True)
    enrollment_date = models.DateField(_("Enrollment start date"))
<<<<<<< HEAD
    # day the family admitted the student / started paying: the date of the tuition and discount lines in the statement
    admission_date = models.DateField(_("Admission date"), null=True, blank=True)
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    status = models.CharField(_("Status"), max_length=10, choices=Status.choices, default=Status.ACTIVE)

    guardian_name = models.CharField(_("Guardian name"), max_length=200, blank=True)
    guardian_relation = models.CharField(_("Relation"), max_length=50, blank=True)
    guardian_phone = models.CharField(_("Guardian phone"), max_length=30, blank=True)
    guardian_phone2 = models.CharField(_("Alternative phone"), max_length=30, blank=True)
    guardian_email = models.EmailField(_("Email"), blank=True)
    address = models.CharField(_("Address"), max_length=255, blank=True)
    notes = models.TextField(_("Notes"), blank=True)

    # ---- financial setup ----
    base_tuition = models.DecimalField(_("Base tuition fee"), max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField(_("Tuition discount"), max_digits=12, decimal_places=2, default=0)
    bus_enabled = models.BooleanField(_("Bus subscription"), default=False)
    bus_fee = models.DecimalField(_("Bus fee"), max_digits=12, decimal_places=2, default=0)
    bus_discount = models.DecimalField(_("Bus discount"), max_digits=12, decimal_places=2, default=0)
    bus_start_date = models.DateField(_("Bus start date"), null=True, blank=True)
    bus_number = models.CharField(_("Bus number"), max_length=20, blank=True)
    term = models.ForeignKey("core.AcademicTerm", verbose_name=_("Term"), null=True, blank=True,
                             on_delete=models.PROTECT, related_name="students")
    # ---- term ledgers (term rollover) ----
    # Every Student row is one financial ledger. A rollover with a NEW ledger creates a new row (same code, new term)
    # pointing back to the row it came from; a rollover with the SHARED ledger only links this row to the new term.
    rolled_from = models.ForeignKey("self", verbose_name=_("Rolled over from"), null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="rolled_to")
    ledger_mode = models.CharField(_("Ledger opened by"), max_length=10, blank=True, default="",
                                   help_text="'' = entered normally; otherwise the rollover mode that opened this ledger")

    created_at = models.DateTimeField(auto_now_add=True)

    objects = StudentQuerySet.as_manager()

    class Meta:
        ordering = ["grade__sort_order", "full_name"]
        indexes = [models.Index(fields=["section", "grade"], name="student_section_grade"),
                   models.Index(fields=["status"], name="student_status"),
                   models.Index(fields=["bus_number"], name="student_bus_number")]
        constraints = [
            models.UniqueConstraint(fields=["code", "term"], name="student_code_term_unique"),
            models.UniqueConstraint(fields=["code"], condition=models.Q(term__isnull=True), name="student_code_noterm_unique"),
        ]

    def __str__(self):
        return f"{self.code} - {self.full_name}"

    @property
    def linked_terms(self):
        """Terms this ledger is shared with (besides its own term)."""
        links = [l.term for l in self.term_links.all()]        # works with prefetch_related("term_links__term__year")
        return sorted(links, key=lambda t: (t.year.start_date, t.number))

    @property
    def ledger_label(self):
        """Own term + shared terms, e.g. '2026/2027 - Term 1 + Term 2'."""
        if not self.term_id:
            return ""
        extra = [t.label if t.year_id == self.term.year_id else str(t) for t in self.linked_terms]
        return " + ".join([str(self.term)] + extra)

    @property
    def term_labels(self):
        """Short form for lists: 'Term 1 + Term 2' (shared ledger) or 'Term 2'."""
        if not self.term_id:
            return ""
        return " + ".join([self.term.label] + [t.label for t in self.linked_terms])

    @property
    def pick_label(self):
        """Text used by the receivable form's student picker: code - name | term (the term picks the ledger)."""
        base = f"{self.code} - {self.full_name}"
        return f"{base} | {self.term}" if self.term_id else base

    def ledgers(self):
        """Every ledger (Student row) of this student number, oldest term first."""
        return (Student.objects.filter(code=self.code).select_related("term__year", "grade", "section")
                .order_by("term__year__start_date", "term__number", "id"))

    def belongs_to_term(self, term):
        return term is not None and (self.term_id == term.pk or self.term_links.filter(term=term).exists())

    @property
    def net_tuition(self) -> Decimal:
        """Auto-calculated: base tuition minus discount (never negative)."""
        return max(Decimal(self.base_tuition) - Decimal(self.discount), Decimal("0"))

    @property
    def bus_gross(self) -> Decimal:
        return Decimal(self.bus_fee) if self.bus_enabled else Decimal("0")

    @property
    def bus_discount_due(self) -> Decimal:
        """Bus discount that applies (only while the bus is on, never more than the bus fee)."""
        return min(Decimal(self.bus_discount or 0), self.bus_gross) if self.bus_enabled else Decimal("0")

    @property
    def bus_due(self) -> Decimal:
        """Net bus fee: bus fee minus the bus discount (0 when the bus is off)."""
        return self.bus_gross - self.bus_discount_due

    def save(self, *a, **kw):
        if not self.section_id:              # every student belongs to exactly one section
            from core.models import Section
            self.section = Section.default()
<<<<<<< HEAD
        if not self.admission_date:
            self.admission_date = self.enrollment_date
        # bus start date defaults to the admission date and only exists while the bus is active
        if self.bus_enabled and not self.bus_start_date:
            self.bus_start_date = self.fees_date
=======
        # bus start date defaults to the enrollment date and only exists while the bus is active
        if self.bus_enabled and not self.bus_start_date:
            self.bus_start_date = self.enrollment_date
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        elif not self.bus_enabled:
            self.bus_start_date = None
            self.bus_number = ""
        super().save(*a, **kw)

<<<<<<< HEAD
    @property
    def fees_date(self):
        """Date of the tuition / discount lines: the admission date (the enrollment date for old records)."""
        return self.admission_date or self.enrollment_date

    @staticmethod
    def default_dates(admission, school_start):
        """-> (admission, enrollment). Admitted before school starts: enrollment = school start; otherwise the same day."""
        if admission and school_start and admission < school_start:
            return admission, school_start
        return admission, admission

    def clean(self):
        from django.core.exceptions import ValidationError
=======
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.bus_enabled and self.bus_start_date and self.enrollment_date and self.bus_start_date < self.enrollment_date:
            raise ValidationError({"bus_start_date": _("Bus start date cannot be before the enrollment date.")})
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        if self.discount > self.base_tuition:
            raise ValidationError({"discount": _("Discount cannot exceed the base tuition.")})
        if (self.bus_discount or 0) < 0:
            raise ValidationError({"bus_discount": _("Amounts cannot be negative.")})
        if self.bus_enabled and (self.bus_discount or 0) > (self.bus_fee or 0):
            raise ValidationError({"bus_discount": _("The bus discount cannot exceed the bus fee.")})


class StudentTermLink(models.Model):
    """Shared-ledger rollover: the student also belongs to `term` and keeps one account (fees, receivables, balance)
    with its own term. Counted once everywhere because it is still one Student row."""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="term_links")
    term = models.ForeignKey("core.AcademicTerm", verbose_name=_("Term"), on_delete=models.PROTECT, related_name="student_links")
    rollover = models.ForeignKey("students.Rollover", null=True, blank=True, on_delete=models.SET_NULL, related_name="links")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "term"], name="student_term_link_unique")]

    def __str__(self):
        return f"{self.student.code} -> {self.term}"


class Rollover(models.Model):
    """One run of the term rollover wizard (audit + undo)."""
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL, related_name="+")
    source_term = models.ForeignKey("core.AcademicTerm", on_delete=models.PROTECT, related_name="+")
    target_term = models.ForeignKey("core.AcademicTerm", on_delete=models.PROTECT, related_name="+")
    mode = models.CharField(max_length=10)
    start_date = models.DateField()
    filters = models.JSONField(default=dict, blank=True)
    processed = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    details = models.JSONField(default=dict, blank=True)    # {"students": [ids], "links": [ids], "charges": [ids], "skipped": [[code, reason]]}
    undone_at = models.DateTimeField(null=True, blank=True)
    undone_by = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at", "-id"]


class BulkOperation(models.Model):
    """One bulk change on the Students screen. `changes` keeps what is needed to undo it:
    field ops -> {"old": {student_id: old_value}, "new": value}; charge ops -> {"charge_ids": [...]}."""
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL, related_name="+")
    field = models.CharField(max_length=40)
    value_repr = models.CharField(max_length=200, blank=True)
    count = models.PositiveIntegerField(default=0)
    changes = models.JSONField(default=dict)
    undone_at = models.DateTimeField(null=True, blank=True)
    undone_by = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at", "-id"]
