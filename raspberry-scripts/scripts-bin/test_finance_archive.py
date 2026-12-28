"""Offline checks for Finance archives."""

import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

import finance_archive as archive


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "finance.db"
        self.output = self.root / "sample.zip"
        self.target = self.root / "restored"
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE months(label, payload)")
        db.execute("CREATE TABLE housing_costs(year, month, item, amount)")
        db.execute("INSERT INTO months VALUES ('test', '{}')")
        db.execute("INSERT INTO housing_costs VALUES (2026, 1, 'test', 12)")
        db.commit()
        for name in archive.FILES:
            (self.root / name).write_bytes(b'[{"d":"2026-01-01"}]')

    def test_roundtrip(self):
        archive.create(self.db, self.root, self.output)
        archive.restore(self.output, self.target)
        db = sqlite3.connect(self.target / "finance.db")
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT label FROM months").fetchone(), ("test",))
        total = db.execute("SELECT sum(amount) FROM housing_costs").fetchone()
        self.assertEqual(total, (12,))
        for name in archive.FILES:
            self.assertEqual(
                (self.target / name).read_bytes(), (self.root / name).read_bytes()
            )
        with self.assertRaises(FileExistsError):
            archive.restore(self.output, self.target)

    def test_missing(self):
        (self.root / archive.FILES[0]).unlink()
        with self.assertRaises(FileNotFoundError):
            archive.create(self.db, self.root, self.output)
        archive.create(self.db, self.root, self.output, allow_missing=True)
        archive.restore(self.output, self.target)
        self.assertFalse((self.target / archive.FILES[0]).exists())

    def test_invalid_input(self):
        (self.root / archive.FILES[1]).write_bytes(b"{")
        with self.assertRaises(json.JSONDecodeError):
            archive.create(self.db, self.root, self.output)
        absent = self.root / "wrong.db"
        with self.assertRaises(ValueError):
            archive.create(absent, self.root, self.output)
        self.assertFalse(absent.exists())

    def test_unexpected_entry(self):
        archive.create(self.db, self.root, self.output)
        with zipfile.ZipFile(self.output, "a") as extra:
            extra.writestr("../unexpected", "test")
        with self.assertRaises(ValueError):
            archive.restore(self.output, self.target)
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
