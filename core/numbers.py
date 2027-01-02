"""Forgiving money parser: accepts 1000, 1,000.50, 1000,00 (decimal comma), Arabic-Indic digits and ٫ ٬ separators."""
import re
from decimal import Decimal, InvalidOperation

_AR = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")


def parse_decimal(value, default=None):
    """Return Decimal (2 places) or `default` for blank. Raises InvalidOperation for garbage."""
    if value is None:
        return default
    s = str(value).translate(_AR).replace(" ", "").replace("\u00a0", "")
    if s == "":
        return default
    if "," in s and "." in s:
        s = s.replace(",", "")                              # 1,234.50
    elif "," in s:
        if re.fullmatch(r"\d{1,3}(,\d{3})+", s):           # 1,234 / 12,345,678  -> thousands
            s = s.replace(",", "")
        elif re.fullmatch(r"\d*,\d{1,2}", s):               # 1000,00 / 5,5       -> decimal comma
            s = s.replace(",", ".")
        else:
            raise InvalidOperation
    return Decimal(s).quantize(Decimal("0.01"))
