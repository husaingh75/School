"""Authentication backend = Django's ModelBackend + per-user explicit DENY overrides.
A permission listed in UserAccess.denied is removed even when a role grants it, so an administrator can hide
one dashboard card (or any screen) from one user without creating a new role. Superusers are unaffected."""
from django.contrib.auth.backends import ModelBackend


class AccessBackend(ModelBackend):
    def get_all_permissions(self, user_obj, obj=None):
        perms = super().get_all_permissions(user_obj, obj)
        if obj is not None or not user_obj.is_active or user_obj.is_anonymous:
            return perms
        if not hasattr(user_obj, "_denied_cache"):
            from .models import UserAccess
            user_obj._denied_cache = set(UserAccess.objects.filter(user=user_obj).values_list("denied", flat=True).first() or [])
        return perms - user_obj._denied_cache if user_obj._denied_cache else perms
