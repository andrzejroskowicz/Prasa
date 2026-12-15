# Qt, Kirigami and KDE plugins need compatible versions.
import os
import runpy
from pathlib import Path

root = Path(SPECPATH)
qt = Path(os.environ.get("PRASA_KDE_QT", "/usr/lib64/qt6"))
data = [(str(root / "qml"), "qml"), (str(root / "Prasa.png"), ".")]
locale_dir = Path(workpath) / "locale"
runpy.run_path(str(root / "i18n.py"))["compile_catalogues"](root / "po", locale_dir)
for po in (root / "po").glob("*.po"):
    target = Path(po.stem) / "LC_MESSAGES"
    data.append((str(locale_dir / target / "prasa.mo"), str(Path("locale") / target)))
plugins = []
for module in ("kirigami", "desktop", "qqc2desktopstyle", "sonnet"):
    folder = qt / "qml/org/kde" / module
    if not folder.is_dir():
        raise SystemExit(f"Missing {folder}. Check PRASA_KDE_QT.")
    for path in folder.rglob("*"):
        if path.is_file() and path.suffix != ".qmltypes":
            target = str(Path("PySide6/Qt") / path.parent.relative_to(qt))
            (plugins if path.suffix == ".so" else data).append((str(path), target))

for mask in ("kf6/kirigami/platform/*.so", "styles/*breeze*.so", "kiconthemes6/iconengines/*.so"):
    for path in (qt / "plugins").glob(mask):
        plugins.append((str(path), str(Path("PySide6/Qt") / path.parent.relative_to(qt))))

a = Analysis([str(root / "prasa.py")], pathex=[str(root)], binaries=plugins, datas=data)
# Use the KDE style and the desktop portal.
unused = ("libqgtk3.so", "libgtk-3.so", "libglycin-", "libgdk-3.so",
          "QuickControls2Imagine", "QuickControls2FluentWinUI3", "QuickControls2Universal",
          "QuickControls2Material", "/Controls/Imagine/", "/Controls/FluentWinUI3/",
          "/Controls/Universal/", "/Controls/Material/")
a.binaries = [entry for entry in a.binaries if not any(x in entry[0] for x in unused)]
a.datas = [entry for entry in a.datas if not any(x in entry[0] for x in unused)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="Prasa", console=True, upx=False)
