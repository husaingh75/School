# Phase 5 update notes: bus discount, menu colour themes, uploaded fonts

## Upgrade
`python manage.py migrate` (or `start.bat`). Migrations `students.0011_phase5_bus_discount` and
`core.0011_phase5_themes_fonts` only add columns / a table (both listed in `EXPECTED_MIGRATIONS`). Checked on the
upgraded legacy sample: every balance, ledger and KPI identical before and after.

## 1. Bus discount separate from the tuition discount
* `Student.discount` is now labelled **Tuition discount** (same column: it always applied to tuition only, so no data moves).
* New `Student.bus_discount` (default 0). Net bus fee = bus fee - bus discount, only while the bus is on; it cannot exceed the bus fee.
* Balance = (tuition - tuition discount) + (bus fee - bus discount) + other fees - receivables (`finance/services.py`).
* Everywhere: student form (Bus discount + Net bus fee), statements (bus fee charged, then a "Discount - Bus" line),
  annual / bulk statements, receivable form (remaining bus due), bus review (net fee), students list Excel (both discounts),
  grade summary and dashboard "Total discounts" (both discounts), bulk update (new field), rollover (new ledgers start with
  no discounts), Excel template / full export / import (`bus_discount` column), `check_integrity`.

## 2. Colour themes (per user)
My profile -> Colour theme: presets (Navy default, Green, Maroon, Purple, Teal, Graphite, Light menu) or custom colours
(menu background, menu text, accent). Live preview; saved on `UserPreference` (palette, side_bg, side_text, accent). Colours
are validated as #rrggbb. Works with dark mode; print hides the menu as before. Code: `core/themes.py`, CSS variables
`--side-bg / --side-text / --side-accent` in `static/css/app.css`.

## 3. Uploaded fonts
Settings -> Appearance & formats -> Custom fonts: name + file (TTF, OTF, WOFF, WOFF2, max 5 MB, checked by content).
Stored in the database (`core.CustomFont`), so every backup contains it; served by `/fonts/<id>/`. Active fonts appear in
every font list (system font, reports font, per-report rules). Deleting a font in use falls back to the default font.
Not part of the Excel full export (binary file): use Backup & restore to move it.

## Tests
`tests/test_phase5.py` (7 tests). Full suite: 92 tests pass.
