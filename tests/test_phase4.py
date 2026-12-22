"""Phase 4: term rollover (3 modes), per-ledger receivables, per-term and annual statements, student number,
default section, sorting, optional guardian, configurable required fields, sidebar order, Excel with term ledgers."""
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.http import QueryDict
from django.urls import reverse

from core import required
from core.models import AcademicTerm, SchoolSettings, Section
from finance import services as S
from finance.models import Payment, PaymentAllocation, StudentCharge
from students import rollover as R
from students.models import Rollover, Student, StudentTermLink
from students.numbering import next_code
from .base import D, TODAY, World, perms


def Q(**kw):
    q = QueryDict(mutable=True)
    for k, v in kw.items():
        q.setlist(k, v if isinstance(v, list) else [v])
    return q


class RolloverBase(World):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.term2, _c = AcademicTerm.objects.get_or_create(year=cls.year, number=2)
        StudentCharge.objects.create(student=cls.s1, category=cls.books, amount=D("700"), date=TODAY, description="Books")

    def bal(self, s):
        return S.student_balances([Student.objects.get(pk=s.pk)])[0]

    def roll(self, mode, **filters):
        return R.run(self.admin, self.term, self.term2, mode, TODAY, Q(status=["active"], **filters))


class RolloverModeTests(RolloverBase):
    def test_shared_ledger_keeps_statement_identical(self):
        before_rows, before_tot = S.statement(self.s1)
        before = self.bal(self.s1)
        r = self.roll("shared")
        self.assertEqual(r.processed, 3)
        self.assertEqual(Student.objects.filter(code="A1").count(), 1)            # no new row
        self.assertTrue(StudentTermLink.objects.filter(student=self.s1, term=self.term2).exists())
        self.assertEqual(self.bal(self.s1), before)
        self.assertEqual(S.statement(Student.objects.get(pk=self.s1.pk))[1], before_tot)
        # the student is listed in term 2 and counted once in the year
        self.assertIn(self.s1, Student.objects.in_terms([self.term2.pk]))
        rows = S.student_balances(Student.objects.filter(code="A1"))
        self.assertEqual(len(rows), 1)

    def test_new_zero_ledger_is_independent(self):
        old = self.bal(self.s2)
        self.roll("new")
        n = Student.objects.get(code="A2", term=self.term2)
        self.assertEqual((n.base_tuition, n.discount, n.bus_fee), (0, 0, 0))
        self.assertTrue(n.bus_enabled)                         # subscription kept, amount zero
        self.assertEqual(n.rolled_from_id, self.s2.pk)
        self.assertEqual(n.ledger_mode, "new")
        self.assertEqual(self.bal(n)["balance"], 0)
        self.assertEqual(self.bal(self.s2), old)               # old ledger untouched

    def test_fees_only_copies_fees_not_discounts_or_receivables(self):
        self.roll("fees")
        n1 = Student.objects.get(code="A1", term=self.term2)
        n2 = Student.objects.get(code="A2", term=self.term2)
        self.assertEqual(n1.base_tuition, D("10000"))
        self.assertEqual(list(n1.charges.values_list("amount", flat=True)), [D("700")])   # other fees copied
        self.assertEqual((n2.base_tuition, n2.discount, n2.bus_fee), (D("8000"), 0, D("2000")))
        self.assertEqual(n2.payments.count(), 0)
        self.assertEqual(self.bal(n2)["balance"], D("10000"))
        self.assertEqual(self.bal(n1)["balance"], D("10700"))
        # old ledgers unchanged
        self.assertEqual(self.bal(self.s1)["balance"], D("10000") + D("700") - D("3000"))

    def test_idempotent_second_run_skips_everyone(self):
        self.roll("fees")
        r2 = self.roll("fees")
        self.assertEqual(r2.processed, 0)
        self.assertEqual(r2.skipped, 3)
        r3 = self.roll("shared")                               # another mode does not duplicate either
        self.assertEqual(r3.processed, 0)
        self.assertEqual(Student.objects.filter(term=self.term2).count(), 3)

    def test_filtered_subset_and_preview_counts(self):
        p = R.preview(self.admin, self.term, self.term2, "new", Q(status=["active"], bus="1"))
        self.assertEqual([s.code for s in p["todo"]], ["A2"])
        p = R.preview(self.admin, self.term, self.term2, "new", Q(status=["active"], grade=[str(self.g1.pk)]))
        self.assertEqual(sorted(s.code for s in p["todo"]), ["A1", "E1"])
        self.roll("new", section=[str(self.en.pk)])
        p = R.preview(self.admin, self.term, self.term2, "new", Q(status=["active"]))
        self.assertEqual(len(p["todo"]), 2)
        self.assertEqual([s.code for s, _w in p["skip"]], ["E1"])

    def test_section_scope_applies(self):
        p = R.preview(self.uar, self.term, self.term2, "new", Q(status=["active"]))
        self.assertEqual(sorted(s.code for s in p["todo"]), ["A1", "A2"])

    def test_same_term_rejected(self):
        with self.assertRaises(ValueError):
            R.run(self.admin, self.term, self.term, "new", TODAY, Q())

    def test_database_blocks_duplicate_code_in_term(self):
        self.roll("new")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Student.objects.create(code="A1", full_name="dup", grade=self.g1, section=self.ar, term=self.term2,
                                   enrollment_date=TODAY)

    def test_undo_removes_unused_ledgers_and_keeps_used_ones(self):
        r = self.roll("fees")
        n1 = Student.objects.get(code="A1", term=self.term2)
        self.pay(n1, self.book_ar, 50, D("100"), self.cash, self.uar)
        removed, kept = R.undo(self.admin, r)
        self.assertEqual((removed, kept), (2, 1))
        self.assertTrue(Student.objects.filter(pk=n1.pk).exists())
        self.assertFalse(Student.objects.filter(code="A2", term=self.term2).exists())

    def test_undo_shared(self):
        r = self.roll("shared")
        R.undo(self.admin, r)
        self.assertFalse(StudentTermLink.objects.exists())


