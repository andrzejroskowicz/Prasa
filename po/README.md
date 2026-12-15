# Translate Prasa

English is the source language. Each translation lives in a single UTF-8 PO file, including the app, system tray and desktop entry. See [pl.po](pl.po) for an example.

## Add a language

Open [prasa.pot](prasa.pot) in Poedit or Lokalize and save your translation as `po/<language>.po`. For example, to start a German translation with GNU gettext, run this from the repository root.

```sh
msginit --input=po/prasa.pot --locale=de --output-file=po/de.po
```

Translate the `msgstr` entries. Keep placeholders such as `{count}`, `{time}` and `%1` intact. Leave untranslated entries empty to use the English text.

```sh
msgfmt --check --statistics -o /dev/null po/de.po
```

[Build and install Prasa](../README.md#build-from-source). Quit any running instance, then preview your language with `flatpak run --env=LANGUAGE=de io.github.andrzejroskowicz.Prasa`. The build automatically includes every PO file in this directory. Only commit the PO file for your language.

## Update the template

Use `_("…")` in Python and `reader.i18n("…")` in QML with literal English strings. After changing source messages, run `sh po/update.sh` from the repository root. Review entries marked as fuzzy before committing the template and updated catalogues.
