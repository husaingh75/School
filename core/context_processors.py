<<<<<<< HEAD
from .models import SchoolSettings, AcademicYear, AcademicTerm, SiteIcon
=======
from .models import SchoolSettings, AcademicYear, AcademicTerm
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
from . import permissions, appearance, scope


def school(request):
    ctx = {"school": SchoolSettings.load(), "current_year": AcademicYear.current(), "current_term": AcademicTerm.current()}
    theme = request.COOKIES.get("theme", "light")
    pref = None
    if request.user.is_authenticated:
        pref = getattr(request.user, "pref", None) if hasattr(request.user, "pref") else None
        theme = pref.theme if pref else theme
        tabs = permissions.allowed_tabs(request.user)
        ctx["settings_first_tab"] = tabs[0] if tabs else None
        a = scope.access(request.user)
        # ux.hide_* remove selectors, labels and columns; ux.multi_section shows the Section filter
        ctx["ux"] = {"hide_year": a["hide_year"], "hide_term": a["hide_term"], "hide_section": a["hide_section"],
                     "multi_section": scope.multi_section(request.user)}
<<<<<<< HEAD
    icon = SiteIcon.objects.only("updated_at").filter(pk=1).first()
    ctx["icon_version"] = int(icon.updated_at.timestamp() * 1000) if icon else None
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    ctx["theme"] = theme if theme in ("light", "dark") else "light"
    from . import themes
    ctx["theme_css"] = themes.css(pref)
    ctx["font_css"] = appearance.css(appearance.report_key(getattr(request, "resolver_match", None)))
    return ctx
