#!/bin/sh
# Run from the repository root with GNU gettext installed.
set -eu
pot=po/prasa.pot
xgettext --from-code=UTF-8 --package-name=Prasa --package-version=stable --keyword=_ -o "$pot" ./*.py
xgettext --from-code=UTF-8 --package-name=Prasa --package-version=stable -j --language=JavaScript --keyword=i18n -o "$pot" qml/*.qml
xgettext --from-code=UTF-8 --package-name=Prasa --package-version=stable -j --language=Desktop --keyword= --keyword=GenericName --keyword=Comment -o "$pot" po/Prasa.desktop.in
for file in po/*.po; do
    msgmerge --update --backup=none "$file" "$pot"
done
