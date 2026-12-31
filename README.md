# SystaTouch für Home Assistant

[![Tests](https://github.com/captnrexx-ro/SystaTouch/actions/workflows/checks.yml/badge.svg)](https://github.com/captnrexx-ro/SystaTouch/actions/workflows/checks.yml)

[English instructions](README.en.md)

SystaTouch liest den Paradigma Compact C über das lokale Netzwerk aus. Die Integration bringt ein virtuelles Display, einen Menübaum und ein Beispieldashboard mit. Ein zusätzlicher Server oder ein Cloud-Konto ist dafür nicht erforderlich.

**0.9.2** warnt vor Heizkreisänderungen bei unbestätigter Reglersoftware. Änderungen bleiben mit Fachhandwerkerfreigabe und Einzelbestätigung möglich. [Reglerversion bestätigen](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=reglerversion.md). Die deutsche Sprache am Regler ist erforderlich, weil die Integration die Seitentitel prüft. Die isolierten Integrationstests liefen mit Home Assistant Core 2026.12.4. Andere Regler, Displaysprachen, Solar- und Pelletanlagen sind noch nicht bestätigt.

## Was lässt sich ablesen?

- Kesseldruck, Vorlauf, Rücklauf, Betriebsstunden und Starts
- Heizkreis, Außentemperatur, Warmwasser, Zirkulation und Systemstatus
- Drei Heizzeitprogramme sowie Warmwasser- und Zirkulationsprogramm auf Abruf
- Optional elf weitere Anlagendaten im Fachhandwerker-Modus

Die SD-Kartenanzeige gibt den Gerätestatus wieder. Sie liefert keine Dateien. Eine Abfrage belegt vorübergehend die S-Touch-Sitzung. Bei einem bereits belegten Display später erneut versuchen.

## Vorschau mit Beispieldaten

| Virtuelles Display | Wochenprogramme |
| --- | --- |
| ![Druck, Vorlauf und Rücklauf in der Kesselansicht](docs/display.png) | ![Beispiel für ein Heizzeitprogramm mit zwei Tagesgruppen](docs/week.png) |

## Installation

**Über HACS** nach **SystaTouch** suchen und die Integration herunterladen. Falls sie im Katalog noch fehlt, das Menü für benutzerdefinierte Repositories öffnen, `https://github.com/captnrexx-ro/SystaTouch` mit der Kategorie **Integration** hinzufügen und SystaTouch herunterladen. Für eine Vorabversion gegebenenfalls Beta-Versionen einblenden.

**Manuell** das Installationspaket entpacken und den gesamten Ordner `custom_components/systatouch` nach `/config/custom_components/systatouch` kopieren. Die Datei `manifest.json` muss direkt darin liegen.

1. Vor dem Update eine Sicherung erstellen. Home Assistant Core nach der Installation neu starten.
2. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach **SystaTouch** suchen. Die lokale IPv4-Adresse des Reglers angeben. Home Assistant benötigt UDP-Zugriff auf Port 8001 und den vom Regler gemeldeten S-Touch-Port.
3. Den Sensor **Abfrage** prüfen. Nach einem Neustart werden die Bereiche gestaffelt gelesen. Bis dahin sind übernommene Werte mit `systatouch_restored` gekennzeichnet.
4. Optional [dashboard.yaml](dashboard.yaml) als Rohkonfiguration eines neuen, leeren Dashboards übernehmen. Die Vorlage enthält deutsche Entitätsnamen. IDs bei Bedarf anpassen. Für die virtuelle Displaykarte ist ein Administratorkonto erforderlich.

## Grenzen und Datenschutz

Die Standardabfragen lesen den Regler aus. Der optionale Fachhandwerker-Modus kann nach ausdrücklicher Bestätigung einzelne Heizkreisparameter ändern. Die Schreibfunktion ist experimentell. Vor einer Änderung die [Anleitung](ANLEITUNG.md) lesen und die Einstellungen direkt am Regler prüfen. Der gespeicherte Fachhandwerkercode liegt lokal im Klartext und kann in Backups enthalten sein.

Bei einer unbekannten Menüseite hilft eine [geprüfte Diagnose](DIAGNOSE.md). Bitte keine vollständigen Konfigurationen, Sicherungen oder Zugangsdaten veröffentlichen.

[Bedienung und Optionen](ANLEITUNG.md) · [Änderungen](CHANGELOG.md) · [Lizenz](LICENSE)

Inoffizielles Projekt ohne Verbindung zum Hersteller. Teile der Display-Kommunikation basieren auf [SystaPi 3.1](https://github.com/beep-projects/SystaPi/tree/3.1), Copyright (c) 2025, The beep-projects contributors. GPL-3.0-or-later.
