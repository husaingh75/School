from django.db import models


class ReportAccess(models.Model):
    """No table: only exists to carry one 'view' permission per report screen."""
    class Meta:
        managed = False
        default_permissions = ()
        permissions = [
            ("view_report_daily", "View daily summary report"),
            ("view_report_monthly", "View monthly summary report"),
            ("view_report_yearly", "View annual summary report"),
            ("view_report_grades", "View grade summary report"),
            ("view_report_arrears", "View arrears report"),
            ("view_report_financial", "View income & expenses reports"),
            ("view_report_party_balances", "View debtor and creditor balances"),
            ("view_report_party_statement", "View party statements"),
            ("view_report_revenue_sources", "View other revenue sources report"),
            ("view_report_invoice_ageing", "View invoice ageing report"),
            ("view_report_account_ledger", "View chart of accounts report"),
            ("print_report_party_balances", "Print debtor and creditor balances"),
            ("export_report_party_balances", "Export debtor and creditor balances"),
            ("print_report_party_statement", "Print party statements"),
            ("export_report_party_statement", "Export party statements"),
            ("print_report_revenue_sources", "Print other revenue sources report"),
            ("export_report_revenue_sources", "Export other revenue sources report"),
            ("print_report_invoice_ageing", "Print invoice ageing report"),
            ("export_report_invoice_ageing", "Export invoice ageing report"),
            ("print_report_account_ledger", "Print chart of accounts report"),
            ("export_report_account_ledger", "Export chart of accounts report"),
        ]
