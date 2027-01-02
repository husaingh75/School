from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils.translation import override

from finance import services
from finance.models import (Account, Invoice, InvoiceNote, InvoiceSettlement, Party, PartyPayment,
                            RevenueEntry, RevenueSource)
from reports import services as report_services
from .base import D, TODAY, World, perms


class AccountingTests(World):
    def test_other_revenue_updates_cashbox_day_sheet_and_income_statement(self):
        source = RevenueSource.objects.create(name="مقصف", name_en="Canteen")
        with override("ar"):
            self.assertEqual(str(source), "مقصف")
        with override("en"):
            self.assertEqual(str(source), "Canteen")
        before = services.cashbox_balance(self.bank_box)
        entry = RevenueEntry.objects.create(date=TODAY, source=source, method=self.bank, cashbox=self.bank_box,
                                            amount=D("125.50"), created_by=self.admin)

        self.assertEqual(services.cashbox_balance(self.bank_box), before + D("125.50"))
        sheet = services.day_sheet(self.bank_box, TODAY)
        self.assertEqual(sheet["flows"]["other_revenues"], D("125.50"))
        results = report_services.financial(TODAY, TODAY, "day")
        self.assertEqual(results["income"], D("9125.50"))
        self.assertEqual(results["net"], D("7725.50"))
        self.assertEqual(results["other_income_by_source"], [(source, D("125.50"))])
        daily = report_services.summary(TODAY, TODAY, "", "", "none",
                                        other_revenues=RevenueEntry.objects.all())
        self.assertEqual(daily["other_total"], D("125.50"))
        self.assertEqual(daily["other_by_source"][0]["source_id"], source.pk)
        self.client.force_login(self.admin)
        self.client.cookies["django_language"] = "ar"
        response = self.client.get(reverse("summary_report", args=["daily"]), {"date": TODAY.isoformat()})
        self.assertContains(response, "مقصف")
        self.assertNotContains(response, "Canteen")
        self.client.cookies["django_language"] = "en"
        response = self.client.get(reverse("summary_report", args=["daily"]), {"date": TODAY.isoformat()})
        self.assertContains(response, "Canteen")
        self.assertNotContains(response, "مقصف")
        response = self.client.post(f"{reverse('revenue_entries')}?edit={entry.pk}", {
            "date": TODAY.isoformat(), "source": source.pk, "method": self.bank.pk, "cashbox": self.bank_box.pk,
            "amount": "200.00", "reference": "revised", "notes": "",
        })
        self.assertEqual(response.status_code, 302)
        entry.refresh_from_db()
        self.assertEqual(entry.amount, D("200.00"))
        self.assertEqual(services.cashbox_balance(self.bank_box), before + D("200.00"))

    def test_creditor_collection_and_notes_reconcile_party_and_invoice(self):
        party = Party.objects.create(name="External customer", party_type=Party.Kind.CREDITOR)
        invoice = Invoice.objects.create(
            party=party, direction=Invoice.Direction.RECEIVABLE, date=TODAY,
            total_amount=D("500.00"), created_by=self.admin)
        payment = PartyPayment.objects.create(
            party=party, date=TODAY, method=self.bank, cashbox=self.bank_box,
            amount=D("200.00"), created_by=self.admin)
        InvoiceSettlement.objects.create(invoice=invoice, party_payment=payment, amount=D("150.00"))
        invoice.refresh_status()
        note = InvoiceNote.objects.create(party=party, invoice=invoice, kind=InvoiceNote.Kind.CREDIT,
                                          date=TODAY, amount=D("100.00"), reason="Discount")
        invoice.refresh_status()

        self.assertEqual(invoice.remaining, D("250.00"))
        self.assertEqual(invoice.status, Invoice.Status.PARTIAL)
        self.assertEqual(party.balance, D("200.00"))  # 500 invoice - 100 note - 200 collected
        self.client.force_login(self.admin)
        response = self.client.get(reverse("party_balances_report"), {
            "from": TODAY.isoformat(), "to": TODAY.isoformat()})
        row = next(row for row in response.context["rows"] if row.pk == party.pk)
        self.assertEqual(row.period_receivables, D("500.00"))
        self.assertEqual(row.period_notes, D("-100.00"))
        self.assertEqual(row.period_collections, D("200.00"))
        self.assertEqual(row.balance_at_end, D("200.00"))
        response = self.client.post(f"{reverse('invoice_notes')}?edit={note.pk}", {
            "party": party.pk, "invoice": invoice.pk, "direction": "", "kind": InvoiceNote.Kind.CREDIT,
            "date": TODAY.isoformat(), "amount": "80.00", "account": "", "reason": "Revised discount",
        })
        self.assertEqual(response.status_code, 302)
        invoice.refresh_from_db()
        self.assertEqual(invoice.remaining, D("270.00"))
        self.assertEqual(party.balance, D("220.00"))
        response = self.client.post(reverse("invoice_note_delete", args=[note.pk]))
        self.assertEqual(response.status_code, 302)
        invoice.refresh_from_db()
        self.assertEqual(invoice.remaining, D("350.00"))

    def test_expense_link_limits_payment_to_open_payable_invoice(self):
        self.client.force_login(self.admin)
        party = Party.objects.create(name="Supplier", party_type=Party.Kind.DEBTOR)
        invoice = Invoice.objects.create(
            party=party, direction=Invoice.Direction.PAYABLE, date=TODAY,
            total_amount=D("300.00"), created_by=self.admin)
        response = self.client.post(reverse("expense_page"), {
            "date": TODAY.isoformat(), "category": self.transport.pk, "item": self.diesel.pk,
            "method": self.cash.pk, "cashbox": self.till_ar.pk, "amount": "100.00",
            "party_invoice": invoice.pk, "description": "Supplier invoice payment",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(invoice.settlements.count(), 1)
        invoice.refresh_from_db()
        self.assertEqual(invoice.remaining, D("200.00"))
        self.assertEqual(invoice.status, Invoice.Status.PARTIAL)
        self.assertEqual(party.balance, D("-200.00"))

        response = self.client.post(reverse("expense_page"), {
            "date": TODAY.isoformat(), "category": self.transport.pk, "item": self.diesel.pk,
            "method": self.cash.pk, "cashbox": self.till_ar.pk, "amount": "250.00",
            "party_invoice": invoice.pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(invoice.expense_settlements.count(), 1)

    def test_sensitive_dashboard_and_report_data_require_explicit_permission(self):
        user = self.uar
        user.groups.clear()
        user.user_permissions.add(*perms("core.dash_cashboxes", "reports.view_report_financial"))
        self.client.force_login(user)
        from core.dashboard import WIDGET_KEYS, allowed
        self.assertNotIn(WIDGET_KEYS["cashboxes"], allowed(user))
        response = self.client.get(reverse("financial_report", args=["monthly"]))
        self.assertEqual(response.status_code, 403)

    def test_own_cashbox_permission_excludes_schoolwide_balance_and_totals(self):
        user = self.uar
        user.groups.clear()
        user.user_permissions.add(*perms("core.view_balances", "core.view_own_cashbox_balances",
                                        "reports.view_report_account_ledger", "finance.view_account"))
        self.till_ar.users.add(user)
        ar_account = Account.objects.create(code="C-AR", name="AR cash", account_type=Account.Type.ASSET)
        en_account = Account.objects.create(code="C-EN", name="EN cash", account_type=Account.Type.ASSET)
        self.till_ar.account = ar_account
        self.till_ar.save(update_fields=["account"])
        self.till_en.account = en_account
        self.till_en.save(update_fields=["account"])
        self.client.force_login(user)
        response = self.client.get(reverse("balances"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Assigned cashbox balances")
        self.assertNotContains(response, "Total of active cashboxes")
        self.assertNotContains(response, str(self.till_en))
        response = self.client.get(reverse("account_ledger_report"))
        self.assertEqual(response.status_code, 200)
        account_ids = {row["account"].pk for row in response.context["rows"]}
        self.assertIn(ar_account.pk, account_ids)
        self.assertNotIn(en_account.pk, account_ids)
        response = self.client.get(reverse("account_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AR cash")
        self.assertNotContains(response, "EN cash")

    def test_accounting_lists_render_and_export(self):
        self.client.force_login(self.admin)
        for name in ("account_list", "revenue_sources", "revenue_entries", "party_list", "invoice_list",
                     "invoice_notes", "party_collections"):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
                self.assertEqual(self.client.get(reverse(name), {"export": "xlsx"}).status_code, 200)

    def test_invoice_upload_is_validated_and_accessible(self):
        self.client.force_login(self.admin)
        party = Party.objects.create(name="Customer", party_type=Party.Kind.CREDITOR)
        upload = SimpleUploadedFile("invoice.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        response = self.client.post(reverse("invoice_list"), {
            "party": party.pk, "direction": Invoice.Direction.RECEIVABLE, "date": TODAY.isoformat(),
            "due_date": "", "description": "Books", "account": "", "total_amount": "25.00", "notes": "",
            "attachment": upload,
        })
        self.assertEqual(response.status_code, 302)
        invoice = Invoice.objects.get(party=party)
        attachment = invoice.attachments.get()
        response = self.client.get(reverse("invoice_attachment_view", args=[invoice.pk, attachment.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"%PDF-1.4 test")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        invalid = SimpleUploadedFile("malicious.txt", b"not a document", content_type="text/plain")
        response = self.client.post(reverse("invoice_list"), {
            "party": party.pk, "direction": Invoice.Direction.RECEIVABLE, "date": TODAY.isoformat(),
            "due_date": "", "description": "Books", "account": "", "total_amount": "25.00", "notes": "",
            "attachment": invalid,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Invoice.objects.filter(party=party).count(), 1)

    def test_statement_whatsapp_links_use_guardian_phone(self):
        self.s1.guardian_phone = "+20 (10) 1234-5678"
        self.s1.guardian_name = "Guardian"
        self.s1.save(update_fields=["guardian_phone", "guardian_name"])
        self.client.force_login(self.admin)
        for name, args in (("student_statement", [self.s1.pk]), ("student_annual", [self.s1.pk])):
            with self.subTest(statement=name):
                response = self.client.get(reverse(name, args=args))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "https://wa.me/201012345678?text=")
