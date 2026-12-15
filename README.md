# Prasa

Czytnik RSS i Atom dla KDE Plasma 6. Interfejs w języku polskim korzysta z Kirigami 6, Qt Quick i kontrolek KDE. Kod pobierania kanałów i lokalna baza SQLite są wspólne z poprzednią wersją.

## Uruchamianie

Na Bazzite z procesorem x86-64 otwórz w Dolphinie plik **Prasa** lub uruchom w katalogu programu `./Prasa`. Plik zawiera Pythona, Qt, Kirigami oraz styl Breeze. Program odczytuje schemat kolorów, czcionkę i zestaw ikon z ustawień Plasmy. Własne wtyczki stylu Qt z systemu nie są częścią tej paczki. Jeśli po skopiowaniu pliku system nie pozwala go uruchomić, we właściwościach włącz uprawnienie do wykonywania.

Opcjonalnie uruchom `./dodaj-do-menu.sh`, aby utworzyć skrót w menu aplikacji KDE. Skrót wskazuje na program w bieżącym katalogu. Po przeniesieniu katalogu uruchom skrypt ponownie.

Jeśli używasz starszej wersji, zamknij ją i otwórz ponownie. Nie trzeba importować subskrypcji. Szerokości kolumn i rozmiar okna w Kirigami są zapisywane niezależnie od ustawień starego interfejsu.

## Pierwsze kroki

- Kliknij **+** przy nagłówku **Kanały** i wklej adres kanału RSS lub Atom.
- Możesz też wybrać **Importuj OPML** i wskazać swój plik albo dołączony `Planet-KDE.opml`. Kanały z podfolderów trafiają na jedną listę. Powtórzone adresy są pomijane.
- **Eksportuj OPML** zapisuje nazwy i adresy wszystkich subskrypcji. Artykuły, zakładki i stan przeczytania pozostają w bazie. Przy wąskim panelu oba przyciski mają krótsze nazwy w sekcji **OPML**. Do wyboru pliku paczka używa portalu pulpitu, w Plasmie obsługiwanego przez xdg-desktop-portal-kde.
- Prasa pobiera ikony ze źródeł wskazanych przez kanały i ich witryny. Przechowuje je w lokalnym katalogu pamięci podręcznej przez tydzień. Gdy nie znajdzie ikony, wyświetla inicjał kanału i ponawia próbę przy odświeżaniu po upływie doby.
- Kliknięcie artykułu natychmiast oznacza go jako przeczytany. Strzałki **↑** i **↓** zmieniają artykuł w środkowej kolumnie. W widoku **Nieprzeczytane** otwarte wpisy pozostają na liście do zmiany widoku lub odświeżenia.
- Kliknij prawym przyciskiem nazwę kanału i wybierz **Oznacz wszystkie jako przeczytane**, aby oznaczyć tylko wpisy z tego kanału. Ta sama opcja na **Wszystkie artykuły** lub **Nieprzeczytane** obejmuje wszystkie kanały, także wpisy poza wynikami wyszukiwania. Zakładki pozostają bez zmian.
- Kliknij lewym przyciskiem tytuł w podglądzie, żeby otworzyć artykuł w domyślnej przeglądarce. Podgląd wyświetla tekst udostępniony przez kanał, czasem tylko streszczenie. Obrazy z treści artykułów nie są pobierane. Otwarcie strony wymaga linku HTTP lub HTTPS w kanale.
- Przeciągnij krawędź kolumny, aby zmienić jej szerokość. W menu pod prawym przyciskiem myszy na nazwie kanału znajdziesz również opcję usunięcia kanału.
- Program odświeża kanały przy starcie i po imporcie. Przycisk ze strzałkami w lewym górnym rogu pobiera nowe artykuły na żądanie. Po błędzie pobierania dotychczasowe wpisy są nadal dostępne.

| Skrót | Działanie |
| --- | --- |
| Ctrl+N | Dodaj kanał |
| Ctrl+O | Importuj OPML |
| Ctrl+Shift+S | Eksportuj OPML |
| F5 lub Ctrl+R | Odśwież wszystkie kanały |
| Ctrl+F | Wyszukaj w tytułach |
| Esc | Zamknij wyszukiwanie |
| Ctrl+D | Dodaj lub usuń zakładkę |

Baza SQLite znajduje się domyślnie w `~/.local/share/Prasa/Prasa/prasa.sqlite3`. Program przechowuje artykuły lokalnie i nie usuwa ich automatycznie. Usunięcie kanału usuwa też jego artykuły i zakładki.

## Uruchomienie ze źródeł

Potrzebujesz Pythona 3.10 lub nowszego, PySide6, feedparser oraz modułów QML Kirigami 6 i qqc2-desktop-style. Użyj spójnego zestawu bibliotek Qt i KDE z jednej dystrybucji. W środowisku programistycznym z systemowym PySide6 i modułami KDE możesz wykonać poniższe polecenia. Jeśli dystrybucja umieszcza QML poza domyślną ścieżką, ustaw `QML_IMPORT_PATH` na katalog z modułami Qt 6.

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python prasa.py
```

Testy korzystają z lokalnego serwera HTTP i tymczasowej bazy.

```sh
.venv/bin/python -m unittest discover -s tests -v
```

## Budowanie programu

Wersję wykonywalną przetestowano z Pythonem 3.14, PySide6 Essentials 6.12.1, Kirigami 6.33, qqc2-desktop-style 6.33, Breeze 6.8.4, feedparser 6.0.14 i PyInstallerem 6.22.3. Plik `Prasa.spec` oczekuje w katalogu `PRASA_KDE_QT` podkatalogów `qml` i `plugins` zawierających Kirigami, qqc2-desktop-style, Sonnet, Breeze oraz wtyczkę ikon KDE. Biblioteki współdzielone tych modułów muszą być dostępne przy budowaniu. Wynik trafi do `dist/Prasa`.

```sh
.venv/bin/python -m pip install pyinstaller
PRASA_KDE_QT=/usr/lib64/qt6 .venv/bin/pyinstaller Prasa.spec
```


![Okno programu z przykładowymi artykułami](Podglad.png)
