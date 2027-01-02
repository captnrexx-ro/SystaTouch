# SystaTouch dla Home Assistant

[Deutsch](README.md) · [English](README.en.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · **Polski** · [Français](README.fr.md) · [Español](README.es.md)

SystaTouch odczytuje dane ze sterownika Paradigma Compact C w sieci lokalnej. Udostępnia wirtualny wyświetlacz i drzewo menu. Nie wymaga dodatkowego serwera ani konta w chmurze.

**Zgodność wersji 0.10.1** · Testy przeprowadzono na Compact C 2.20 z **językiem niemieckim na wyświetlaczu**. Integracja rozpoznaje ekrany po niemieckich napisach. Home Assistant może działać po angielsku. Po wykryciu SystaComfort II lub nieznanego sterownika konfiguracja kończy się przed otwarciem wyświetlacza. Wykrywanie SystaComfort II sprawdzono tylko w symulacji. Możesz [zgłosić model](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=regler.md), dołączając anonimowe dane z konfiguracji.

## Dostępne funkcje

- Odczyt ciśnienia w kotle, temperatur zasilania i powrotu, godzin pracy i liczby uruchomień. Podgląd obiegu grzewczego, temperatury zewnętrznej, ciepłej wody, cyrkulacji i stanu systemu.
- Wirtualny wyświetlacz oraz odczyt na żądanie trzech programów ogrzewania i programów czasowych ciepłej wody i cyrkulacji. Dla karty SD dostępny jest tylko jej stan.
- Tryb instalatora pozwala odczytać jedenaście dodatkowych ustawień i uruchomić diagnostykę kotła. Chwilowe zapotrzebowanie na ciepło nie określa czasu pracy palnika. Po każdym odczycie wyświetlacz jest zwalniany, a kolejny odczyt wymaga ponownego uwierzytelnienia zapisanym kodem. Rola głównego panelu pozostaje aktywna do zakończenia diagnostyki lub przez 60 minut bezczynności.

## Co przygotowujemy

- **0.11.0 i 0.12.0 · Testy na instalacji** — Wykrywanie usterek czujników i kotła, powiadomienia na życzenie, kontrola po zmianie kodu błędu Modbus i sygnał sterujący pompą w procentach. Porównanie ustawień przed i po przeglądzie, trzy wydruki oraz eksport JSON/CSV. Raporty i wskazówki dla Modula NT są po niemiecku.
- **0.13.0 · Prototyp** — Odczyt pomiarów przez UDP 7260 bez zajmowania wyświetlacza.
- **0.14.0 i 0.15.0 · Plany** — Ocena wiarygodności pomiarów, sprawdzenie możliwości synchronizacji zegara i porównanie napisów na wyświetlaczu w różnych językach.

## Współpraca z Modbus

Do częstych pomiarów polecamy [integrację Paradigma autorstwa nussfuellung](https://github.com/nussfuellung/paradigma-homeassistant). Modbus TCP pozostawia wyświetlacz wolny. Między dwoma pełnymi odczytami SystaTouch w odstępie sześciu godzin Modbus zarejestrował dwa cykle ładowania zbiornika trwające 11 i 12 minut oraz wybieg pompy. SystaTouch sprawdza się przy obsłudze wyświetlacza, odczycie programów i obserwacji ciśnienia oraz krzywej grzewczej. Do statystyk długoterminowych wybierz jedno źródło dla każdej wielkości.

## Instalacja

1. Wykonaj kopię zapasową. Wyszukaj **SystaTouch** w HACS. Jeśli integracji nie ma na liście, dodaj `https://github.com/captnrexx-ro/SystaTouch` jako własne repozytorium typu **Integration**. Przy instalacji ręcznej skopiuj katalog `custom_components/systatouch` z archiwum ZIP do `/config/custom_components/systatouch`.
2. Uruchom ponownie Home Assistant Core. Wybierz **Ustawienia → Urządzenia i usługi → Dodaj integrację → SystaTouch**. Podaj lokalny adres IPv4 sterownika. Zezwól na lokalny ruch UDP na porcie 8001 i porcie S-Touch wskazanym przez sterownik.
3. Sprawdź pierwsze odczyty. Przywrócone wartości zachowują atrybut `systatouch_restored` do czasu aktualizacji. Jeśli wyświetlacz jest zajęty, spróbuj później. Dostęp wymaga uprawnień administratora. Opcjonalnie zaimportuj [dashboard.yaml](dashboard.yaml) do pustego panelu i dostosuj identyfikatory encji.

## Uprawnienia i prywatność

Zmiana parametrów ogrzewania jest eksperymentalna. Wymaga uprawnień instalatora i potwierdzenia każdej zmiany. Przy niezweryfikowanej wersji pojawia się ostrzeżenie. Przeczytaj [niemiecką instrukcję](ANLEITUNG.md) i sprawdź ustawienia na sterowniku. Kod jest przechowywany lokalnie jawnym tekstem i może trafić do kopii zapasowej. Jeśli korzystasz z kolektorów słonecznych, kotła na pellet lub innego menu, możesz [zgłosić stronę](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=menue.md). Sprawdź [dane diagnostyczne](DIAGNOSE.md). Nie udostępniaj danych osobowych, kodów ani kopii zapasowych.

Projekt niezależny od firmy Paradigma. Część komunikacji z wyświetlaczem oparto na [SystaPi 3.1](https://github.com/beep-projects/SystaPi/tree/3.1), © 2025 The beep-projects contributors. [GPL-3.0-or-later](LICENSE).
