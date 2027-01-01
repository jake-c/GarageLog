from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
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

    def test_verify_completed_backup_through_cli_without_writes(self):
        with closing(sqlite3.connect(self.source)) as conn, conn:
            conn.execute("INSERT INTO account VALUES ('a','test@example.test',X'AA',X'BB')")
            conn.execute("INSERT INTO session VALUES ('session-digest','a',100)")
            conn.execute("INSERT INTO vehicle VALUES ('v','a',2001,'Example','Coupe',5,'')")
            conn.execute("INSERT INTO record VALUES ('r','v','maintenance','{}')")
        backup_db.backup(self.source, self.copy)
        # Use a transferred copy with a URI-sensitive filename and read-only permissions.
        transferred = self.path / "January #1 backup.sqlite3"
        transferred.write_bytes(self.copy.read_bytes())
        transferred.chmod(0o400)
        before = transferred.read_bytes()
        modified = transferred.stat().st_mtime_ns
        result = subprocess.run(
            [sys.executable, str(Path(backup_db.__file__)), "--verify", str(transferred)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Backup verified:", result.stdout)
        self.assertNotIn("test@example.test", result.stdout + result.stderr)
        self.assertNotIn("Example", result.stdout + result.stderr)
        self.assertEqual(transferred.read_bytes(), before)
        self.assertEqual(transferred.stat().st_mtime_ns, modified)
        self.assertEqual(set(self.path.iterdir()), {self.source, self.copy, transferred})

    def test_verify_missing_and_invalid_files_without_creating_them(self):
        with self.assertRaisesRegex(ValueError, "does not exist"):
            backup_db.verify_backup(self.copy)
        self.assertFalse(self.copy.exists())
        self.copy.write_bytes(b"not a SQLite database")
        with self.assertRaisesRegex(ValueError, "not a SQLite database"):
            backup_db.verify_backup(self.copy)
        self.assertEqual(self.copy.read_bytes(), b"not a SQLite database")

    def test_verify_rejects_wrong_schema(self):
        with closing(sqlite3.connect(self.copy)) as conn:
            for name in ("account", "session", "vehicle", "record"):
                conn.execute(f"CREATE TABLE {name}(id)")
        with self.assertRaisesRegex(ValueError, "expected GarageLog schema"):
            backup_db.verify_backup(self.copy)

    def test_verify_rejects_sessions_and_broken_relationships(self):
        backup_db.backup(self.source, self.copy)
        with closing(sqlite3.connect(self.copy)) as conn, conn:
            conn.execute("INSERT INTO account VALUES ('a','test@example.test',X'AA',X'BB')")
            conn.execute("INSERT INTO session VALUES ('session-digest','a',100)")
        with self.assertRaisesRegex(ValueError, "active session"):
            backup_db.verify_backup(self.copy)
        with closing(sqlite3.connect(self.copy)) as conn, conn:
            conn.execute("DELETE FROM session")
            conn.execute("INSERT INTO vehicle VALUES ('v','missing',2001,'Example','Coupe',5,'')")
        with self.assertRaisesRegex(ValueError, "broken database relationships"):
            backup_db.verify_backup(self.copy)

    def test_verify_rejects_sidecars_and_wal_format(self):
        backup_db.backup(self.source, self.copy)
        sidecar = Path(str(self.copy) + "-wal")
        sidecar.write_bytes(b"example")
        with self.assertRaisesRegex(ValueError, "sidecar"):
            backup_db.verify_backup(self.copy)
        self.assertEqual(sidecar.read_bytes(), b"example")
        sidecar.unlink()
        with closing(sqlite3.connect(self.copy)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
        with self.assertRaisesRegex(ValueError, "DELETE journal mode"):
            backup_db.verify_backup(self.copy)
        self.assertFalse(sidecar.exists())

    def test_verify_rejects_corrupt_snapshot_via_cli(self):
        backup_db.backup(self.source, self.copy)
        data = self.copy.read_bytes()
        self.copy.write_bytes(data[:100])
        result = subprocess.run(
            [sys.executable, str(Path(backup_db.__file__)), "--verify", str(self.copy)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("Backup verification failed:", result.stderr)
        self.assertEqual(self.copy.read_bytes(), data[:100])
