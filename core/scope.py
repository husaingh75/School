"""Section scoping: the ONE place that decides which sections (and therefore which students, receivables,
expenses, cashboxes…) a user may see or post to. Every list, report, export, import and JSON endpoint goes
through `restrict()` (directly or via the `for_user()` queryset methods on the models), so it cannot be forgotten.

Rules
* superusers and users/roles with "All sections" see everything;
* otherwise the user sees the union of the sections granted to the user and to the user's roles;
* the hide year/term/section switches are the OR of the user's switch and the switches of the user's roles.
"""
from django.db.models import Q
from django.http import Http404

_ATTR = "_scope_cache"


def access(user):
    """-> dict(all, ids, hide_year, hide_term, hide_section, default_section). Cached on the user object per request."""
    if user is None:
        return {"all": True, "ids": set(), "hide_year": False, "hide_term": False, "hide_section": False, "default_section": None}
    cached = getattr(user, _ATTR, None)
    if cached is not None:
        return cached
    a = {"all": False, "ids": set(), "hide_year": False, "hide_term": False, "hide_section": False, "default_section": None}
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        pass
    else:
        from .models import UserAccess, RoleAccess
        ua = UserAccess.objects.filter(user=user).prefetch_related("sections").first()
        rows = list(RoleAccess.objects.filter(group__user=user).prefetch_related("sections"))
        if ua:
            rows.append(ua)
            a["default_section"] = ua.default_section_id
        for r in rows:
            a["all"] |= r.all_sections
            a["ids"] |= {s.pk for s in r.sections.all()}
            for k in ("hide_year", "hide_term", "hide_section"):
                a[k] |= getattr(r, k)
        if user.is_superuser:
            a.update(all=True, hide_year=False, hide_term=False, hide_section=False)
    setattr(user, _ATTR, a)
    return a


def clear(user):
    if user is not None and hasattr(user, _ATTR):
        delattr(user, _ATTR)


def allowed_ids(user):
    """None = every section, otherwise the set of section ids the user may see."""
    a = access(user)
    return None if a["all"] else set(a["ids"])


def restrict(qs, user, path, include_null=False):
    """Filter any queryset to the user's sections. `path` is the lookup from the model to Section,
    e.g. "section", "student__section", "payment__student__section"."""
    ids = allowed_ids(user)
    if ids is None:
        return qs
    cond = Q(**{f"{path}__in": ids})
    if include_null:
        cond |= Q(**{f"{path}__isnull": True})
    return qs.filter(cond)


def sections_for(user, active_only=False):
    from .models import Section
    qs = Section.objects.all()
    if active_only:
        qs = qs.filter(is_active=True)
    ids = allowed_ids(user)
    return qs if ids is None else qs.filter(pk__in=ids)


def can_use_section(user, section_id, allow_null=False):
    if section_id in (None, ""):
        return allow_null
    ids = allowed_ids(user)
    return ids is None or int(section_id) in ids


def ensure_section(user, section_id, allow_null=False):
    """404 (not 403) so that ids of other sections' records are not even confirmed to exist."""
    if not can_use_section(user, section_id, allow_null):
        raise Http404


def cashboxes_for(user, active_only=False):
    """Cashboxes a user may see: all for all-section users; otherwise the boxes the user is responsible for
    plus boxes tagged with one of the user's sections (shared boxes hold other sections' money, so they stay hidden)."""
    from .models import Cashbox
    qs = Cashbox.objects.all()
    if active_only:
        qs = qs.filter(is_active=True)
    ids = allowed_ids(user)
    if ids is None:
        return qs
    return qs.filter(Q(users=user) | Q(section__in=ids)).distinct()


def cashboxes_with_balance_access(user, active_only=False):
    """Cashboxes whose balances the user may see; own-only access excludes section/shared boxes."""
    from .models import Cashbox
    qs = Cashbox.objects.all()
    if active_only:
        qs = qs.filter(is_active=True)
    if user.has_perm("core.view_cashbox_balances"):
        return qs if allowed_ids(user) is None else cashboxes_for(user, active_only=active_only)
    if user.has_perm("core.view_own_cashbox_balances"):
        return qs.filter(users=user)
    return Cashbox.objects.none()


def multi_section(user):
    """True when the user should get a Section filter (more than one visible section and not hidden)."""
    a = access(user)
    return not a["hide_section"] and sections_for(user).count() > 1
