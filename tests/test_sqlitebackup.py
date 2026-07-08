import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from src import sqlitebackup as sb


def make_database(path, rows=3):
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
        conn.executemany("INSERT INTO jobs (name) VALUES (?)", [(f"job-{i}",) for i in range(rows)])
        conn.commit()
    finally:
        conn.close()


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db = self.root / "app.db"
        make_database(self.db)
        self.out = self.root / "backups"

    def tearDown(self):
        self._tmp.cleanup()

    def test_snapshot_name_uses_utc_stamp(self):
        moment = datetime(2024, 5, 1, 12, 30, 15, 250000, tzinfo=timezone.utc)
        path = sb.snapshot_path(self.db, self.out, moment)
        self.assertEqual(path.name, "app-20240501T123015250000.db")

    def test_copy_and_verify_roundtrip(self):
        self.out.mkdir()
        target = self.out / "copy.db"
        source = sb.connect_source(self.db)
        try:
            size = sb.copy_database(source, target, 64)
        finally:
            source.close()
        self.assertGreater(size, 0)
        self.assertTrue(sb.verify(target))
        conn = sqlite3.connect(target)
        try:
            count = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(count, 3)

    def test_verify_rejects_corrupt_file(self):
        broken = self.root / "broken.db"
        broken.write_bytes(b"not a database")
        self.assertFalse(sb.verify(broken))

    def test_missing_source_raises(self):
        with self.assertRaises(FileNotFoundError):
            sb.connect_source(self.root / "nope.db")

    def test_prune_keeps_newest(self):
        self.out.mkdir()
        for index in range(4):
            (self.out / f"app-2024010{index}T000000000000.db").write_bytes(b"x")
        removed = sb.prune_snapshots(self.out, "app", 2)
        self.assertEqual(len(removed), 2)
        names = [path.name for path in sb.list_snapshots(self.out, "app")]
        self.assertEqual(names, ["app-20240102T000000000000.db", "app-20240103T000000000000.db"])

    def test_prune_rejects_zero_keep(self):
        with self.assertRaises(ValueError):
            sb.prune_snapshots(self.root, "app", 0)


if __name__ == "__main__":
    unittest.main()
