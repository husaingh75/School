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
        ]
