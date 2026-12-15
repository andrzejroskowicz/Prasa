#!/usr/bin/env python3
"""Build a Flatpak bundle from the portable Prasa executable."""

import argparse
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from app_id import APP_ID as APP

ROOT = Path(__file__).resolve().parent
ARCH = "x86_64"
RUNTIME = "26.08"


def build(binary, output):
    with TemporaryDirectory(prefix="prasa-build-") as directory:
        repo = Path(directory) / "repo"
        app = Path(directory) / "app"
        files = app / "files"
        for folder in ("bin", "share/applications", "share/icons/hicolor/128x128/apps"):
            (files / folder).mkdir(parents=True)
        (app / "metadata").write_text(
            f"[Application]\nname={APP}\nruntime=org.freedesktop.Platform/{ARCH}/{RUNTIME}\n"
            f"sdk=org.freedesktop.Sdk/{ARCH}/{RUNTIME}\n")
        shutil.copy(binary, files / "bin/prasa")
        shutil.copy(ROOT / "Prasa.png", files / f"share/icons/hicolor/128x128/apps/{APP}.png")
        translations = Path(directory) / "po"
        translations.mkdir()
        languages = []
        for po in sorted((ROOT / "po").glob("*.po")):
            languages.append(po.stem)
            shutil.copyfile(po, translations / po.name)
        (translations / "LINGUAS").write_text(" ".join(languages) + "\n")
        template = Path(directory) / "Prasa.desktop.in"
        source = (ROOT / "po/Prasa.desktop.in").read_text()
        template.write_text(source.replace("@APP_ID@", APP))
        subprocess.run(["msgfmt", "--desktop", "--template", template,
                        "-d", translations, "-o", files / f"share/applications/{APP}.desktop"],
                       check=True)
        subprocess.run(["flatpak", "build-finish", "--command=prasa", "--share=network",
                        "--socket=wayland", "--socket=fallback-x11", "--share=ipc", "--device=dri",
                        "--talk-name=org.kde.StatusNotifierWatcher",
                        "--filesystem=xdg-config/kdeglobals:ro",
                        "--filesystem=xdg-data/Prasa/Prasa:ro", app], check=True)
        subprocess.run(["flatpak", "build-export", repo, app, "stable"], check=True)
        bundle = Path(directory) / "Prasa.flatpak"
        subprocess.run(["flatpak", "build-bundle",
                        "--runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo",
                        repo, bundle, APP, "stable"], check=True)
        shutil.copyfile(bundle, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT / "Prasa")
    parser.add_argument("--output", type=Path, default=ROOT / "Prasa.flatpak")
    args = parser.parse_args()
    build(args.binary, args.output)
