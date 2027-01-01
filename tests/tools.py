"""Run inside a subprocess (own database): prints balances of a legacy-v2 database as JSON, in the shape of
tests/fixtures/legacy_v2_expected.json. Usage: python tests/tools.py [migrate|restore <file>]"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from datetime import date  # noqa: E402

from django.core.management import call_command  # noqa: E402


def snapshot():
    from core.models import Cashier, PaymentMethod
    from finance import services as S
    exp = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures", "legacy_v2_expected.json")))
    d1, d2 = date(2026, 9, 1), date(2027, 6, 30)
    got = {"cashiers": {c["cashier"].name: str(c["balance"]) for c in S.cashier_balances()}}
    _cash, acc, cus = S.balances_report(d1, d2)
    got["accounts"] = {a["method"].name: str(a["closing"]) for a in acc}
    got["custody"] = {c["user"].username: str(c["closing"]) for c in cus}
    k = S.kpis()
    got["kpis"] = {x: str(k[x]) for x in exp["kpis"]}
    got["students"] = {r["student"].code: str(r["balance"]) for r in S.student_balances()}
    got["ledger_closing"] = {}
    for c in Cashier.objects.all():
        got["ledger_closing"]["cashier:" + c.name] = str(S.ledger("cashier", c, d1, d2)[2])
    for m in PaymentMethod.objects.filter(is_cash=False):
        got["ledger_closing"]["method:" + m.name] = str(S.ledger("method", m, d1, d2)[2])
    from core.models import Cashbox
    got["cashbox_total"] = str(sum((r["balance"] for r in S.cashbox_balances(list(Cashbox.objects.all()))), 0))
    got["sections"] = sorted(Cashbox.objects.values_list("kind", flat=True))
    from students.models import Student
    got["students_without_section"] = Student.objects.filter(section__isnull=True).count()
    return got


if __name__ == "__main__":
    if sys.argv[1] == "migrate":
        call_command("migrate", verbosity=0, interactive=False)
    elif sys.argv[1] == "restore":
        call_command("migrate", verbosity=0, interactive=False)
        from core import backup

        class F:
            def __init__(self, p):
                self.p = p

            def chunks(self):
                with open(self.p, "rb") as fh:
                    yield fh.read()
        backup.restore_backup(F(sys.argv[2]))
    print(json.dumps(snapshot()))
