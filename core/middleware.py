"""Cross-cutting request handling: audit context, idle sign-out, forced password change, automatic daily backup."""
import time
from datetime import date

from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.utils.translation import gettext as _

from . import audit

OPEN_PATHS = ("/static/", "/logout/", "/login/", "/account/", "/i18n/", "/theme/")


class AccountMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        audit.set_request(request)
        try:
            user = getattr(request, "user", None)
            if user is not None and user.is_authenticated:
                r = self._idle(request) or self._password(request)
                if r:
                    return r
                self._auto_backup()
            return self.get_response(request)
        finally:
            audit.set_request(None)

    def _idle(self, request):
        from .models import SchoolSettings
        from . import appearance
        minutes = appearance.get().get("session_timeout", 0)
        now = int(time.time())
        last = request.session.get("last_seen")
        request.session["last_seen"] = now
        if minutes and last and now - last > minutes * 60:
            logout(request)
            messages.info(request, _("You were signed out after a period of inactivity."))
            return redirect("login")
        return None

    def _password(self, request):
        if request.path.startswith(OPEN_PATHS):
            return None
        acc = getattr(request.user, "access", None) if hasattr(request.user, "access") else None
        if acc is not None and acc.must_change_password:
            messages.warning(request, _("Please change your password before continuing."))
            return redirect("profile")
        return None

    def _auto_backup(self):
        from . import appearance, backup
        a = appearance.get()
        if not a.get("auto_backup") or not backup.is_sqlite():
            return
        today = date.today().isoformat()
        if _state.get("day") == today:
            return
        _state["day"] = today
        try:
            backup.auto_backup(a.get("backup_keep", 14))
        except Exception:          # never break a page because of a backup problem
            pass


_state = {}
