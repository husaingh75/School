from decimal import Decimal
from django import template
from core import appearance

register = template.Library()


@register.filter
def money(value):
    """12345.5 -> 12,345.50 (number of decimals comes from Settings -> Appearance & formats)"""
    try:
        return f"{Decimal(value):,.{appearance.decimals()}f}"
    except Exception:
        return value


@register.inclusion_tag("core/_ms.html")
def ms(name, label, options, selected=None, all_label=None, col="col-md-2"):
    """Multi-select filter: checkbox dropdown with search, select all/none and a count badge.
    `options`: model instances or (value, label) pairs. Checked boxes submit as repeated query parameters."""
    sel = {str(x) for x in (selected or [])}
    opts = []
    for o in options:
        v, lbl = (str(o.pk), str(o)) if hasattr(o, "pk") else (str(o[0]), str(o[1]))
        opts.append((v, lbl, v in sel))
    chosen = [l for v, l, c in opts if c]
    return {"name": name, "label": label, "opts": opts, "count": len(chosen), "chosen": chosen,
            "all_label": all_label, "col": col}


@register.filter
def pct(value):
    try:
        return f"{Decimal(value):.1f}%"
    except Exception:
        return ""


@register.filter
def get(d, key):
    try:
        return d.get(key)
    except Exception:
        return None


@register.simple_tag(takes_context=True)
def sort_link(context, key, label, current=""):
    """Clickable column header: keeps every other filter, toggles ascending / descending, shows an arrow."""
    from django.utils.html import format_html
    request = context.get("request")
    q = request.GET.copy() if request is not None else None
    new = f"-{key}" if current == key else key
    arrow = " ↑" if current == key else " ↓" if current == f"-{key}" else ""
    if q is None:
        return label
    q["sort"] = new
    q.pop("page", None)
    return format_html('<a class="text-reset text-decoration-none" href="?{}">{}{}</a>', q.urlencode(), label, arrow)
