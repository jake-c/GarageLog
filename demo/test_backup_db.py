from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import backup_db
import server


class BackupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.source = self.path / "active.sqlite3"
        self.copy = self.path / "snapshot.sqlite3"
        with patch.object(server, "DB", self.source):
            server.initialize()

    def test_keeps_accounts_and_records_but_not_sessions(self):
        with closing(sqlite3.connect(self.source)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("INSERT INTO account VALUES ('a','test@example.test',X'AA',X'BB')")
            conn.execute("INSERT INTO session VALUES ('session-digest','a',100)")
            conn.execute("INSERT INTO vehicle VALUES ('v','a',2001,'Example','Coupe',5,'')")
            conn.execute("INSERT INTO record VALUES ('r','v','maintenance','{}')")
            conn.commit()
            conn.execute("UPDATE vehicle SET mileage=6")  # Uncommitted at snapshot time.
            backup_db.backup(self.source, self.copy)
            self.assertEqual(conn.execute("SELECT count(*) FROM session").fetchone(), (1,))
            conn.rollback()

        with closing(sqlite3.connect(self.copy)) as restored:
            self.assertEqual(restored.execute("SELECT email FROM account").fetchone(), ("test@example.test",))
            self.assertEqual(restored.execute("SELECT mileage FROM vehicle").fetchone(), (5,))
            self.assertEqual(restored.execute("SELECT kind FROM record").fetchone(), ("maintenance",))
            self.assertEqual(restored.execute("SELECT count(*) FROM session").fetchone(), (0,))
        self.assertFalse(list(self.path.glob(".garagelog-backup-*")))

    def test_cannot_overwrite_or_create_a_missing_source(self):
        self.copy.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            backup_db.backup(self.source, self.copy)
        self.assertEqual(self.copy.read_bytes(), b"existing")
        self.copy.unlink()
        missing = self.path / "missing.sqlite3"
        with self.assertRaises(sqlite3.Error):
            backup_db.backup(missing, self.copy)
        self.assertFalse(self.copy.exists())
        self.assertFalse(missing.exists())

    def test_rejects_unrelated_database_and_cleans_up(self):
        other = self.path / "other.sqlite3"
        with closing(sqlite3.connect(other)) as conn:
            conn.execute("CREATE TABLE unrelated(id)")
        with self.assertRaises(ValueError):
            backup_db.backup(other, self.copy)
        self.assertFalse(self.copy.exists())
        self.assertFalse(list(self.path.glob(".garagelog-backup-*")))
