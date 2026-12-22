"""One safe parser for filter bars.
* `ids()` / `strs()` read repeated query parameters (?grade=1&grade=3) or comma lists (?grade=1,3), keep only valid values.
* `Filters(request)` applies the user's hidden year / term / section (the active ones are used silently) and the user's
  section scope, so every list, total, export and print view of the same URL shows exactly the same rows."""
from django.http import QueryDict

from . import scope

MAX_VALUES = 500


def _raw(params, key):
    out = []
    for v in params.getlist(key) if hasattr(params, "getlist") else [params.get(key)]:
        if v in (None, ""):
            continue
        out += [x.strip() for x in str(v).split(",") if x.strip()]
    return out[:MAX_VALUES]


def ids(params, key):
    seen, out = set(), []
    for v in _raw(params, key):
        if v.isdigit() and int(v) not in seen:
            seen.add(int(v)); out.append(int(v))
    return out


def strs(params, key, allowed=None):
    out = []
    for v in _raw(params, key):
        if (allowed is None or v in allowed) and v not in out:
            out.append(v[:60])
    return out


def one(params, key):
    v = (params.get(key) or "").strip()
    return int(v) if v.isdigit() else None


def effective_params(request):
    """request.GET with the hidden dimensions forced to the active year / term / default section."""
    from .models import AcademicYear, AcademicTerm
    p = request.GET.copy() if isinstance(request.GET, QueryDict) else QueryDict(mutable=True)
    a = scope.access(request.user)
    if a["hide_year"]:
        y = AcademicYear.current()
        p.setlist("year", [str(y.pk)] if y else [])
    if a["hide_term"]:
        t = AcademicTerm.current()
        p.setlist("term", [str(t.pk)] if t else [])
    if a["hide_section"] and a["default_section"] and scope.can_use_section(request.user, a["default_section"]):
        p.setlist("section", [str(a["default_section"])])
    return p


class Filters:
    """Common dimensions of a filter bar, already validated and scoped for request.user."""

    def __init__(self, request):
        self.request, self.user = request, request.user
        self.params = p = effective_params(request)
        self.access = scope.access(self.user)
        allowed = scope.allowed_ids(self.user)
        self.sections = [s for s in ids(p, "section") if allowed is None or s in allowed]
        self.grades = ids(p, "grade")
        self.terms = ids(p, "term")
        self.year = one(p, "year")
        self.q = (p.get("q") or "").strip()[:100]

    def get(self, key, default=""):
        return self.params.get(key, default)

    def apply_students(self, qs, prefix="", terms=True, year=True):
        """Section scope + section / grade / term / year filters on a queryset that reaches Student through `prefix`."""
        qs = scope.restrict(qs, self.user, f"{prefix}section")
        if self.sections:
            qs = qs.filter(**{f"{prefix}section__in": self.sections})
        if self.grades:
            qs = qs.filter(**{f"{prefix}grade__in": self.grades})
        from students.models import in_terms_q, in_year_q
        if self.terms and terms:          # own term or a term shared by a rollover (shared ledger)
            qs = qs.filter(in_terms_q(self.terms, prefix))
        if self.year and year:
            qs = qs.filter(in_year_q(self.year, prefix))
        return qs

    def querystring(self, drop=("page", "export", "print")):
        q = self.request.GET.copy()
        for k in drop:
            q.pop(k, None)
        return q.urlencode()