class LedgerReceivableTests(RolloverBase):
    def test_receivable_per_ledger_and_annual_statement(self):
        self.roll("fees")
        AcademicTerm.objects.filter(pk=self.term2.pk).update(is_current=True)
        AcademicTerm.objects.filter(pk=self.term.pk).update(is_current=False)
        new = Student.objects.get(code="A1", term=self.term2)
        c = self.login(self.admin)
        # pick the term-2 ledger by its label
        r = c.post(reverse("payment_new"), {"student": new.pick_label, "date": TODAY.isoformat(), "method": self.cash.pk,
                                           "receipt_book": self.book_ar.pk, "receipt_no": 60, f"amt_{self.tuition.pk}": "2500"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        p = Payment.objects.get(receipt_no=60)
        self.assertEqual(p.student_id, new.pk)
        self.assertEqual(p.term_id, self.term2.pk)
        # the old ledger is not affected
        self.assertEqual(self.bal(self.s1)["paid"], D("3000"))
        self.assertEqual(self.bal(new)["paid"], D("2500"))
        # pick the term-1 ledger: its receivable belongs to term 1
        old_label = Student.objects.get(pk=self.s1.pk).pick_label
        c.post(reverse("payment_new"), {"student": old_label, "date": TODAY.isoformat(), "method": self.cash.pk,
                                       "receipt_book": self.book_ar.pk, "receipt_no": 61, f"amt_{self.tuition.pk}": "100"})
        self.assertEqual(Payment.objects.get(receipt_no=61).student_id, self.s1.pk)
        self.assertEqual(Payment.objects.get(receipt_no=61).term_id, self.term.pk)
        # code only -> the ledger of the active term
        c.post(reverse("payment_new"), {"student": "A1", "date": TODAY.isoformat(), "method": self.cash.pk,
                                       "receipt_book": self.book_ar.pk, "receipt_no": 62, f"amt_{self.tuition.pk}": "1"})
        self.assertEqual(Payment.objects.get(receipt_no=62).student_id, new.pk)
        # annual statement = sum of independent ledgers
        a = S.annual_statement(self.s1, self.year)
        self.assertEqual(len(a["ledgers"]), 2)
        b1, b2 = self.bal(self.s1)["balance"], self.bal(new)["balance"]
        self.assertEqual(a["tot"]["balance"], b1 + b2)
        page = c.get(reverse("student_annual", args=[new.pk]))
        self.assertEqual(page.context["data"]["tot"]["balance"], b1 + b2)
        self.assertEqual(c.get(reverse("student_annual", args=[new.pk]) + "?export=xlsx").status_code, 200)
        self.assertEqual(c.get(reverse("student_statement", args=[new.pk])).status_code, 200)

    def test_annual_statement_counts_shared_ledger_once(self):
        self.roll("shared")
        p = Payment.objects.create(student=self.s1, date=TODAY, method=self.cash, receipt_book=self.book_ar, receipt_no=70,
                                   term=self.term2, created_by=self.uar)
        PaymentAllocation.objects.create(payment=p, category=self.tuition, amount=D("500"))
        a = S.annual_statement(self.s1, self.year)
        self.assertEqual(len(a["ledgers"]), 1)
        self.assertTrue(a["ledgers"][0]["shared"])
        self.assertEqual(a["tot"]["balance"], self.bal(self.s1)["balance"])
        # term filters: the student is in both terms, totals of the year count it once
        rows = S.student_balances(Student.objects.filter(code="A1"))
        self.assertEqual(S.totals(rows)["students"], 1)

    def test_student_list_counts_people_once(self):
        self.roll("new")
        c = self.login(self.admin)
        r = c.get(reverse("student_list"))
        self.assertEqual(r.context["counters"]["total"], 3)
        self.assertEqual(r.context["counters"]["ledgers"], 6)
        r = c.get(reverse("student_list") + f"?term={self.term2.pk}")
        self.assertEqual(r.context["counters"]["ledgers"], 3)

    def test_wizard_views(self):
        c = self.login(self.admin)
        self.assertEqual(c.get(reverse("rollover")).status_code, 200)
        r = c.post(reverse("rollover"), {"source": self.term.pk, "target": self.term2.pk, "mode": "fees", "start": TODAY.isoformat(),
                                         "status": "active", "action": "preview"})
        self.assertEqual(len(r.context["pv"]["todo"]), 3)
        # without the confirmation box nothing happens
        c.post(reverse("rollover"), {"source": self.term.pk, "target": self.term2.pk, "mode": "fees", "status": "active",
                                     "action": "run", "ids": [self.s1.pk]})
        self.assertFalse(Rollover.objects.exists())
        r = c.post(reverse("rollover"), {"source": self.term.pk, "target": self.term2.pk, "mode": "fees", "status": "active",
                                         "action": "run", "ids": [self.s1.pk, self.s2.pk], "confirm": "1"})
        ro = Rollover.objects.get()
        self.assertRedirects(r, reverse("rollover_detail", args=[ro.pk]))
        self.assertEqual(ro.processed, 2)
        self.assertEqual(c.get(reverse("rollover_detail", args=[ro.pk])).status_code, 200)
        c.post(reverse("rollover_undo", args=[ro.pk]))
        self.assertEqual(Student.objects.filter(term=self.term2).count(), 0)

    def test_wizard_needs_permission(self):
        c = self.login(self.uar)
        self.assertEqual(c.get(reverse("rollover")).status_code, 403)
        Group.objects.get(name="Acc").permissions.add(*perms("core.rollover_students"))
        self.assertEqual(self.login(self.uar).get(reverse("rollover")).status_code, 200)


class StudentFormTests(World):
    def form_data(self, **kw):
        d = {"full_name": "New Kid", "grade": self.g1.pk, "section": self.ar.pk, "enrollment_date": TODAY.isoformat(),
             "status": "active", "base_tuition": "100", "discount": "0", "bus_fee": "0", "term": self.term.pk,
             "academic_year": self.year.pk}
        d.update(kw)
        return d

    def test_next_code(self):
        self.assertEqual(next_code(), "A3")                    # prefix + max + 1
        Student.objects.create(code="41", full_name="n", grade=self.g1, section=self.ar, enrollment_date=TODAY, term=self.term)
        self.assertEqual(next_code(), "42")                    # numeric numbers win
        Student.objects.all().delete() if not Payment.objects.exists() else None

    def test_next_code_empty_table(self):
        Payment.objects.all().delete()
        Student.objects.all().delete()
        self.assertEqual(next_code(), "1")

    def test_new_student_defaults_and_optional_guardian(self):
        c = self.login(self.admin)
        r = c.get(reverse("student_new"))
        f = r.context["form"]
        self.assertEqual(f.initial["code"], "A3")
        self.assertEqual(f.fields["section"].initial, Section.default().pk)
        self.assertFalse(f.fields["guardian_name"].required)
        self.assertNotIn('name="guardian_phone" maxlength="30" required', r.content.decode())
        r = c.post(reverse("student_new"), self.form_data(code="A3", code_suggested="A3"))
        self.assertEqual(r.status_code, 302)
        s = Student.objects.get(code="A3")
        self.assertEqual(s.guardian_name, "")

    def test_suggested_number_taken_meanwhile_gets_next(self):
        c = self.login(self.admin)
        Student.objects.create(code="A3", full_name="other user", grade=self.g1, section=self.ar, enrollment_date=TODAY, term=self.term)
        r = c.post(reverse("student_new"), self.form_data(code="A3", code_suggested="A3"))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Student.objects.filter(code="A4", full_name="New Kid").exists())

    def test_typed_duplicate_number_rejected(self):
        c = self.login(self.admin)
        r = c.post(reverse("student_new"), self.form_data(code="A1", code_suggested="A3"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("code", r.context["form"].errors)

    def test_required_fields_setting(self):
        required.save({"student": ["section", "enrollment_date", "guardian_phone", "bus_number"], "receipt": ["receipt_book", "receipt_no"]})
        c = self.login(self.admin)
        r = c.get(reverse("student_new"))
        self.assertTrue(r.context["form"].fields["guardian_phone"].required)
        self.assertContains(r, 'required id="id_guardian_phone"')
        r = c.post(reverse("student_new"), self.form_data(code="", guardian_phone=""))
        self.assertIn("guardian_phone", r.context["form"].errors)
        r = c.post(reverse("student_new"), self.form_data(code="", guardian_phone="0100", bus_enabled="on", bus_fee="10"))
        self.assertIn("bus_number", r.context["form"].errors)
        r = c.post(reverse("student_new"), self.form_data(code="", guardian_phone="0100"))
        self.assertEqual(r.status_code, 302, r.context and r.context["form"].errors)
        self.assertTrue(Student.objects.filter(code="A3").exists())          # empty number = automatic
        # receipt: method optional -> first cash method
        r = c.post(reverse("payment_new"), {"student": "A1", "date": TODAY.isoformat(), "receipt_book": self.book_ar.pk,
                                           "receipt_no": 80, f"amt_{self.tuition.pk}": "5"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Payment.objects.get(receipt_no=80).method, self.cash)
        # make the reference required
        required.save({"receipt": ["reference", "method", "receipt_book", "receipt_no"], "student": list(required.defaults("student"))})
        r = c.post(reverse("payment_new"), {"student": "A1", "date": TODAY.isoformat(), "method": self.cash.pk,
                                           "receipt_book": self.book_ar.pk, "receipt_no": 81, f"amt_{self.tuition.pk}": "5"})
        self.assertIn("reference", r.context["form"].errors)
        # receipt book + number optional -> the user's book and its next number
        required.save({"receipt": [], "student": []})
        r = c.post(reverse("payment_new"), {"student": "A1", "date": TODAY.isoformat(), f"amt_{self.tuition.pk}": "5"})
        self.assertEqual(r.status_code, 302)

    def test_settings_tab(self):
        c = self.login(self.admin)
        self.assertEqual(c.get(reverse("settings", args=["required_fields"])).status_code, 200)
        c.post(reverse("settings", args=["required_fields"]), {"student": ["guardian_name"], "receipt": ["notes"],
                                                               "default_section": self.en.pk})
        self.assertEqual(required.required("student"), {"full_name", "grade", "guardian_name"})
        self.assertIn("notes", required.required("receipt"))
        self.assertIn("allocations", required.required("receipt"))              # locked
        self.assertEqual(Section.default(), self.en)
        self.assertEqual(self.login(self.uar).get(reverse("settings", args=["required_fields"])).status_code, 403)

    def test_sorting(self):
        Student.objects.create(code="A10", full_name="Aaa", grade=self.g2, section=self.ar, enrollment_date=TODAY, term=self.term)
        c = self.login(self.admin)
        codes = lambda q: [r["student"].code for r in c.get(reverse("student_list") + q).context["rows"]]
        self.assertEqual(codes("?sort=code"), ["A1", "A2", "A10", "E1"])
        self.assertEqual(codes("?sort=-code"), ["E1", "A10", "A2", "A1"])
        self.assertEqual(codes("?sort=name")[0], "A10")
        self.assertEqual(codes(f"?sort=code&section={self.ar.pk}"), ["A1", "A2", "A10"])    # works with filters

    def test_sidebar_order(self):
        html = self.login(self.admin).get(reverse("dashboard")).content.decode()
        pos = [html.index(f'href="{reverse(n)}"') for n in ("student_list", "payment_list", "expense_page", "bus_review", "cashbox_list")]
        self.assertEqual(pos, sorted(pos))
        self.assertLess(pos[-1], html.index(f'href="{reverse("book_list")}"'))


class ExcelLedgerTests(RolloverBase):
    def test_full_export_import_roundtrip_with_term_ledgers(self):
        from core.excel import export_all, run_import
        self.roll("fees", grade=[str(self.g1.pk)])
        self.roll("shared", grade=[str(self.g2.pk)])
        n1 = Student.objects.get(code="A1", term=self.term2)
        self.pay(n1, self.book_ar, 90, D("1234"), self.cash, self.uar)
        before = {(s.code, s.term_id): r for s, r in ((r["student"], r["balance"]) for r in S.student_balances(Student.objects.all()))}
        links = StudentTermLink.objects.count()
        buf = BytesIO(); export_all().save(buf); buf.seek(0)
        # wipe the money and students, then import
        PaymentAllocation.objects.all().delete(); Payment.objects.all().delete(); StudentCharge.objects.all().delete()
        StudentTermLink.objects.all().delete(); Student.objects.all().update(rolled_from=None); Student.objects.all().delete()
        res = run_import(buf, "full", self.admin)
        self.assertFalse(res.errors, res.errors[:5])
        after = {(s.code, s.term_id): r for s, r in ((r["student"], r["balance"]) for r in S.student_balances(Student.objects.all()))}
        self.assertEqual(before, after)
        self.assertEqual(StudentTermLink.objects.count(), links)
