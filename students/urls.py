from django.urls import path
from . import views, views_rollover
<<<<<<< HEAD
from .details_report import student_details
from .profile_report import student_profile
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39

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
<<<<<<< HEAD
    path("details/", student_details, name="student_details"),
    path("<int:pk>/details/", student_profile, name="student_profile"),
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
]
