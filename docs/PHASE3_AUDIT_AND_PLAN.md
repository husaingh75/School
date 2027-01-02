# Phase 3 – audit of the existing system and plan

Written before coding, after reading the README, `docs/UPDATE_NOTES.md` and every app.
Baseline: `manage.py check` clean, `migrate` + `seed` work, `build_locale.py` reports nothing missing,
**0 automated tests** existed.

## Gaps found

| Area | Gap | Risk today |
|---|---|---|
| Cash control | Money "boxes" are implicit: cash = per-cashier rule, bank/wallet = payment method. No main safe, no deposit flow, no daily count, nothing is locked after a day is closed. | Cash differences go unnoticed; past days can be edited silently. |
| Transfers | Only cashier → cashier, no number, no confirmation, no audit trail. | Disputes between cashiers, no reference to quote. |
| Dimension | No learning section (Arabic / English stream). | Cannot report or restrict by stream. |
| Access | Permissions are additive only (no deny); every user sees every student; year/term always shown. | Section staff see each other's data. |
| Dashboard | Server-rendered, no filters, 6 widgets, no drill-down. | — |
| Filters | Single-select everywhere, every view parses its own GET params. | Inconsistent behaviour, easy to forget a filter in totals/exports. |
| Expenses | Not linked to revenue items, no section, no number, no attachment. | No "profit per activity" (bus, uniform…). |
| Receivables | Delete is the only way to cancel; it frees the number silently. | No audit trail, gaps hide fraud. |
| Audit/security | No audit log, no login history, no throttling, default admin password never forced to change, no idle timeout, no period lock. | — |
| Data | No integrity check, no automatic backup, no tests. | — |

## What will be built (order of work)

1. **Models + migrations with backfills**: `Section` (Arabic/English seeded, every student → Arabic),
   `Cashbox` (+ backfill from cashiers and non-cash methods, a Main safe), `CashboxTransfer` (TRF-00001, copied from the old
   cashier transfers), `CashCount` (daily closing), `UserAccess` / `RoleAccess` (sections, hide year/term/section, widget
   allow/deny), `AuditLog`, `BulkOperation`, `FeeSchedule`, `ExpenseAttachment`; new fields on Student, Payment
   (cashbox, void), Expense (number, cashbox, section, revenue item, VAT), FeeCategory (linked revenue items, monthly budget),
   ExpenseItem (linked revenue items), SchoolSettings (transfer confirmation, overdraft rule, period lock, auto backup).
2. **Shared helpers**: `core/scope.py` (one place that restricts every queryset to the user's sections),
   `core/filters.py` (safe multi-value query-string parsing + hidden year/term/section defaults),
   `core/backends.py` (deny overrides), `core/audit.py` (automatic old/new value trail), `core/numbering.py`, `core/locks.py`.
3. **Services** (`finance/services.py`): one cashbox balance/ledger engine; the old `cash_flows`, `cashier_balance(s)`,
   `balances_report`, `ledger` keep their signatures and now read from it (numbers identical – proved by a test that runs on a
   database produced by the previous version).
4. **Screens**: cashboxes, transfers (+ confirm/reject), cash count & closing (+ reopen), day sheet, cashbox reports,
   interactive dashboard (JSON widgets, own SVG charts – no new dependency), multi-select filter component, bulk student
   update with preview and undo, revenue-link settings + bulk assign, Income & expenses comparison + budget vs actual.
5. **Audit extras (high value / low risk)**: audit log screen, login history + failed-login throttling, forced password
   change for the default admin, idle session timeout, password policy, read-only Auditor role, period lock date,
   void receivable with reason (instead of delete), A4 / half-page receipt, WhatsApp/SMS text with copy button,
   bulk statements per grade/section, expense attachments stored in the database (so they are inside every backup),
   global search, aged arrears 0-30/31-60/61-90/90+, fee schedules per section + grade, automatic daily backup,
   `manage.py check_integrity`.
6. **Excel / backup / i18n / docs**, then **tests** (migration from the old version, reconciliation, scoping, transfers,
   closing, bulk + undo, Excel round trip, restore of an old backup, every page smoke-tested).

Not planned (documented as limitations): installment plans with due dates, payroll, vendors/payables, approval workflow,
SMS/WhatsApp sending through an API.
