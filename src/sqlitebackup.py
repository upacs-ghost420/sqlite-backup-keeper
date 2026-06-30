"""Copy a live SQLite database through the backup API and verify integrity."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_KEEP = 5
DEFAULT_PAGES = 256
MANIFEST_NAME = "manifest.json"
SNAPSHOT_SUFFIX = ".db"
STAMP_FORMAT = "%Y%m%dT%H%M%S%f"


def parse_args(argv=None):
    """Build the command line parser for the snapshot command."""
    parser = argparse.ArgumentParser(
        prog="sqlitebackup",
        description="Snapshot a live SQLite database with the online backup API.",
    )
    parser.add_argument("database", type=Path, help="source database file")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("backups"),
        help="directory for snapshots and the manifest",
    )
    parser.add_argument(
        "--keep",
        type=int,
        default=DEFAULT_KEEP,
        help="number of snapshots to retain",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=DEFAULT_PAGES,
        help="pages copied per backup step",
    )
    parser.add_argument("--quiet", action="store_true", help="suppress the summary line")
    return parser.parse_args(argv)


def connect_source(path):
    """Open the source database read-only so the live writer is not blocked."""
    if not path.is_file():
        raise FileNotFoundError(f"database not found: {path}")
    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5.0)


def snapshot_path(source, out_dir, moment):
    """Return the timestamped snapshot path for a source database."""
    stamp = moment.strftime(STAMP_FORMAT)
    return out_dir / f"{source.stem}-{stamp}{SNAPSHOT_SUFFIX}"


def copy_database(source, target, pages=DEFAULT_PAGES):
    """Copy the source connection into a fresh database file."""
    if pages < 1:
        raise ValueError("pages must be >= 1")
    dest = sqlite3.connect(target)
    try:
        source.backup(dest, pages=pages, sleep=0.05)
    finally:
        dest.close()
    return target.stat().st_size


def check_integrity(path):
    """Run PRAGMA integrity_check and return the raw result rows."""
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        return [f"open failed: {exc}"]
    try:
        return [row[0] for row in conn.execute("PRAGMA integrity_check")]
    except sqlite3.Error as exc:
        return [f"check failed: {exc}"]
    finally:
        conn.close()


def verify(path):
    """True when the snapshot passes a full integrity check."""
    return check_integrity(path) == ["ok"]


def list_snapshots(out_dir, stem):
    """Snapshots for one source stem, oldest first."""
    return sorted(out_dir.glob(f"{stem}-*{SNAPSHOT_SUFFIX}"))


def prune_snapshots(out_dir, stem, keep):
    """Delete snapshots beyond the retention count and return their paths."""
    if keep < 1:
        raise ValueError("keep must be >= 1")
    snapshots = list_snapshots(out_dir, stem)
    surplus = snapshots[:-keep]
    for path in surplus:
        path.unlink()
    return surplus


def load_manifest(out_dir):
    """Read the manifest list, tolerating a missing or damaged file."""
    path = out_dir / MANIFEST_NAME
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def record_manifest(out_dir, entry, keep):
    """Merge one entry into the manifest and drop vanished snapshots."""
    entries = [item for item in load_manifest(out_dir) if item.get("name") != entry["name"]]
    entries.append(entry)
    live = {path.name for path in out_dir.glob(f"*{SNAPSHOT_SUFFIX}")}
    entries = [item for item in entries if item.get("name") in live]
    entries.sort(key=lambda item: str(item.get("name")))
    payload = entries[-keep:]
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    (out_dir / MANIFEST_NAME).write_text(text, encoding="utf-8")


def run(args):
    """Perform one backup, verification, prune and manifest update."""
    if args.keep < 1:
        print("keep must be >= 1", file=sys.stderr)
        return 2
    if args.pages < 1:
        print("pages must be >= 1", file=sys.stderr)
        return 2
    try:
        source = connect_source(args.database)
    except (FileNotFoundError, sqlite3.Error) as exc:
        print(f"cannot open source: {exc}", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    target = snapshot_path(args.database, args.out, datetime.now(timezone.utc))
    try:
        size = copy_database(source, target, args.pages)
    except (OSError, sqlite3.Error) as exc:
        target.unlink(missing_ok=True)
        print(f"backup failed: {exc}", file=sys.stderr)
        return 1
    finally:
        source.close()
    if not verify(target):
        target.unlink(missing_ok=True)
        print("integrity check failed", file=sys.stderr)
        return 1
    entry = {
        "name": target.name,
        "source": args.database.name,
        "bytes": size,
        "verified": True,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    removed = prune_snapshots(args.out, args.database.stem, args.keep)
    record_manifest(args.out, entry, args.keep)
    if not args.quiet:
        print(f"wrote {target.name} ({size} bytes, {len(removed)} pruned)")
    return 0


def main(argv=None):
    """CLI entry point."""
    return run(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
