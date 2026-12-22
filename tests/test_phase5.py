"""Phase 5: separate bus discount, per-user menu colour themes, uploaded fonts."""
from datetime import timedelta
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from core import appearance
from core.models import CustomFont, SchoolSettings, UserPreference
from finance import services as S
from students.models import Student
from .base import D, TODAY, World

TTF = b"\x00\x01\x00\x00" + b"\x00" * 200


class BusDiscountTests(World):
    def test_balance_and_statement(self):
        s = self.s2                        # tuition 8000 - 500, bus 2000, paid 1000 on bus
        before = S.student_balances([s])[0]["balance"]
        Student.objects.filter(pk=s.pk).update(bus_discount=D("300"))
        s.refresh_from_db()
        r = S.student_balances([s])[0]
        self.assertEqual(r["balance"], before - D("300"))
        self.assertEqual(r["bus"], D("1700"))
        self.assertEqual(r["tuition"], D("7500"))
        self.assertEqual((r["tuition_discount"], r["bus_discount"], r["discount"]), (D("500"), D("300"), D("800")))
        rows, tot = S.statement(s)
        self.assertEqual(tot["balance"], r["balance"])
        self.assertEqual(tot["discount"], D("800"))
        self.assertEqual(D(S.category_dues([s])[s.pk][str(self.bus.pk)]), D("700"))
        self.assertEqual(S.bus_rows([s])[0]["remaining"], D("700"))
        # bus off -> no bus discount
        Student.objects.filter(pk=s.pk).update(bus_enabled=False)
        s.refresh_from_db()
        self.assertEqual(s.bus_discount_due, 0)

    def test_form_validation_and_list_export(self):
        c = self.login(self.admin)
        data = {"code": "A2", "full_name": "x", "grade": self.g2.pk, "section": self.ar.pk, "enrollment_date": TODAY.isoformat(),
                "status": "active", "base_tuition": "8000", "discount": "500", "bus_enabled": "on", "bus_fee": "2000",
                "bus_discount": "2500", "bus_start_date": TODAY.isoformat(), "term": self.term.pk, "academic_year": self.year.pk}
        r = c.post(reverse("student_edit", args=[self.s2.pk]), data)
        self.assertIn("bus_discount", r.context["form"].errors)
        data["bus_discount"] = "250"
        self.assertEqual(c.post(reverse("student_edit", args=[self.s2.pk]), data).status_code, 302)
        self.s2.refresh_from_db()
        self.assertEqual(self.s2.bus_discount, D("250"))
        self.assertEqual(c.get(reverse("student_list") + "?export=xlsx").status_code, 200)
        self.assertEqual(c.get(reverse("student_statement", args=[self.s2.pk])).status_code, 200)

    def test_excel_roundtrip(self):
        from core.excel import export_all, run_import
        Student.objects.filter(pk=self.s2.pk).update(bus_discount=D("150"))
        buf = BytesIO(); export_all().save(buf); buf.seek(0)
        Student.objects.filter(pk=self.s2.pk).update(bus_discount=0)
        self.assertFalse(run_import(buf, "full", self.admin).errors)
        self.s2.refresh_from_db()
        self.assertEqual(self.s2.bus_discount, D("150"))


class ThemeTests(World):
    def test_preset_and_custom(self):
        c = self.login(self.uar)
        self.assertContains(c.get(reverse("profile")), "--side-bg:#163a5a")       # default navy
        c.post(reverse("profile"), {"action": "theme", "palette": "green"})
        self.assertContains(c.get(reverse("dashboard")), "--side-bg:#14532d")
        c.post(reverse("profile"), {"action": "theme", "palette": "custom", "side_bg": "#112233", "side_text": "#eeeeee", "accent": "#ff0000"})
        self.assertContains(c.get(reverse("dashboard")), "--side-bg:#112233")
        # invalid colour (CSS injection attempt) is refused
        c.post(reverse("profile"), {"action": "theme", "palette": "custom", "side_bg": "red;}body{x", "side_text": "#eeeeee", "accent": "#ff0000"})
        self.assertEqual(UserPreference.objects.get(user=self.uar).side_bg, "#112233")
        # other users keep their own theme
        self.assertContains(self.login(self.uen).get(reverse("dashboard")), "--side-bg:#163a5a")


class FontTests(World):
    def upload(self, content, name="f.ttf"):
        return self.login(self.admin).post(reverse("settings", args=["appearance"]),
                                           {"action": "font_upload", "name": "My Font", "file": SimpleUploadedFile(name, content)})

    def test_upload_use_and_serve(self):
        self.upload(TTF)
        f = CustomFont.objects.get()
        self.assertEqual(f.fmt, "truetype")
        appearance.invalidate()
        self.assertIn((f"cf{f.pk}", "My Font"), appearance.font_choices())
        s = SchoolSettings.load(); s.system_font = f.key; s.save()
        appearance.invalidate()
        html = self.login(self.uar).get(reverse("dashboard")).content.decode()
        self.assertIn(f'"SchoolFont{f.pk}"', html)
        self.assertIn(reverse("custom_font", args=[f.pk]), html)
        r = self.client.get(reverse("custom_font", args=[f.pk]))
        self.assertEqual(r.content, TTF)
        self.assertEqual(r["Content-Type"], "font/ttf")
        # deleting the font falls back to the default font
        self.login(self.admin).post(reverse("settings", args=["appearance"]), {"action": "font_delete", "font": f.pk})
        appearance.invalidate()
        self.assertNotIn("SchoolFont", self.login(self.uar).get(reverse("dashboard")).content.decode())

    def test_rejects_bad_files(self):
        self.upload(b"<script>alert(1)</script>", "evil.ttf")
        self.upload(TTF, "font.exe")
        self.upload(b"\x00\x01\x00\x00" + b"0" * (5 * 1024 * 1024 + 1))
        self.assertFalse(CustomFont.objects.exists())

    def test_needs_settings_permission(self):
        r = self.login(self.uar).post(reverse("settings", args=["appearance"]),
                                      {"action": "font_upload", "name": "x", "file": SimpleUploadedFile("f.ttf", TTF)})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(CustomFont.objects.exists())
