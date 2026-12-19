FROM archlinux:base AS build

# Install Qt, PySide6 and the QML modules from the same distribution.
RUN pacman -Syu --noconfirm --needed \
    binutils dbus gettext python-pip pyside6 python-feedparser python-dbus-next \
    qt6-declarative qt6-5compat qt6-svg qt6-imageformats qt6-wayland kirigami qqc2-desktop-style \
    sonnet breeze breeze-icons kiconthemes ttf-dejavu \
    && python -m venv --without-pip --system-site-packages /opt/build \
    && python -m pip --python /opt/build install --no-cache-dir pyinstaller \
    && useradd --create-home builder

ENV PATH="/opt/build/bin:${PATH}" HOME=/home/builder \
    PRASA_KDE_QT=/usr/lib/qt6 QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software
USER builder
WORKDIR /home/builder
COPY *.py Prasa.spec Prasa.png ./
COPY qml/ qml/
COPY po/ po/
COPY tests/ tests/
RUN LANGUAGE=en python -m unittest discover -s tests -v \
    && LANGUAGE=pl python -m unittest discover -s tests -v
RUN pyinstaller --noconfirm Prasa.spec

FROM scratch
COPY --from=build /home/builder/dist/Prasa /Prasa
