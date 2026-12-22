from django.urls import path
from django.views.generic import RedirectView

from . import views, views_cash

urlpatterns = [
    path("payments/", RedirectView.as_view(pattern_name="payment_list", query_string=True, permanent=True)),   # old bookmarks
    path("books/", views.book_list, name="book_list"),
    path("books/new/", views.book_form, name="book_new"),
    path("books/<int:pk>/edit/", views.book_form, name="book_edit"),
    path("books/<int:pk>/delete/", views.book_delete, name="book_delete"),
    path("receivables/", views.payment_list, name="payment_list"),
    path("receivables/new/", views.payment_form, name="payment_new"),
    path("receivables/<int:pk>/edit/", views.payment_form, name="payment_edit"),
    path("receivables/<int:pk>/", views.payment_detail, name="payment_detail"),
    path("receivables/<int:pk>/void/", views.payment_void, name="payment_void"),
    path("payments/<int:pk>/delete/", views.payment_delete, name="payment_delete"),
    path("expenses/", views.expense_page, name="expense_page"),
    path("expenses/<int:pk>/delete/", views.expense_delete, name="expense_delete"),
    path("expenses/<int:pk>/edit/", views.expense_edit, name="expense_edit"),
    path("attachments/<int:pk>/", views.attachment_view, name="attachment_view"),
    path("attachments/<int:pk>/delete/", views.attachment_delete, name="attachment_delete"),
    path("transfers/", views.transfer_list, name="transfer_list"),
    path("transfers/<int:pk>/edit/", views.transfer_edit, name="transfer_edit"),
    path("transfers/<int:pk>/delete/", views.transfer_delete, name="transfer_delete"),
    path("transfers/<int:pk>/<str:decision>/", views.transfer_decide, name="transfer_decide"),
    path("cashier-transfers/<int:pk>/edit/", views.legacy_transfer_redirect),
    path("advances/", views.advance_list, name="advance_list"),
    path("advances/new/", views.advance_form, name="advance_new"),
    path("advances/<int:pk>/edit/", views.advance_form, name="advance_edit"),
    path("advances/<int:pk>/delete/", views.advance_delete, name="advance_delete"),
    path("advances/<int:pk>/settle/", views.advance_settle, name="advance_settle"),
    path("advances/<int:pk>/settle/<int:sid>/", views.advance_settle, name="settlement_edit"),
    path("settlements/<int:pk>/delete/", views.settlement_delete, name="settlement_delete"),
    path("balances/", views.balances, name="balances"),
    path("balances/details/", views.balance_details, name="balance_details"),
    path("cashboxes/", views_cash.cashbox_list, name="cashbox_list"),
    path("cashboxes/<int:pk>/count/", views_cash.cash_count, name="cash_count"),
    path("cashboxes/<int:pk>/day/", views_cash.day_sheet, name="day_sheet"),
    path("counts/<int:pk>/reopen/", views_cash.cash_reopen, name="cash_reopen"),
    path("cashboxes/report/balances/", views_cash.cashbox_balances_report, name="cashbox_balances"),
    path("cashboxes/report/counts/", views_cash.count_report, name="count_report"),
    path("cashboxes/report/performance/", views_cash.cashier_performance, name="cashier_performance"),
]
