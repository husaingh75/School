"""Next student number for "Add new student": MAX(student number) + 1.

* Pure numeric numbers (1, 2, ... 1045) -> the largest + 1.
* Numbers with a prefix and/or leading zeros (S0099, ST-12) -> the most used prefix keeps its format: S0100, ST-13.
* Empty table -> "1".
Numbers are shared by a student's ledgers in different terms, so every Student row is looked at (a number used by
any ledger is never given to another child). Uniqueness on concurrent saves is guaranteed by the database constraint
(code + term): the student form retries with a fresh number when two users save at the same moment.
"""
import re
from collections import Counter

_TAIL = re.compile(r"^(.*?)(\d+)$")


def next_code(exclude=()):
    from .models import Student
    codes = list(Student.objects.values_list("code", flat=True).distinct())
    used = set(codes) | set(exclude)
    numeric = [int(c) for c in codes if c.isdigit()]
    if numeric or not codes:
        n = max(numeric, default=0) + 1
        while str(n) in used:
            n += 1
        return str(n)
    parts = [m.groups() for m in (_TAIL.match(c) for c in codes) if m]
    if not parts:
        return str(len(codes) + 1)
    prefix = Counter(p for p, _d in parts).most_common(1)[0][0]
    digits = [d for p, d in parts if p == prefix]
    width = max(len(d) for d in digits)
    n = max(int(d) for d in digits) + 1
    while f"{prefix}{n:0{width}d}" in used:
        n += 1
    return f"{prefix}{n:0{width}d}"
