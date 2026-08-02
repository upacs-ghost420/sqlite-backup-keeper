# sqlite-backup-keeper

Copy a live SQLite database through the online backup API, check the copy with
`PRAGMA integrity_check`, and keep only the newest snapshots.

```sh
python -m src.sqlitebackup app.db --out backups/ --keep 5
```

Snapshots land in `backups/app-<utc-stamp>.db` next to `manifest.json`, which
records the size and verification result of every retained copy. The source is
opened read-only, so WAL writers keep running while pages are copied.

Exit codes: `0` snapshot verified, `1` backup or integrity failure (the partial
file is removed), `2` bad arguments or an unreadable source.

```sh
python -m unittest discover -s tests -t .
```
