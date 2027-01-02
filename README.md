# School Accounting & Fee Management (Django + SQLite)

## Run (Windows / Linux / macOS)
    python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python scripts/build_locale.py        # compile Arabic translations
    python manage.py migrate && python manage.py seed
    python manage.py runserver            # http://127.0.0.1:8000   admin / admin123 (change it!)
    python manage.py test                 # automated tests
    python manage.py check_integrity      # read-only health check of the accounting data

**Security:** the seeded `admin / admin123` account must change its password at first sign-in. Change it before real use,
and never expose the app to the internet with the default password.

**Upgrading an existing installation:** back up `data/school.sqlite3`, replace the code, then run
`python manage.py migrate` (no other step). Every existing balance stays identical; see `docs/PHASE3_UPDATE_NOTES.md` and `docs/PHASE4_UPDATE_NOTES.md`.
An older backup file can also be restored from the Backup & restore page; it is migrated automatically.
On Windows, double-click `start.bat`: it runs `migrate` and then starts the server (safe to use every time).
If the database was used with another (trial) build, `migrate` detects the mismatched migration history
(e.g. `InconsistentMigrationHistory`), keeps a copy in `backups/pre_upgrade/`, rebuilds the database from the
shared data and then upgrades it normally (`core/upgrade_repair.py`).

## Backups
- UI: Backup & restore page (download / upload). Restore validates the file and saves a safety copy first.
- Manual: copy `data/school.sqlite3` while the app is stopped.
- PostgreSQL later: set DB_ENGINE=postgresql DB_NAME/USER/PASSWORD/HOST, run `migrate`, and
  move data with `python manage.py dumpdata --natural-foreign > all.json` / `loaddata all.json`.

## What is included
Dashboard, settings, users/roles, students (+ account statement, extra charges), receipt books,
payment entry (split across categories, auto receipt number, printable receipt), reports
(daily / monthly / annual / arrears, filter by student and grade, print + Excel), Excel templates,
bulk import (students, payments), full Excel export/import, database backup/restore, Arabic RTL + English.

## Term rollover and term ledgers (phase 4)
- Students -> **Term rollover**: copy all or filtered students (grade, section, status, bus, bus number) from one term to
  another with a transfer mode: keep the same (shared) ledger, new ledger at zero, or new ledger with the fees copied.
  Preview, confirmation, duplicate protection, one transaction, history and undo.
- Each Student row is one ledger; receivables are recorded per ledger (the student picker shows `number - name | term`).
- Per-term statement (Statement button) and consolidated **Annual statement** (shared ledgers counted once).
- New student: next free number and the default section are filled in; guardian name / phone are optional.
- Settings -> **Required fields**: choose the mandatory fields of the student form and of the receipt voucher form.
- Students list: sort by number or name. Sidebar order: Students, Receivables, Expenses, Bus review, Cashboxes, then the rest.

## Phase 5
- Separate **bus discount** (student card) next to the tuition discount, used in every balance, statement, report and Excel.
- My profile -> **Colour theme** for the menus (presets or custom colours, per user).
- Settings -> Appearance & formats -> **Custom fonts**: upload a TTF / OTF / WOFF / WOFF2 font and use it as a system or reports font.
- Details: `docs/PHASE5_UPDATE_NOTES.md`.

## Phase 6
- Settings -> Cash control & security: **sign-in lockout** (off by default) with the number of wrong attempts.
- Receivables are **void only** by default; "Allow deleting receivables" turns deletion back on.
- Settings -> Appearance & formats: upload your own **favicon** (browser tab icon).
- Full Excel export / import repaired (restores into a new installation; respects section limits).
- Behind a reverse proxy set `TRUST_PROXY=1`. Details: `docs/PHASE6_UPDATE_NOTES.md`.

## Accounting expansion
- Track other cash/bank revenues by active source; receipts are included in cashbox balances, day sheets, dashboards,
  daily summaries and income/expense reports.
- Manage external debtors and creditors, sequential invoices, credit/debit notes, creditor collections with optional
  invoice allocation, and expense payments linked to payable invoices. Party statements and balances include date filters.
- Maintain a mini chart of accounts with category/source/cashbox links. Party, revenue-source, invoice-ageing and account
  ledger reports support Excel export and print controls.
- Invoice attachments accept validated PDF/JPEG/PNG/WEBP files up to 5 MB and are included in database backups.
- Financial-results and cashbox-balance permissions are enforced in dashboard widgets, reports and balance screens.
  Cashbox visibility can be all accessible boxes or assigned boxes only; the latter hides school-wide totals.

## Cashboxes (phase 3)
- Every movement of money lands in exactly one **cashbox**: a cashier till, the main safe, a bank account or a wallet
  (Settings -> Cashboxes: name, type, opening balance, responsible users, optional section, active).
- Cashiers get a till automatically and non-cash payment methods get a bank / wallet box; set opening balances on the cashbox.
- Cashbox transfers (TRF-00001 ...), optional confirmation by the receiving user, overdraft block / warn
  (Settings -> Cash control & security).
- Daily cash count & closing per cashbox (expected vs counted, shortage / overage with reason, day lock, reopen with permission),
  one-page day sheet, and the reports Cashbox balances, Transfer register, Cash count differences, Cashier performance.

## Permissions, sections and display
- Roles & permissions: tick View / Add / Edit / Delete per screen and voucher (plus every Dashboard widget). Settings -> Users -> shield icon adds extra permissions for one user and sets each dashboard widget to Allow / Deny / Use role default.
- Learning sections (Arabic / English ...): give users and roles access to some or all sections; they then see and post only their sections everywhere (lists, reports, exports, imports, dashboard, direct links).
- Users and roles can hide the academic year, term and section switches; the active ones are applied in the background.
- Roles seeded once: Accountant, Collector, Registrar, Auditor (read-only). Every screen is enforced on the server.

## Advances (petty cash) and balances
- Advances: issue cash from a cashbox to a user (it leaves the cashier's balance). Settle it later with expense lines + cash returned; a fully settled advance closes.
- Balances screen: per cashier (opening, cash received, transfers in/out, expenses, advances, closing), per bank / wallet method (set its opening balance in Settings -> Payment methods), and advances held per user.
- Cash received by a cashier = cash payments in receipt books whose Recipient is the cashier's linked user (or entered by that user when the book has no recipient).
- Transfers, advances and cash expenses cannot exceed the cashbox balance (or only warn, per settings).

## Passwords
- My profile (click your name, top bar): change your own password (current password required).
- Roles & permissions -> "Change a user's password": administrators reset another user's password.

## Notes
- Excel imports are all-or-nothing: if any row has a problem nothing is saved and the rows are listed.
- Full Excel import adds missing records and updates existing ones; it never deletes. Use Backup & restore for an exact copy.
- Roles are seeded once (Accountant, Collector, Registrar); edit them under Roles & permissions.
- Audit log (Administration): who changed what, with old -> new values, plus sign-ins and failed sign-ins.
- Automatic daily backup (Settings -> Cash control & security) keeps the newest N copies in `backups/auto`.
- Full details of phase 3 (settings, permissions, decisions, limitations): `docs/PHASE3_UPDATE_NOTES.md`.
- Full details of phase 4 (term ledgers, rollover, required fields): `docs/PHASE4_UPDATE_NOTES.md`.
