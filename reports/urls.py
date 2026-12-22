from django.urls import path
from . import views

urlpatterns = [
    path("summary/<str:kind>/", views.summary_report, name="summary_report"),
    path("arrears/", views.arrears_report, name="arrears_report"),
    path("grades/", views.grade_summary_report, name="grade_summary"),
    path("financial/<str:kind>/", views.financial_report, name="financial_report"),
]
