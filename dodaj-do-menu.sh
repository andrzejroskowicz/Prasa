#!/bin/sh
set -eu
folder=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
desktop_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
if [ ! -x "$folder/Prasa" ]; then
    echo "Nie znaleziono pliku wykonywalnego Prasa." >&2
    exit 1
fi
mkdir -p "$desktop_dir"
# Zapisz argument Exec w cudzysłowie i zabezpiecz znaki specjalne pliku desktop.
exec_path=$(printf '%s' "$folder/Prasa" | sed 's/[\\"$`]/\\&/g; s/\\/\\\\/g; s/%/%%/g')
cat > "$desktop_dir/Prasa.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Prasa
GenericName=Czytnik RSS
Comment=Czytaj wiadomości z kanałów RSS i Atom
Exec="$exec_path"
Icon=$folder/Prasa.png
Terminal=false
Categories=Network;News;Qt;
Keywords=RSS;Atom;OPML;
EOF
echo "Dodano skrót do menu aplikacji."

