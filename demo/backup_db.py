"""Make or verify a private SQLite snapshot without overwriting files."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import mkstemp
import time

from server import DB


def backup(source: Path, destination: Path) -> None:
    source = source.resolve()
    destination = destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Destination already exists: {destination}")

    deadline = time.monotonic() + 15

    def check_progress(_status, _remaining, _total):
        if time.monotonic() > deadline:
            raise TimeoutError("Backup timed out. Try again when the garage is less busy.")

    source_uri = source.as_uri() + "?mode=ro"
    with closing(sqlite3.connect(source_uri, uri=True)) as original:
        fd, path = mkstemp(prefix=".garagelog-backup-", dir=destination.parent)
        os.close(fd)
        try:
            with closing(sqlite3.connect(path)) as snapshot:
                original.backup(snapshot, pages=256, progress=check_progress)
                tables = {name for name, in snapshot.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )}
                if not {"account", "session", "vehicle", "record"} <= tables:
                    raise ValueError("Source is not an initialized GarageLog database.")
                # Keep records and accounts, but require a new sign-in after recovery.
                snapshot.execute("PRAGMA journal_mode=DELETE")
                snapshot.execute("PRAGMA secure_delete=ON")
                snapshot.execute("DELETE FROM session")
                snapshot.commit()
                if snapshot.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise ValueError("The snapshot did not pass SQLite's integrity check.")
            # Publish only a completed snapshot. link() never replaces a destination,
            # even if another process created it after the check above.
            os.link(path, destination)
        finally:
            Path(path).unlink(missing_ok=True)


def verify_backup(path: Path) -> None:
    """Check a completed, standalone backup before making a recovery copy."""
    path = path.resolve()
    if not path.is_file():
        raise ValueError("Backup file does not exist or is not a regular file.")
    # This verifier is for a stopped, standalone backup, not a running WAL
    # database. Reject sidecars instead of accidentally ignoring their data.
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("Backup has SQLite sidecar files; verify a completed standalone snapshot.")
    # A WAL-format file can recreate sidecars when opened even in read-only
    # mode. Check SQLite's format-version bytes before opening the snapshot.
    with path.open("rb") as file:
        header = file.read(100)
    if len(header) != 100 or header[:16] != b"SQLite format 3\x00":
        raise ValueError("Backup is not a SQLite database.")
    if header[18:20] != b"\x01\x01":
        raise ValueError("Backup is not in standalone SQLite DELETE journal mode.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as snapshot:
        if snapshot.execute("PRAGMA journal_mode").fetchone() != ("delete",):
            raise ValueError("Backup is not in standalone SQLite DELETE journal mode.")
        if snapshot.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Backup failed SQLite's integrity check.")
        required = {
            "account": {"id", "email", "salt", "password"},
            "session": {"digest", "account_id", "expires"},
            "vehicle": {"id", "owner", "year", "make", "model", "mileage", "nickname"},
            "record": {"id", "vehicle", "kind", "data"},
        }
        tables = {name for name, in snapshot.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        for table, columns in required.items():
            if table not in tables or not columns <= {
                info[1] for info in snapshot.execute(f"PRAGMA table_info({table})")
            }:
                raise ValueError("Backup does not contain the expected GarageLog schema.")
        if snapshot.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("Backup contains broken database relationships.")
        if snapshot.execute("SELECT 1 FROM session LIMIT 1").fetchone() is not None:
            raise ValueError("Backup contains active session records; make a new sanitized snapshot.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="new snapshot file, or an existing snapshot with --verify")
    parser.add_argument("--verify", action="store_true", help="check a completed backup without modifying it")
    args = parser.parse_args()
    try:
        if args.verify:
            verify_backup(args.file)
        else:
            backup(DB, args.file)
    except (OSError, sqlite3.Error, ValueError) as exc:
        operation = "Backup verification" if args.verify else "Backup"
        parser.exit(1, f"{operation} failed: {exc}\n")
    if args.verify:
        print("Backup verified: SQLite integrity, GarageLog schema, relationships and no active sessions.")
    else:
        print(f"Backup saved to {args.file}")


if __name__ == "__main__":
    main()
