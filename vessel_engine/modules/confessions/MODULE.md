# confessions

Anonymous short texts from visitors, projected on a screen, with a hide control for the owner.

- Enable: `python scripts/enable_module.py <slug> confessions`
- The vessel supplies `templates/confesar.html`, `pantalla.html`, `moderar.html`.
- Stored per entry: id, text, hidden. No timestamp, address or visitor id.
- Every response on an enabled vessel is kept out of the gunicorn access log
  (`shared_backend/utils/anonymous_logging.py`). The hosting provider's own logs are not covered.
- CSRF: add the slug to `CSRF_ENFORCED_VESSELS` defaults.
- "Borrar todo" on `/moderar` deletes every entry (SQLite secure_delete + WAL truncate).
- A vessel with a `.no-backup` file is skipped by `scripts/backup_databases.py`, so deleted entries do not survive in pre-deploy snapshots.
