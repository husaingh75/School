from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.utils.translation import gettext as _

from . import excel

# which permission each action needs
NEEDS = {"students": "students.add_student", "payments": "finance.add_payment", "full": "core.excel_full"}


def _check(user, perm):
    if not user.has_perm(perm):
        raise PermissionDenied


@login_required
def data_page(request):
    result = None
    kind = request.POST.get("kind")
    if request.method == "POST" and kind in NEEDS:
        _check(request.user, NEEDS[kind])
        f = request.FILES.get("file")
        if not f:
            messages.error(request, _("Choose an Excel file first."))
        else:
            result = excel.run_import(f, kind, request.user)
            if result.errors:
                messages.error(request, _("Import cancelled: nothing was saved. Fix the rows below and upload again."))
            else:
                messages.success(request, _("Import finished: %(c)s added, %(u)s updated, %(s)s skipped.") %
                                 {"c": result.created, "u": result.updated, "s": result.skipped})
    return render(request, "core/data.html", {"result": result, "errors": (result.errors[:100] if result else []), "kind": kind})


@login_required
def template_download(request, kind):
    if kind not in ("students", "payments"):
        raise PermissionDenied
    return excel.wb_response(excel.template_wb(kind), f"{kind}_template.xlsx")


@login_required
def export_full(request):
    _check(request.user, "core.excel_full")
<<<<<<< HEAD
    return excel.wb_response(excel.export_all(request.user), f"school_full_export_{date.today():%Y%m%d}.xlsx")
=======
    return excel.wb_response(excel.export_all(), f"school_full_export_{date.today():%Y%m%d}.xlsx")
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
