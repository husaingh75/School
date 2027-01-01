"""Uploading the browser-tab icon in Settings -> Appearance."""
from django.core.files.uploadedfile import SimpleUploadedFile

from core.models import SiteIcon

from .base import World

HOST = {"HTTP_HOST": "localhost"}
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


class Favicon(World):
    def send(self, user, data, name="i.png"):
        self.login(user)
        return self.client.post("/settings/appearance/", {"action": "icon_upload", "file": SimpleUploadedFile(name, data)}, **HOST)

    def test_upload_show_on_sign_in_page_and_remove(self):
        self.send(self.admin, PNG)
        self.client.logout()
        self.assertContains(self.client.get("/login/", **HOST), 'rel="icon" href="/site-icon/?v=')
        r = self.client.get("/site-icon/", **HOST)
        self.assertEqual((r["Content-Type"], r.content), ("image/png", PNG))
        self.login(self.admin)
        self.client.post("/settings/appearance/", {"action": "icon_delete"}, **HOST)
        self.assertEqual(self.client.get("/site-icon/", **HOST).status_code, 404)

    def test_other_files_and_large_files_are_refused(self):
        self.send(self.admin, b"<svg onload=alert(1)></svg>", "x.png")
        self.send(self.admin, PNG + b"0" * 600_000)
        self.assertFalse(SiteIcon.objects.exists())

    def test_needs_the_settings_permission(self):
        self.assertEqual(self.send(self.uar, PNG).status_code, 403)
        self.assertFalse(SiteIcon.objects.exists())
