"""Section scoping (B1), hidden year/term/section (B2) and dashboard widget permissions (B3)."""
import io

from django.urls import reverse
from openpyxl import load_workbook

from core import permissions
from finance.models import Payment
from .base import World, perms


def xlsx_text(resp):
    wb = load_workbook(io.BytesIO(resp.content))
    return " ".join(str(c) for ws in wb.worksheets for row in ws.iter_rows(values_only=True) for c in row if c is not None)


class Scoping(World):
    def test_lists_show_only_own_section(self):
        c = self.login(self.uar)
        r = c.get(reverse("student_list"))
        self.assertContains(r, "Student A1")
        self.assertNotContains(r, "Student E1")
        r = c.get(reverse("payment_list"))
        codes = {p.student.code for p in r.context["payments"].object_list}
        self.assertEqual(codes, {"A1", "A2"})

    def test_direct_urls_of_other_section_are_404(self):
        c = self.login(self.uar)
        self.assertEqual(c.get(reverse("student_statement", args=[self.s3.pk])).status_code, 404)
        self.assertEqual(c.get(reverse("student_edit", args=[self.s3.pk])).status_code, 404)
        self.assertEqual(c.get(reverse("payment_detail", args=[self.p3.pk])).status_code, 404)
        self.assertEqual(c.get(reverse("day_sheet", args=[self.till_en.pk])).status_code, 404)
        self.assertEqual(c.get(reverse("student_statement", args=[self.s1.pk])).status_code, 200)

    def test_reports_and_exports_are_scoped(self):
        c = self.login(self.uar)
        r = c.get(reverse("arrears_report"))
        self.assertEqual({x["student"].code for x in r.context["rows"]}, {"A1", "A2"})
        r = c.get(reverse("grade_summary"))
        self.assertEqual(r.context["tot"]["students"], 2)
        txt = xlsx_text(c.get(reverse("student_list"), {"export": "xlsx"}))
        self.assertIn("A1", txt)
        self.assertNotIn("E1", txt)
        txt = xlsx_text(c.get(reverse("payment_list"), {"export": "xlsx"}))
        self.assertNotIn("Student E1", txt)
        r = c.get(reverse("financial_report", args=["yearly"]))
        self.assertEqual(r.context["data"]["income"], 4000)
        # a section the user does not have is ignored, not obeyed
        r = c.get(reverse("arrears_report"), {"section": self.en.pk})
        self.assertNotIn("E1", {x["student"].code for x in r.context["rows"]})

    def test_dashboard_json_is_scoped(self):
        c = self.login(self.uar)
        d = c.get(reverse("dashboard_widget", args=["debtors"])).json()
        names = [row["cells"][0] for row in d["rows"]]
        self.assertIn("Student A1", names)
        self.assertNotIn("Student E1", names)
        d = c.get(reverse("dashboard_widget", args=["cashboxes"])).json()
        labels = [i["label"] for i in d["items"]]
        self.assertIn("Till AR", labels)
        self.assertNotIn("Till EN", labels)

    def test_widget_permission_and_overrides(self):
        c = self.login(self.uar)
        self.assertEqual(c.get(reverse("dashboard_widget", args=["bus_summary"])).status_code, 403)
        self.assertEqual(c.get(reverse("dashboard_widget", args=["kpis"])).status_code, 200)
        permissions.set_widget_overrides(self.uar, {"core.dash_kpis": "deny", "core.dash_bus_summary": "allow"})
        c = self.login(type(self.uar).objects.get(pk=self.uar.pk))
        self.assertEqual(c.get(reverse("dashboard_widget", args=["kpis"])).status_code, 403)
        self.assertEqual(c.get(reverse("dashboard_widget", args=["bus_summary"])).status_code, 200)
        r = c.get(reverse("dashboard"))
        keys = [w["key"] for w in r.context["widgets"]]
        self.assertNotIn("kpis", keys)
        self.assertIn("bus_summary", keys)

    def test_cannot_post_into_other_section(self):
        c = self.login(self.uar)
        data = {"code": "X9", "full_name": "Intruder", "grade": self.g1.pk, "section": self.en.pk, "enrollment_date": "2026-09-01",
                "guardian_name": "G", "guardian_phone": "1", "status": "active", "base_tuition": "0", "discount": "0", "bus_fee": "0"}
        c.post(reverse("student_new"), data)
        from students.models import Student
        self.assertFalse(Student.objects.filter(code="X9", section=self.en).exists())

    def test_admin_sees_all(self):
        r = self.login(self.admin).get(reverse("student_list"))
        self.assertContains(r, "Student E1")
        self.assertContains(r, "Student A1")


class HiddenSwitches(World):
    def test_hidden_user_has_no_selectors_or_columns(self):
        c = self.login(self.uhide)
        r = c.get(reverse("student_list"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertNotIn('name="section"', html)
        self.assertNotIn('name="term"', html)
        self.assertNotIn('name="year"', html)
        r = c.get(reverse("arrears_report"))
        html = r.content.decode()
        self.assertNotIn('name="year"', html)
        self.assertNotIn('name="term"', html)

    def test_hidden_user_forms_still_work(self):
        c = self.login(self.uhide)
        data = {"code": "H1", "full_name": "Hidden add", "grade": self.g1.pk, "enrollment_date": "2026-09-01",
                "guardian_name": "G", "guardian_phone": "1", "status": "active", "base_tuition": "100", "discount": "0", "bus_fee": "0"}
        r = c.post(reverse("student_new"), data)
        self.assertEqual(r.status_code, 302, getattr(r, "context", {}) and r.context.get("form") and r.context["form"].errors)
        from students.models import Student
        s = Student.objects.get(code="H1")
        self.assertEqual(s.section, self.ar)                       # default section applied silently
        self.assertEqual(s.academic_year, self.year)
        self.assertEqual(c.get(reverse("financial_report", args=["monthly"]), {"export": "xlsx"}).status_code, 200)
        self.assertEqual(c.get(reverse("dashboard_widget", args=["kpis"])).status_code, 200)
