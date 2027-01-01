from django.urls import path
from django.contrib.auth import views as auth
from . import views, views_data, views_admin

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
<<<<<<< HEAD
    path("dashboard/layout/", views.dashboard_layout, name="dashboard_layout"),
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    path("dashboard/w/<str:key>/", views.dashboard_widget, name="dashboard_widget"),
    path("login/", views_admin.ThrottledLoginView.as_view(), name="login"),
    path("audit/", views_admin.audit_log, name="audit_log"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("settings/<str:tab>/", views.settings_view, name="settings"),
    path("settings/<str:tab>/<int:pk>/delete/", views.settings_delete, name="settings_delete"),
    path("theme/", views.set_theme, name="set_theme"),
    path("fonts/<int:pk>/", views.custom_font, name="custom_font"),
<<<<<<< HEAD
    path("site-icon/", views.site_icon, name="site_icon"),
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    path("account/", views.profile, name="profile"),
    path("roles/", views.roles_view, name="roles"),
    path("roles/new/", views.role_form, name="role_new"),
    path("roles/<int:pk>/edit/", views.role_form, name="role_edit"),
    path("roles/<int:pk>/delete/", views.role_delete, name="role_delete"),
    path("users/<int:pk>/permissions/", views.user_permissions, name="user_permissions"),
    path("backup/", views.backup_view, name="backup"),
    path("data/", views_data.data_page, name="data"),
    path("data/template/<str:kind>/", views_data.template_download, name="data_template"),
    path("data/export/", views_data.export_full, name="data_export"),
]
