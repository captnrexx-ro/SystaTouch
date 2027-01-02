# SystaTouch für Home Assistant

[![Tests](https://github.com/captnrexx-ro/SystaTouch/actions/workflows/checks.yml/badge.svg)](https://github.com/captnrexx-ro/SystaTouch/actions/workflows/checks.yml)

**Deutsch** · [English](README.en.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Français](README.fr.md) · [Español](README.es.md)

**Geräteerkennung** – Nur Compact C wird eingerichtet. Erkennt SystaTouch einen SystaComfort II oder einen unbekannten Regler, endet die Prüfung vor dem Displayzugriff. Du kannst die anonymisierte Geräteinfo kopieren und [dein Modell melden](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=regler.md). Die Erkennung des SystaComfort II wurde bisher simuliert.

SystaTouch liest den Paradigma Compact C über das lokale Netzwerk aus. Die Integration bringt ein virtuelles Display, einen Menübaum und ein Beispieldashboard mit. Ein zusätzlicher Server oder ein Cloud-Konto ist dafür nicht erforderlich.

**0.10.0** ergänzt die Kesseldiagnose auf Abruf. Im Fachhandwerker-Modus erfasst die Taste „Kesseldiagnose lesen“ Nachlauf, minimale Laufzeit, Kesseltyp und die aktuelle Anforderung mit Zeitstempel. Die Rolle bleibt bis zum Beenden oder 60 Minuten ohne Bedienung aktiv. Zwischen den Abrufen bleibt das Display frei.

**0.9.2** warnt vor Heizkreisänderungen bei unbestätigter Reglersoftware. Änderungen bleiben mit Fachhandwerkerfreigabe und Einzelbestätigung möglich. [Reglerversion bestätigen](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=reglerversion.md). Die deutsche Sprache am Regler ist erforderlich, weil die Integration die Seitentitel prüft. Die isolierten Integrationstests liefen mit Home Assistant Core 2026.12.4. Andere Regler, Displaysprachen, Solar- und Pelletanlagen sind noch nicht bestätigt.

## 0.11.0 – Störungen erkennen und melden

- SystaTouch erkennt Fühler- und Kesselstörungen automatisch. Ein geänderter Modbus-Störcode kann zusätzlich eine gezielte Abfrage auslösen.
- Home Assistant kann auf Wunsch eine Benachrichtigung senden. Für bekannte Fehler der Modula NT gibt es eine Beschreibung und Hinweise zur Fehlersuche.
- Die erweiterte Diagnose zeigt den Heizkreisstatus und die Ansteuerung der Heizkreispumpe (PHK) in Prozent.

Die [Anleitung zur Störungsüberwachung](ANLEITUNG.md#störungsüberwachung) beschreibt die Einrichtung. Zusätzliche Abfragen und Versand sind standardmäßig aus. Die Diagnosewerte zeigen den Stand der letzten manuellen Abfrage.

## 🚀 Demnächst

### 0.12.0 – Wartung und Protokolle

- Einstellungen automatisch oder auf Knopfdruck sichern und zwei Stände vor und nach einer Wartung vergleichen.
- Anlagen-, Wartungs- und Änderungsprotokolle für den Fachbetrieb drucken oder als PDF speichern.
- Betriebsstunden und Kesselstarts über den gewählten Zeitraum auswerten und die Daten als JSON oder CSV exportieren.

### 0.13.0 – Messwerte ohne Displayzugriff

Ein separater Prototyp liest Messwerte über UDP 7260. Wir prüfen im Langzeittest, welche Werte sich zuverlässig zuordnen lassen und wie die Abfrage parallel zum virtuellen Display läuft.

### 0.14.0 und 0.15.0 – In Planung

- **0.14.0** soll Messwerte und Einstellungen auf Plausibilität prüfen. Wir untersuchen außerdem, wie sich Abweichungen der Regleruhr erkennen und auf Wunsch korrigieren lassen.
- **0.15.0** soll die Erkennung fremdsprachiger Displayseiten vorbereiten. Dafür vergleichen wir die tatsächlichen Beschriftungen mit den Handbüchern. Für die stabile Version bleibt Deutsch am Regler erforderlich.

**Solarthermie, Pelletkessel oder eine andere Reglerkonfiguration im Einsatz?** Hilf uns, weitere Anlagen zu unterstützen. [Melde uns eine Menüseite](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=menue.md) mit Reglermodell, Softwareversion und den Werten, die du auslesen möchtest. Bitte lass persönliche Daten und Zugangscodes weg.

## Was lässt sich ablesen?

- Kesseldruck, Vorlauf, Rücklauf, Betriebsstunden und Starts
- Heizkreis, Außentemperatur, Warmwasser, Zirkulation und Systemstatus
- Drei Heizzeitprogramme sowie Warmwasser- und Zirkulationsprogramm auf Abruf
- Optional elf weitere Anlagendaten im Fachhandwerker-Modus

Die SD-Kartenanzeige gibt den Gerätestatus wieder. Sie liefert keine Dateien. Eine Abfrage belegt vorübergehend die S-Touch-Sitzung. Bei einem bereits belegten Display später erneut versuchen.

## SystaTouch und Modbus gemeinsam nutzen

Für häufige Messungen empfehlen wir die [Paradigma-Integration von nussfuellung](https://github.com/nussfuellung/paradigma-homeassistant). Sie liest per Modbus TCP, ohne das virtuelle Display zu belegen. Besonders hilfreich ist der Warmwasserstatus. In unserem Test erfasste Modbus zwei Speicherladungen von elf und zwölf Minuten samt Pumpennachlauf. Beide lagen zwischen zwei SystaTouch-Vollabfragen im Abstand von sechs Stunden.

- **Modbus** für Temperaturverläufe, Betriebszustände und kurze Vorgänge wie die Speicherladung.
- **SystaTouch** für das virtuelle Display, Zeitprogramme auf Abruf und die langfristige Beobachtung von Kesseldruck und Heizkurve. Im Fachhandwerker-Modus lassen sich ausgewählte Heizkreisparameter nach Bestätigung ändern. Bitte vorher die [Anleitung](ANLEITUNG.md) lesen.

Auf unserer Testanlage stellte Paradigma 2.6.4 insgesamt 24 Entitäten bereit, SystaTouch 0.9.2 im Fachhandwerker-Modus 46 und SystaTouch 0.10.0 im selben Modus 52. Dazu zählen auch Bedienelemente. Der Umfang hängt von Anlage und Konfiguration ab. Für überlappende Messwerte empfehlen wir, in der Langzeitstatistik eine Quelle pro Messgröße zu verwenden.

Home Assistant führt die Zeitreihen der beiden Integrationen getrennt. Für unser System haben sich folgende Quellen bewährt.

| Messgröße | Bevorzugte Quelle | Grund |
| --- | --- | --- |
| Kesselvorlauf und -rücklauf, Außentemperatur, Warmwasser, Zirkulationsrücklauf | Modbus | Häufige Messungen ohne Displayzugriff |
| Kesselbetriebsstunden | SystaTouch | Zähler mit Zustandsklasse `total_increasing` |
| Kesseldruck und Heizkurve | SystaTouch | Zusätzliche Daten vom Display |
| Störung | Beide | Der Modbus-Störcode kann eine Abfrage auslösen. Die Störungsfelder am Display liefern den Befund. |

Wer bei Ausfall einer Quelle automatisch umschalten möchte, kann einen Template-Sensor mit einer Altersprüfung für den Ersatzwert verwenden. Die bisherigen Zeitreihen bleiben getrennt.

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
