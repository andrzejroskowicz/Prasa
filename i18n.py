"""Shared gettext catalogue for Python, QML and the system tray."""

import gettext
from functools import cache
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def compile_catalogues(source, output):
    for po in sorted(source.glob("*.po")):
        target = output / po.stem / "LC_MESSAGES" / "prasa.mo"
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["msgfmt", "--check", "-o", target, po], check=True)


@cache
def load_catalogue():
    if (ROOT / "po").is_dir():
        # Source checkouts can preview edits without committing generated files.
        with TemporaryDirectory() as folder:
            compile_catalogues(ROOT / "po", Path(folder))
            return gettext.translation("prasa", folder, fallback=True)
    return gettext.translation("prasa", ROOT / "locale", fallback=True)


def translate(text):
    return load_catalogue().gettext(text)
