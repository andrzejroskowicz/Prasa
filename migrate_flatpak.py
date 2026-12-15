"""Copy the previous Flatpak library and settings before first launch."""

import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from app_id import APP_ID

OLD_ID = "local.prasa.Reader"
LIBRARY = Path("data/Prasa/Prasa/prasa.sqlite3")
SETTINGS = Path("config/Prasa/Prasa.conf")


def migrate(apps):
    old, new = apps / OLD_ID, apps / APP_ID
    # The recovered library takes precedence in session.library_path too.
    source = old / "data" / OLD_ID / LIBRARY.name
    if not source.exists():
        source = old / LIBRARY
    if not source.is_file():
        raise FileNotFoundError(f"No old Prasa library found under {old}")

    target = new / LIBRARY
    if target.exists() or (new / "data" / APP_ID / LIBRARY.name).exists():
        raise FileExistsError(f"Prasa already has a library under {new}. Nothing was changed.")

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        snapshot = Path(tmp) / target.name
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(snapshot)) as dst:
                src.backup(dst)
                dst.execute("SELECT id FROM feeds LIMIT 1")
                dst.execute("SELECT id FROM articles LIMIT 1")
                if dst.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise sqlite3.DatabaseError("The copied database failed its integrity check.")
        snapshot.chmod(0o600)
        if (old / SETTINGS).is_file() and not (new / SETTINGS).exists():
            (new / SETTINGS).parent.mkdir(parents=True, exist_ok=True)
            config = Path(tmp) / SETTINGS.name
            shutil.copyfile(old / SETTINGS, config)
            config.chmod(0o600)
            os.link(config, new / SETTINGS)
        os.link(snapshot, target)
    return target


if __name__ == "__main__":
    if os.environ.get("FLATPAK_ID"):
        sys.exit("Run this script in a host terminal outside Flatpak.")
    try:
        print(f"Copied Prasa library to {migrate(Path.home() / '.var/app')}")
    except (OSError, sqlite3.Error) as error:
        sys.exit(str(error))
