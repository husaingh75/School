# Phase 3 update notes: cashboxes, interactive dashboard, learning sections, access scope, I&E by revenue item

Read with `docs/PHASE3_AUDIT_AND_PLAN.md` (the audit that drove this phase) and `docs/UPDATE_NOTES.md` (phase 2).

## 1. Upgrade
1. Back up `data/school.sqlite3` (or download a backup from the app).
2. Replace the code, `pip install -r requirements.txt`, then `python manage.py migrate`.
3. Optional: `python manage.py check_integrity`.

Nothing else is needed. The migration was tested on a synthetic database built with the previous version
(`tests/fixtures/legacy_v2_sample.sqlite3`, 30 students, 60 receivables, 25 expenses, transfers, advances):
every cashier, bank and wallet balance, every advance, every student balance, every ledger closing and every dashboard
KPI is identical before and after (`tests/test_upgrade.py`, which also restores that file as an old backup).

## 2. Schema changes and backfill
| Migration | Change |
|---|---|
| core 0008 | `Section`, `FeeSchedule`, `Cashbox`, `UserAccess`, `RoleAccess`, `AuditLog`; cash-control and security fields on `SchoolSettings`; `FeeCategory.linked_revenue` + `monthly_budget`; `ExpenseItem.revenue_items`; new permissions |
| students 0007-0009 | `Student.section` (added nullable, backfilled, then required); `BulkOperation`; indexes |
| finance 0006 | `Payment.cashbox` + void fields; `Expense.number/cashbox/section/revenue_item/vat_amount`; `ExpenseAttachment`; `Advance.cashbox`; `CashboxTransfer`; `CashCount` |
| core 0009 | **Backfill**: sections "عربي / Arabic" (default, every existing student) and "لغات / English"; one till per cashier (opening balance and user copied), one bank / wallet box per non-cash method (opening copied), plus "Main safe" (0); every existing user and role keeps access to all sections; existing roles get the new permissions that match what they already had (see 5) |
| finance 0007 | **Backfill**: each receivable gets the cashbox the old rule already counted it in (cash: the till of the receipt book recipient, else of the user who entered it; non-cash: the method's box); expenses get a cashbox (cashier till / method box) and EXP numbers by date; advances get the cashier's till; old cashier transfers are copied as confirmed TRF transfers (old rows kept) |

Existing expenses stay **not linked** to a revenue item (use Settings -> Revenue links -> "Assign a revenue item to existing expenses").

## 3. New settings (Settings -> Cash control & security)
| Setting | Default | Effect |
|---|---|---|
| Transfers need confirmation by the receiving user | off | When on, a transfer is *pending* until a responsible user of the receiving box (or a user with "Confirm / reject transfers") confirms it. Pending transfers change no balance, but they reduce what the sender can still transfer. |
| When a cashbox would go negative | Block | Block or Allow with a warning, for transfers, advances and cash expenses. |
| Post cash-count differences | on | A shortage / overage at closing adjusts the book balance to the counted cash. |
| Locked period | empty | Nothing dated on or before can be added / edited / deleted without "Edit entries in a locked period". |
| Sign out after inactivity | 120 min | 0 = never. |
| Automatic daily backup / backups to keep | off / 14 | First request of each day copies the database to `backups/auto`. |

Other settings tabs: Learning sections, Fee schedules (default tuition / bus per section + grade, pre-filling new students),
Cashboxes, Revenue links. Payment methods and cashiers no longer carry an opening balance: it lives on their cashbox.

## 4. Behaviour (decisions taken where the brief was open)
* **Cashbox of a receivable** is fixed when it is saved (optional "Cashbox" field, empty = automatic old rule), so later
  changes to receipt books do not move old money.
* **Day closing locks** a cashbox: no receivable, expense, transfer or advance on or before a closed day for that box.
  Reopening needs the permission and a reason; earlier days stay locked while a later closed day exists. Full history kept.
* **Numbering**: EXP-, TRF-, ADV- numbers are unique and gap-aware (a deleted number is reused by the next entry);
  `check_integrity` lists gaps.
* **Void instead of delete** for receivables: the receipt number stays used, the amount stops counting everywhere, the receipt prints "VOID".
* **Section scope**: one helper (`core/scope.py`) is used by every query, form, report, export, import and dashboard
  endpoint. Records of other sections answer 404 (their existence is not confirmed). Restricted users see expenses of
  their sections plus general (untagged) expenses; they see only the cashboxes they are responsible for or that are
  tagged with one of their sections (shared boxes such as the main safe hold other sections' money). Superusers see everything.
* **Hidden year / term / section**: selectors, labels and columns disappear; the active year / term and the user's
  default section are applied in the background (forms, reports and exports still work).
* **Dashboard**: balances, rates, ageing and debtors are cumulative for the students in the filter; flows (today,
  month-to-date, trend, revenue / expenses by category, latest lists) use the period. JSON per widget, cached 60 s per user
  and filter (Refresh bypasses the cache). Charts are plain SVG drawn by `static/js/dashboard.js` (no external library).
* **Income & expenses**: revenue vs linked expenses per revenue item, an "Expenses not linked" row, grand total =
  total collected - total expenses. With a Section filter, general expenses are only included when "Include general expenses" is ticked.
  Grades do not apply to expenses. Budget vs actual uses each expense category's monthly budget x months in the period.
* **Bulk update** (permission "Bulk update students", not granted to any role by default): one field for the selected
  rows, the page or all filtered rows; preview with old -> new counts, validated like the student form, one transaction,
  audit record, undo of the last operation. Bulk "add a fee" and bulk status are included.
* **Expense revenue item**: empty on the form = default from the item's link, then the category's link.

## 5. Permissions added
Dashboard widgets (one each), Bulk update students, Void receivables, Cashbox transfers (view/add/edit/delete), Confirm / reject
transfers, Cash count & closing, Reopen a closed day, Cashboxes / Learning sections / Fee schedules settings, reports
(Cashbox balances & ledgers, Transfer register, Cash count differences, Cashier performance, Cashier day sheet),
Audit log, Edit entries in a locked period. New seeded role **Auditor** (read-only + audit log).

## 6. Excel
Full export / import now includes Sections, FeeSchedules, Cashboxes, RevenueLinks, CashboxTransfers, CashCounts and the
new columns (student section, receivable cashbox / void, expense number / cashbox / section / revenue item / VAT,
category monthly budget). Old exports still import (the old "Transfers" sheet becomes cashbox transfers).
Imports respect the user's sections. Cashbox names should be unique (the form enforces it) because sheets refer to them by name.

## 7. Audit list (B2) — what was done
Done: void with reason, half-page / A4 receipts, statements + fees-due letters + bulk print + WhatsApp text + siblings,
expense attachments (PDF/JPG/PNG/WEBP, 5 MB, stored in the database so backups include them), VAT field, audit log,
login history, password policy (length, common, numeric, similarity), forced admin password change, idle timeout,
per-IP sign-in throttling (5 failures -> 15 minutes), Auditor role, period lock, arrears ageing, Excel for every new
entity, automatic daily backup, `manage.py check_integrity`.
Not done (bigger than this phase): installment plans with due dates, payroll, suppliers / payables, approval workflows,
SMS gateway, multi-currency.

## 8. Known limitations
* SQLite single-file database: fine for one school office; use PostgreSQL for many concurrent users.
* Login throttling uses the local memory cache (per server process).
* Excel imports do not apply day-closing locks (they are an administrator tool).

## Fix 1 (2026-12-21): upgrading a database used with another build
Symptom: `migrate` stopped with `InconsistentMigrationHistory: Migration students.0008_backfill_section is applied
before its dependency core.0009_phase3_backfill`, and the login page showed `no such column ...` when `migrate` had
not been run. Cause: the database had migration records written by a different (trial) build that used the same
migration names in another order, so Django refused to continue.
Fix: `migrate` is wrapped (`core/management/commands/migrate.py`). Before migrating it checks the history (unknown
records, wrong order, and recorded migrations whose tables/columns are missing). If anything is off (SQLite):
1. full copy to `backups/pre_upgrade/school_before_upgrade_<time>.sqlite3`;
2. clean database with the pre-phase-3 schema, all shared tables/columns copied unchanged (ids kept);
3. normal phase-3 migrations. Tables/columns only the other build had are listed on screen and stay in the backup.
Tests: `tests/test_upgrade.py::ForeignHistoryUpgradeTests` (wrong order, same names with a different schema, and
restore of such a backup) prove every balance is identical afterwards. `start.bat` added for Windows.

## Fix 2 (2026-12-21): ZIP unpacked over the folder of another build
Symptom: `Applying core.0008_learning_sections... table "core_useraccess" already exists`. Cause: the new code was
unpacked over a folder of a trial build, so that build's migration files were still in the migrations folders, and
its tables were in the database without matching records. `migrate` now (1) moves any migration file this version
does not ship (`EXPECTED_MIGRATIONS` in core/upgrade_repair.py) to `backups/stray_migrations/<time>/`, and (2) also
treats "a pending migration would create a table/column that already exists" as a mismatch, which triggers the
safe rebuild above. Test: `tests/test_upgrade.py::LeftoverBuildUpgradeTests`. When a new migration is added,
add its name to `EXPECTED_MIGRATIONS`.
