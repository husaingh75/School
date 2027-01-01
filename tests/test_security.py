"""Sign-in throttling, forced password change, idle timeout, upload validation, auditor is read-only."""
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

<<<<<<< HEAD
from core import appearance
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
from core.models import AuditLog, SchoolSettings, UserAccess
from finance.models import Expense
from .base import World, TODAY


class Security(World):
    def test_login_throttle(self):
<<<<<<< HEAD
        SchoolSettings.objects.update_or_create(pk=1, defaults={"login_lockout": True})
        appearance.invalidate()
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        for _ in range(5):
            self.client.post(reverse("login"), {"username": "uar", "password": "wrong"})
        r = self.client.post(reverse("login"), {"username": "uar", "password": "x"})
        self.assertEqual(r.status_code, 429)
        self.assertTrue(AuditLog.objects.filter(action="login_failed").exists())

    def test_login_ok_and_history(self):
        r = self.client.post(reverse("login"), {"username": "uar", "password": "x"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(AuditLog.objects.filter(action="login", username="uar").exists())

    def test_forced_password_change(self):
        UserAccess.objects.filter(user=self.uar).update(must_change_password=True)
        c = self.login(self.uar)
        r = c.get(reverse("student_list"))
        self.assertRedirects(r, reverse("profile"))
        c.post(reverse("profile"), {"action": "password", "old_password": "x", "new_password1": "Str0ng-pass-2026", "new_password2": "Str0ng-pass-2026"})
        self.assertFalse(UserAccess.objects.get(user=self.uar).must_change_password)
        self.assertEqual(c.get(reverse("student_list")).status_code, 200)

    def test_idle_timeout(self):
        SchoolSettings.load(); SchoolSettings.objects.filter(pk=1).update(session_timeout=1)
        c = self.login(self.uar)
        c.get(reverse("dashboard"))
        s = c.session; s["last_seen"] = s["last_seen"] - 120; s.save()
        r = c.get(reverse("dashboard"))
        self.assertRedirects(r, reverse("login"), fetch_redirect_response=False)

    def test_upload_rejects_non_documents(self):
        c = self.login(self.admin)
        bad = SimpleUploadedFile("x.pdf", b"MZ\x90\x00 not a pdf", content_type="application/pdf")
        c.post(reverse("expense_page"), {"category": self.salaries.pk, "item": "", "method": self.bank.pk, "cashbox": self.bank_box.pk,
                                         "date": str(TODAY), "amount": "33", "attachment": bad})
        self.assertFalse(Expense.objects.filter(amount=33).exists())

    def test_auditor_is_read_only(self):
        from django.core.management import call_command
        from io import StringIO
        call_command("seed", stdout=StringIO())
        aud = User.objects.create_user("aud", password="x")
        aud.groups.add(__import__("django.contrib.auth.models", fromlist=["Group"]).Group.objects.get(name="Auditor"))
        c = self.login(aud)
        self.assertEqual(c.get(reverse("payment_list")).status_code, 200)
        self.assertEqual(c.get(reverse("audit_log")).status_code, 200)
        self.assertEqual(c.get(reverse("payment_new")).status_code, 403)
        r = c.post(reverse("expense_page"), {"category": self.salaries.pk, "amount": "5", "date": str(TODAY)})
        self.assertEqual(r.status_code, 403)

    def test_integrity_command(self):
        from django.core.management import call_command
        from io import StringIO
        out = StringIO()
        call_command("check_integrity", stdout=out)
        self.assertIn("0 error(s)", out.getvalue())
