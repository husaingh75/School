# Phase 4 update notes: term rollover, term ledgers, statements, student form, required fields, sidebar

## 1. Upgrade
Back up `data/school.sqlite3`, replace the code, run `python manage.py migrate` (or double-click `start.bat`).
Two migrations are added: `core.0010_phase4_required_fields_rollover` and `students.0010_phase4_term_ledgers`.
They only add tables/columns and relax two constraints; no existing amount is touched. Checked on a phase-3 database
(the legacy sample upgraded with the previous version, then upgraded with this one): every cashier, account, ledger,
KPI and student balance is identical before and after. Both new migration names are in `EXPECTED_MIGRATIONS`
(`core/upgrade_repair.py`), so the self-repairing `migrate` keeps working.

## 2. Model: one Student row = one ledger
| Change | Why |
|---|---|
| `Student.code` is unique **per term** (`student_code_term_unique`, plus one rule for rows without a term) instead of globally | a student keeps the same number in every term ledger |
| `Student.rolled_from`, `Student.ledger_mode` | where a new ledger came from and which rollover mode opened it |
| `StudentTermLink(student, term)` | **shared ledger**: the same row also belongs to another term |
| `Rollover` | one wizard run: terms, mode, filters, counts, created ids (for undo) |
| `Student.guardian_name`, `guardian_phone` now optional (`blank=True`) | requirement 9 |
| `SchoolSettings.required_fields` (JSON) | Settings -> Required fields |
| permission `core.rollover_students` ("Term rollover") | not granted to any role by default (administrators have it) |

"Belongs to term T" = own term is T, or a link to T. Every term/year filter (lists, reports, dashboard, exports) uses
`students.models.in_terms_q / in_year_q`. Because a shared ledger is still one row, it is never counted twice; the
"Total students" figures count distinct student numbers, and lists show "N term ledgers" when that differs.

## 3. Rollover modes (`students/rollover.py`, extensible: subclass `Mode`, add to `MODES`)
* **Keep the existing (shared) ledger**: adds a link; fees, discounts, receivables, balance and statement unchanged.
* **New ledger with zero amounts**: new row (same number, target term), tuition / discount / bus fee = 0, bus subscription
  and bus number kept, no charges. The old ledger is untouched.
* **New ledger with the fees copied**: as above but tuition, bus fee and the other fees (extra charges) are copied, dated
  at the chosen start date. Discounts and receivables are not copied.

Wizard (Students -> Term rollover): source term, target term (defaults to the next one), start date, mode, filters
(section, grade, status - default Active, bus yes/no, bus number) -> **Preview** (matching / to copy / skipped, by grade and
section, fee totals, tick or untick single students) -> confirmation box -> run. Runs in one transaction; a student number
already in the target term (own row or link) is skipped, so a second run copies nobody. Each run is listed with details
and **Undo** (removes new ledgers and links that nobody used since; ledgers that already have receivables or new fees are kept).

## 4. Receivables per ledger
The student picker shows `number - name | year - term`, so each term ledger can be chosen. Typing only the number picks the
ledger of the active term. A new receivable belongs to the active term when the ledger belongs to it (own term or shared),
otherwise to the ledger's own term (e.g. an old term balance paid later). Editing a receivable to another ledger re-derives the term.

## 5. Statements
* **Term statement** (existing Statement page): one ledger, with a "Term ledgers" switcher; for a shared ledger each
  receivable shows the term it was collected in.
* **Annual statement** (`/students/<id>/annual/?year=`): every ledger of that student number in the academic year, a
  summary by ledger, each ledger's lines and total, and the annual total. Print and Excel.

## 6. Student form and list
* New student: number = next free number (numeric: max + 1; with a prefix such as S0099: S0100; empty database: 1).
  If two users save the same suggested number at the same moment, the second gets the next one automatically; a number
  typed by hand that is already used in that term is refused.
* The section is pre-selected: the user's own default section, else the default section from Settings (also settable on
  the Required fields tab).
* Students list: "Sort by" (number / name, ascending / descending) and clickable column headers; works with every filter,
  print and Excel. Numbers sort naturally (A2 before A10).

## 7. Settings -> Required fields
Two lists (student form, receipt voucher form). Ticked = required: red * on the form, HTML `required`, and checked on the
server. Locked (always required): student full name and grade; receivable student, date and at least one amount.
Optional fields left empty use a fallback: student number -> next free number, section -> default section, enrollment
date -> today, term -> active term; receipt book -> your active book, receipt number -> next free number, payment method
-> first cash method, cashbox -> automatic. Bus number / bus start date are only checked while the bus is on.
Defaults keep the previous behaviour except that guardian name and phone are now optional.

## 8. Sidebar
Operations: Students, Receivables, Expenses, Bus review, Cashboxes, then Term rollover, Receipt books, Advances, Cashbox
transfers, Balances, Balance details.

## 9. Excel
Students sheet: new `ledger_mode` column; a student row is matched by number + academic year + term. New sheet
`StudentTermLinks`. Charges and Payments sheets: optional `student_year` + `student_term` columns pick the ledger when a
number has several (otherwise the active term's ledger). The School sheet carries the required-fields setting.
Old files still import. Excel imports do not apply the required-fields setting (they are an administrator tool).

## 10. Known limitations
* The automatic repair for databases from another build rebuilds from the pre-phase-3 schema; it refuses (changes nothing)
  if two ledgers already share a number. That situation only arises after a rollover, i.e. on databases that are already correct.
* Bulk update of the Term field refuses students whose number is already used in the target term.

## 11. Tests
`tests/test_phase4.py` (25 tests): the three modes, idempotency, filters and section scope, DB duplicate protection, undo,
receivables per ledger, annual statement with independent and shared ledgers, list counts, wizard screens and permission,
student number (incl. empty table and concurrent save), default section, optional guardian, required fields (student and
receipt, settings tab), sorting, sidebar order, full Excel round trip with term ledgers. All 85 tests pass.
