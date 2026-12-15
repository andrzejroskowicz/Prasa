#!/usr/bin/env python3
"""Buduje instalator z gotowego, przenośnego programu. Nie instaluje aplikacji."""

import argparse
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
APP = "local.prasa.Reader"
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
        (files / f"share/applications/{APP}.desktop").write_text(
            f"""[Desktop Entry]
Type=Application
Name=Prasa
GenericName=Czytnik RSS
Comment=Czytaj wiadomości z kanałów RSS i Atom
Icon={APP}
Exec=prasa
Terminal=false
Categories=Network;News;Qt;
Keywords=RSS;Atom;OPML;
""")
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
