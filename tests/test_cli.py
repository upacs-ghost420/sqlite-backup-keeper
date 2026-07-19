import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from src import sqlitebackup as sb


def make_database(path, rows=2):
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, kind TEXT NOT NULL)")
        conn.executemany("INSERT INTO events (kind) VALUES (?)", [(f"kind-{i}",) for i in range(rows)])
        conn.commit()
    finally:
        conn.close()


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db = self.root / "app.db"
        make_database(self.db)
        self.out = self.root / "backups"

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *extra):
        return sb.main([str(self.db), "--out", str(self.out), "--quiet", *extra])

    def test_run_creates_snapshot_and_manifest(self):
        self.assertEqual(self.run_cli("--keep", "2"), 0)
        snaps = sorted(self.out.glob("app-*.db"))
        self.assertEqual(len(snaps), 1)
        manifest = json.loads((self.out / sb.MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(manifest[0]["name"], snaps[0].name)
        self.assertTrue(manifest[0]["verified"])
        self.assertGreater(manifest[0]["bytes"], 0)

    def test_keep_prunes_oldest(self):
        for _ in range(4):
            self.assertEqual(self.run_cli("--keep", "2"), 0)
        self.assertEqual(len(list(self.out.glob("app-*.db"))), 2)

    def test_missing_database_exits_two(self):
        code = sb.main([str(self.root / "nope.db"), "--out", str(self.out)])
        self.assertEqual(code, 2)

    def test_zero_keep_rejected(self):
        self.assertEqual(self.run_cli("--keep", "0"), 2)

    def test_zero_pages_rejected(self):
        self.assertEqual(self.run_cli("--pages", "0"), 2)


if __name__ == "__main__":
    unittest.main()
