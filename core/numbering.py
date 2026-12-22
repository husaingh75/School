"""Document numbers such as TRF-00001 / EXP-00001 / ADV-00001.
Same rule as receipt books: numbers are unique and the first free number is used, so a deleted
document's number is reused instead of leaving a gap (deletions stay visible in the audit log).
`gaps()` lists missing numbers for the integrity check."""
import re

from django.db import IntegrityError, transaction


def _used(model, field, prefix):
    pat = re.compile(rf"^{re.escape(prefix)}-(\d+)$")
    out = set()
    for v in model.objects.filter(**{f"{field}__startswith": prefix + "-"}).values_list(field, flat=True):
        m = pat.match(v or "")
        if m:
            out.add(int(m.group(1)))
    return out


def next_number(model, field, prefix):
    used, n = _used(model, field, prefix), 1
    while n in used:
        n += 1
    return f"{prefix}-{n:05d}"


def gaps(model, field, prefix):
    used = _used(model, field, prefix)
    return [n for n in range(1, max(used) + 1) if n not in used] if used else []


def assign(obj, field, prefix, save, tries=5):
    """Give obj the next free number and save it; retries if another user took the same number meanwhile."""
    for i in range(tries):
        setattr(obj, field, next_number(type(obj), field, prefix))
        try:
            with transaction.atomic():
                return save()
        except IntegrityError:
            if i == tries - 1:
                raise
            obj.pk = None if obj._state.adding else obj.pk
