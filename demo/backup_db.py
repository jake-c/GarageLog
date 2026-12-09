"""Make a private SQLite snapshot without overwriting an existing file."""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new SQLite file in an existing private directory")
    args = parser.parse_args()
    try:
        backup(DB, args.destination)
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f"Backup failed: {exc}\n")
    print(f"Backup saved to {args.destination}")


if __name__ == "__main__":
    main()
