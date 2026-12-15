# Prasa

Czytnik RSS i Atom w Qt 6 dla KDE Plasma z polskim interfejsem.

## Uruchamianie

Na Bazzite z procesorem x86-64 otwórz w Dolphinie plik **Prasa** lub uruchom w katalogu programu `./Prasa`. Ten plik zawiera środowisko Pythona i biblioteki Qt. Jeśli po skopiowaniu pliku system nie pozwala go uruchomić, we właściwościach włącz uprawnienie do wykonywania.

Opcjonalnie uruchom `./dodaj-do-menu.sh`, aby utworzyć skrót w menu aplikacji KDE. Skrót wskazuje na program w bieżącym katalogu. Po przeniesieniu katalogu uruchom skrypt ponownie.

## Pierwsze kroki

- Kliknij **+** przy nagłówku **Kanały** i wklej adres kanału RSS lub Atom.
- Możesz też wybrać **Importuj OPML** i wskazać swój plik albo dołączony `Planet-KDE.opml`. Kanały z podfolderów trafiają na jedną listę. Powtórzone adresy są pomijane.
- Kliknięcie artykułu natychmiast oznacza go jako przeczytany. Strzałki **↑** i **↓** zmieniają artykuł w środkowej kolumnie. W widoku **Nieprzeczytane** otwarte wpisy pozostają na liście do zmiany widoku lub odświeżenia.
- Kliknij prawym przyciskiem nazwę kanału i wybierz **Oznacz wszystkie jako przeczytane**, aby oznaczyć tylko wpisy z tego kanału. Ta sama opcja na **Wszystkie artykuły** lub **Nieprzeczytane** obejmuje wszystkie kanały, także wpisy poza wynikami wyszukiwania. Zakładki pozostają bez zmian.
- Kliknij lewym przyciskiem tytuł w podglądzie, żeby otworzyć artykuł w domyślnej przeglądarce. Podgląd wyświetla tekst udostępniony przez kanał, czasem tylko streszczenie. Obrazy nie są pobierane. Otwarcie strony wymaga linku HTTP lub HTTPS w kanale.
- Przeciągnij krawędź kolumny, aby zmienić jej szerokość. W menu pod prawym przyciskiem myszy na nazwie kanału znajdziesz również opcję usunięcia kanału.
- Program odświeża kanały przy starcie i po imporcie. Przycisk ze strzałkami w lewym górnym rogu pobiera nowe artykuły na żądanie. Po błędzie pobierania dotychczasowe wpisy są nadal dostępne.

| Skrót | Działanie |
| --- | --- |
| Ctrl+N | Dodaj kanał |
| Ctrl+O | Importuj OPML |
| F5 lub Ctrl+R | Odśwież wszystkie kanały |
| Ctrl+F | Wyszukaj w tytułach |
| Esc | Zamknij wyszukiwanie |
| Ctrl+D | Dodaj lub usuń zakładkę |

Baza SQLite znajduje się domyślnie w `~/.local/share/Prasa/Prasa/prasa.sqlite3`. Program przechowuje artykuły lokalnie i nie usuwa ich automatycznie. Usunięcie kanału usuwa też jego artykuły i zakładki.

## Uruchomienie ze źródeł

Potrzebujesz Pythona 3.10 lub nowszego w wersji obsługiwanej przez PySide6.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python prasa.py
```

Testy korzystają z lokalnego serwera HTTP i tymczasowej bazy.

```sh
.venv/bin/python -m unittest discover -s tests -v
```

Wersję wykonywalną zbudowano w środowisku Freedesktop SDK 26.08 z Pythonem 3.14, PySide6 Essentials 6.12.1, feedparser 6.0.14 i PyInstallerem 6.22.3. Pobieranie korzysta z biblioteki standardowej Pythona.

```sh
.venv/bin/python -m pip install pyinstaller
.venv/bin/pyinstaller --onefile --exclude-module PySide6.QtNetwork --name Prasa prasa.py
```


![Okno programu z przykładowymi artykułami](Podglad.png)
