"""Route existing money to cashboxes with exactly the rules the old balances used, so every balance is unchanged:
* cash receivables -> till of the cashier whose user is the receipt book recipient (or the user who entered it);
  receivables of a user without a cashier stay unassigned (as before they counted in no cashier);
* non-cash receivables -> the cashbox of their payment method;
* expenses: cash -> the cashier's till, non-cash -> the method's cashbox; numbered EXP-00001… by date;
* advances -> the till of their cashier;
* cashier transfers are copied (kept, not deleted) to cashbox transfers TRF-00001…, status confirmed."""
from django.db import migrations
from django.db.models.functions import Coalesce


def forwards(apps, schema_editor):
    Cashbox, Cashier = apps.get_model("core", "Cashbox"), apps.get_model("core", "Cashier")
    Payment, Expense, Advance = (apps.get_model("finance", m) for m in ("Payment", "Expense", "Advance"))
    CT, CBT = apps.get_model("finance", "CashierTransfer"), apps.get_model("finance", "CashboxTransfer")
    till_by_cashier = {b.cashier_id: b.pk for b in Cashbox.objects.filter(cashier__isnull=False)}
    box_by_method = {b.method_id: b.pk for b in Cashbox.objects.filter(method__isnull=False)}
    till_by_user = {c.user_id: till_by_cashier.get(c.pk) for c in Cashier.objects.filter(user__isnull=False)}

    for p in (Payment.objects.filter(cashbox__isnull=True).select_related("method")
              .annotate(rid=Coalesce("receipt_book__collector_id", "created_by_id"))):
        box = till_by_user.get(p.rid) if p.method.is_cash else box_by_method.get(p.method_id)
        if box:
            Payment.objects.filter(pk=p.pk).update(cashbox_id=box)
    n = 0
    for e in Expense.objects.order_by("date", "id").select_related("method"):
        box = None
        if e.cashier_id:
            box = till_by_cashier.get(e.cashier_id)
        elif e.method_id and not e.method.is_cash:
            box = box_by_method.get(e.method_id)
        n += 1
        Expense.objects.filter(pk=e.pk).update(cashbox_id=box, number=e.number or f"EXP-{n:05d}")
    for a in Advance.objects.filter(cashbox__isnull=True):
        Advance.objects.filter(pk=a.pk).update(cashbox_id=till_by_cashier.get(a.cashier_id))
    n = CBT.objects.count()
    for t in CT.objects.order_by("date", "id"):
        if CBT.objects.filter(legacy_id=t.pk).exists():
            continue
        n += 1
        CBT.objects.create(number=f"TRF-{n:05d}", date=t.date, from_box_id=till_by_cashier[t.from_cashier_id],
                           to_box_id=till_by_cashier[t.to_cashier_id], amount=t.amount, note=t.note, status="confirmed",
                           created_by_id=t.created_by_id, legacy_id=t.pk)


class Migration(migrations.Migration):
    dependencies = [("finance", "0006_phase3_cashboxes"), ("core", "0009_phase3_backfill")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
