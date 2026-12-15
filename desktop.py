"""Integracja z ustawieniami kolorów, czcionek i ikon Plasmy."""

import os
import sys
from configparser import ConfigParser, Error
from io import StringIO
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QStandardPaths, QTemporaryFile, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtQuickControls2 import QQuickStyle

from session import FLATPAK


def apply_colors(app, path, refresh=False):
    config = ConfigParser(interpolation=None, strict=False)
    config.optionxform = str
    try:
        config.read(path, encoding="utf-8")
    except (Error, OSError, UnicodeError):
        return
    palette = app.palette()
    for group, bg, fg in [
        ("Window", QPalette.Window, QPalette.WindowText),
        ("View", QPalette.Base, QPalette.Text),
        ("Button", QPalette.Button, QPalette.ButtonText),
        ("Selection", QPalette.Highlight, QPalette.HighlightedText),
        ("Tooltip", QPalette.ToolTipBase, QPalette.ToolTipText),
    ]:
        section = "Colors:" + group
        roles = {"BackgroundNormal": bg, "ForegroundNormal": fg}
        if group == "View":
            roles.update(ForegroundLink=QPalette.Link, ForegroundVisited=QPalette.LinkVisited,
                         BackgroundAlternate=QPalette.AlternateBase)
        for key, role in roles.items():
            value = config.get(section, key, fallback="")
            if not value:
                continue
            try:
                rgb = [int(x) for x in value.split(",")]
            except ValueError:
                continue
            if len(rgb) == 3 and all(0 <= n <= 255 for n in rgb):
                palette.setColor(role, QColor(*rgb))
    if refresh:
        # KColorScheme pamięta schemat według ścieżki. Nowy plik z samymi
        # kolorami odświeża również elementy Kirigami przy zmianie akcentu.
        scheme = ConfigParser(interpolation=None)
        scheme.optionxform = str
        for group in config.sections():
            if group.startswith(("Colors:", "ColorEffects:")):
                scheme[group] = config[group]
        if scheme.sections():
            buffer = StringIO()
            scheme.write(buffer, space_around_delimiters=False)
            snapshot = QTemporaryFile(app)
            if snapshot.open():
                snapshot.write(buffer.getvalue().encode("utf-8"))
                snapshot.close()
                app.setProperty("KDE_COLOR_SCHEME_PATH", snapshot.fileName())
                old = getattr(app, "_scheme", None)
                app._scheme = snapshot
                if old:
                    old.deleteLater()
    app.setPalette(palette)
    family = config.get("General", "font", fallback="")
    font = QFont()
    if family and font.fromString(family):
        app.setFont(font)
    icons = config.get("Icons", "Theme", fallback="")
    if icons:
        QIcon.setThemeName(icons)
    style = config.get("KDE", "widgetStyle", fallback="Breeze")
    if style.casefold() != app.style().name().casefold():
        app.setStyle(style)


def configure_style(app):
    paths = QIcon.themeSearchPaths()
    for folder in QStandardPaths.standardLocations(QStandardPaths.GenericDataLocation):
        icons = str(Path(folder) / "icons")
        if icons not in paths:
            paths.append(icons)
    QIcon.setThemeSearchPaths(paths)
    QIcon.setFallbackThemeName("breeze")
    QQuickStyle.setStyle("org.kde.desktop")
    if not getattr(sys, "frozen", False):
        return

    # Paczka ma własne Qt. Nie wczytujemy wtyczek innej wersji Qt z systemu.
    app.setStyle("Breeze")
    config = Path(QStandardPaths.writableLocation(QStandardPaths.GenericConfigLocation))
    if FLATPAK:
        config = Path(os.environ.get("HOST_XDG_CONFIG_HOME") or Path.home() / ".config")
    path = config / "kdeglobals"
    if not path.is_file():
        return
    apply_colors(app, path, refresh=FLATPAK)
    watcher = QFileSystemWatcher([str(path)], app)
    timer = QTimer(app)
    timer.setSingleShot(True)

    def update():
        apply_colors(app, path, refresh=True)
        if path.is_file() and not watcher.files():
            watcher.addPath(str(path))

    timer.timeout.connect(update)
    watcher.fileChanged.connect(lambda: timer.start(150))
