# Prasa

A lightweight RSS and Atom reader for KDE Plasma, built with Qt 6 and Kirigami.

**[Download Prasa.flatpak for Linux x86-64](https://github.com/andrzejroskowicz/Prasa/releases/latest/download/Prasa.flatpak)** · [Latest release](https://github.com/andrzejroskowicz/Prasa/releases/latest)

Open the downloaded file in Discover or Warehouse, or run these commands from the download folder.

```sh
flatpak install --user ./Prasa.flatpak
flatpak run io.github.andrzejroskowicz.Prasa
```

Paste a website address or a direct RSS or Atom URL into **Add Feed**. If the site advertises several feeds, you can choose one. Prasa downloads remote images from the feed when you open an article.

![Prasa showing feeds, article titles and a preview](Podglad.png)

[View the compact layout](Podglad-mobile.png)

### Moving from the old Flatpak

If you used `local.prasa.Reader`, quit Prasa completely and run `python3 migrate_flatpak.py` from the source checkout on the host **before opening the new app for the first time**. This copies your feeds, articles, bookmarks, read status and preferences. It leaves the old installation intact and refuses to replace an existing library.

## Build from source

On Linux x86-64, install Git, Docker with BuildKit, Python 3.10 or later, Flatpak and GNU gettext. Docker provides Qt and KDE and runs the tests in English and Polish.

```sh
git clone https://github.com/andrzejroskowicz/Prasa.git
cd Prasa
docker build --file .github/flatpak.Dockerfile --output type=local,dest=dist .
python3 build-flatpak.py --binary dist/Prasa
```

The installer is `Prasa.flatpak` in the project root.

## Releases

[GitHub Actions](https://github.com/andrzejroskowicz/Prasa/actions/workflows/flatpak.yml) tests and builds both packages on every push to `main` and on manual runs. These builds are available as workflow artifacts.

To publish a release, tag the commit you want to ship and push the new tag. Use the format `vMAJOR.MINOR.PATCH`, for example `v1.1.0`.

```sh
git tag v1.1.0
git push origin v1.1.0
```

Once the tests and package checks pass, GitHub publishes the release with generated notes and two downloads.

- `Prasa.flatpak` is the installer for Linux x86-64.
- `Prasa-linux-x86_64.tar.gz` contains the same executable, desktop entry and icon for FlatPark and other Linux packagers.

## Translations

Prasa follows your system language and falls back to English. To add a language, [create a gettext PO file](po/README.md) from [the translation template](po/prasa.pot).
