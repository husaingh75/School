"""Bulk update of students: permission, preview, one transaction, audit record, undo, section scope."""
from decimal import Decimal

from django.urls import reverse

from core.models import AuditLog
from students.models import BulkOperation, Student
from finance.models import StudentCharge
from .base import World, perms, TODAY


class Bulk(World):
    def setUp(self):
        super().setUp()
        self.uar.user_permissions.add(*perms("core.bulk_update_students"))

    def test_requires_permission(self):
        r = self.login(self.uen).post(reverse("bulk_preview"), {"ids": [self.s3.pk], "field": "grade", "value": self.g2.pk})
        self.assertEqual(r.status_code, 403)

    def test_preview_apply_undo(self):
        c = self.login(self.uar)
        r = c.post(reverse("bulk_preview"), {"ids": [self.s1.pk, self.s2.pk, self.s3.pk], "field": "grade", "value": self.g2.pk})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["count"], 1)                  # s2 already G2, s3 is outside the user's section
        self.assertEqual(r.context["selected"], 2)
        r = c.post(reverse("bulk_apply"))
        self.assertEqual(r.status_code, 302)
        self.s1.refresh_from_db(); self.s3.refresh_from_db()
        self.assertEqual(self.s1.grade, self.g2)
        self.assertEqual(self.s3.grade, self.g1)
        op = BulkOperation.objects.get()
        self.assertEqual(op.count, 1)
        self.assertTrue(AuditLog.objects.filter(action="bulk_update").exists())
        c.post(reverse("bulk_undo", args=[op.pk]))
        self.s1.refresh_from_db()
        self.assertEqual(self.s1.grade, self.g1)
        op.refresh_from_db()
        self.assertIsNotNone(op.undone_at)

    def test_all_filtered_scope(self):
        c = self.login(self.uar)
        r = c.post(reverse("bulk_preview"), {"scope": "all", "filters": "", "field": "status", "value": "withdrawn"})
        self.assertEqual(r.context["selected"], 2)
        c.post(reverse("bulk_apply"))
        self.assertEqual(set(Student.objects.filter(status="withdrawn").values_list("code", flat=True)), {"A1", "A2"})

    def test_validation_like_the_form(self):
        c = self.login(self.uar)
        r = c.post(reverse("bulk_preview"), {"ids": [self.s1.pk], "field": "discount", "value": "999999"})
        self.assertEqual(r.context["count"], 0)
        self.assertEqual(r.context["n_errors"], 1)

    def test_bulk_charge(self):
        c = self.login(self.uar)
        c.post(reverse("bulk_preview"), {"ids": [self.s1.pk, self.s2.pk], "field": "add_charge", "category": self.books.pk,
                                         "amount": "150", "date": str(TODAY)})
        c.post(reverse("bulk_apply"))
        self.assertEqual(StudentCharge.objects.filter(category=self.books).count(), 2)
        op = BulkOperation.objects.get()
        c.post(reverse("bulk_undo", args=[op.pk]))
        self.assertEqual(StudentCharge.objects.filter(category=self.books).count(), 0)
