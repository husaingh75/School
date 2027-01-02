# Phase 6 update notes: sign-in lockout, void-only receivables, Excel export fixes

## Upgrade
Back up `data/school.sqlite3`, replace the code (unzip into a new folder, then copy your `data/` folder into it),
run `python manage.py migrate` (or `start.bat`). One migration, `core.0012_login_lockout_receipt_delete`, adds three
settings columns. No record is changed.

**Behaviour changes after upgrading**
* The sign-in lockout was always on (5 tries). It is now **off until you turn it on**.
* Deleting receivables is now **off** for everyone, administrators included. Void them instead.

## Settings -> Cash control & security
| Setting | Default | Effect |
|---|---|---|
| Lock sign-in after too many wrong passwords | off | After N failures from one address, that address is refused for 15 minutes (the right password too). |
| Wrong attempts allowed before the lock | 5 | 1 to 100. |
| Allow deleting receivables | off | Off: no delete button, the server refuses deletion, and the receipt book / number of a saved receivable cannot be changed (that would free the old number). |

The visitor's address now comes from the connection itself; the `X-Forwarded-For` header is ignored (anyone could type
it to dodge the lock or falsify the audit log). Behind a reverse proxy set `TRUST_PROXY=1`, otherwise all visitors
share the proxy's address.

## Browser tab icon (favicon)
Settings -> Appearance & formats: upload a PNG, ICO or JPG up to 512 KB, or delete it. Stored in the database (included
in Backup & restore, not in Excel). Migration `core.0013_site_icon` adds its table.

## Excel full export / import
Fixed: importing into a new installation failed on any new fee / expense category; terms (names, third term, active
term) and most settings were not exported; a receivable could change term; identical charges, settlements and
settlement lines were merged; settlement lines lost number, revenue item and author; rows without a cashbox were given
one; rollover origin, who created / voided / confirmed, and closing history were lost; text starting with `=` became a
formula; a control character stopped the export; a user limited to some sections exported every section.

* In term, academic year and cashbox columns `-` means "none"; an empty cell still means "automatic".
* A section-limited user's export is a **partial** file (their students and the cashboxes they can see).
  Full import now needs access to all sections.
* Security and cash-control settings are imported only for users who may change general settings.
* Old export files still import.

**Not in the Excel file (use Backup & restore):** users, passwords, roles, permissions, audit log, expense
attachments, uploaded fonts, rollover and bulk-update history. Create the same usernames **before** importing into a
new installation: cashiers, cashboxes and advances refer to them.

## Limitations
* The lockout counter is kept in memory: restarting the server clears it, and with several server processes each
  counts separately.
* A file exported by the previous version with a value starting with `=` cannot be read back for that cell; export
  again with this version.

## Tests
`tests/test_phase6.py`, `tests/test_favicon.py`. Full suite: 108 tests.
