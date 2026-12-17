import json
import tempfile
import unittest
from pathlib import Path

from src import sqlitebackup as sb


class PruneGuardTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.out = self.root / "backups"
        self.out.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_keep_one_leaves_newest(self):
        for index in range(3):
            (self.out / f"app-2024020{index}T000000000000.db").write_bytes(b"x")
        removed = sb.prune_snapshots(self.out, "app", 1)
        self.assertEqual(len(removed), 2)
        self.assertEqual(sb.list_snapshots(self.out, "app")[0].name, "app-20240202T000000000000.db")

    def test_manifest_drops_pruned_entries(self):
        keep = self.out / "app-20240202T000000000000.db"
        keep.write_bytes(b"x")
        stale = {"name": "app-20240201T000000000000.db", "bytes": 1, "verified": True}
        entry = {"name": keep.name, "bytes": 1, "verified": True}
        (self.out / sb.MANIFEST_NAME).write_text(json.dumps([stale]), encoding="utf-8")
        sb.record_manifest(self.out, entry, 5)
        names = [item["name"] for item in json.loads((self.out / sb.MANIFEST_NAME).read_text(encoding="utf-8"))]
        self.assertEqual(names, [keep.name])


if __name__ == "__main__":
    unittest.main()
