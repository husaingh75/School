from django.urls import path
from . import views, views_rollover

urlpatterns = [
    path("", views.student_list, name="student_list"),
    path("bus/", views.bus_review, name="bus_review"),
    path("new/", views.student_form, name="student_new"),
    path("statements/", views.bulk_statements, name="bulk_statements"),
    path("bulk/preview/", views.bulk_preview, name="bulk_preview"),
    path("bulk/apply/", views.bulk_apply, name="bulk_apply"),
    path("bulk/<int:pk>/undo/", views.bulk_undo, name="bulk_undo"),
    path("<int:pk>/edit/", views.student_form, name="student_edit"),
    path("<int:pk>/delete/", views.student_delete, name="student_delete"),
    path("<int:pk>/statement/", views.student_statement, name="student_statement"),
    path("<int:pk>/annual/", views.student_annual, name="student_annual"),
    path("rollover/", views_rollover.rollover_wizard, name="rollover"),
    path("rollover/<int:pk>/", views_rollover.rollover_detail, name="rollover_detail"),
    path("rollover/<int:pk>/undo/", views_rollover.rollover_undo, name="rollover_undo"),
    path("<int:pk>/charge/add/", views.charge_add, name="charge_add"),
    path("charge/<int:pk>/delete/", views.charge_delete, name="charge_delete"),
]
