# sqlite-backup-keeper

Copy a live SQLite database through the online backup API, check integrity with
`PRAGMA integrity_check`, and keep only the newest snapshots.

```sh
python -m src.sqlitebackup app.db --out backups/ --keep 5
```

Each run writes `backups/app-<utc-stamp>.db` plus `manifest.json`, pruning
older snapshots beyond `--keep`. Exit codes: `0` ok, `1` backup or integrity
failure, `2` bad input.

```sh
python -m unittest discover -s tests -t .
```
