# Änderungen

## 0.11.0

- Fühler- und Kesselstörungen getrennt verfolgen. Unvollständige Abfragen erhalten den zuletzt bestätigten Stand.
- Gezielte Abfrage per Modbus-Störcode oder Intervall, optionaler Versand über Home Assistant und Ereignisse für eigene Automationen.
- Prüfhinweise für bekannte Fehler bei passendem Modula-NT-Profil. Unbekannte Codes bleiben im Original erhalten.
- Zwei weitere Werte bei der manuellen Kesseldiagnose. Heizkreisstatus und PHK-Ansteuerung erscheinen im virtuellen Display und in der Dashboardvorlage.

## 0.10.1

- Die Einrichtung unterscheidet SystaComfort II, unbekannte Regler und Verbindungsfehler. Für nicht unterstützte Geräte gibt es eine kopierbare JSON-Geräteinfo und einen freiwilligen GitHub-Link. Nur Compact C erhält Displayzugriff.

## 0.10.0

- Kesseldiagnose auf Abruf mit vier Sensoren, Start- und Endetaste sowie Anzeige der verbleibenden Sitzung im virtuellen Display.
- Am Compact C V2.20 mit Home Assistant Green geprüft. Ein erneuter Abruf bestätigte die Rolle Hauptbedienteil. Nach 60 Minuten ohne Bedienung begann die automatische Rückstellung. Der Regler bestätigte die Rückkehr zu Heizkreis. Regelmäßige Kesselabfragen verlängerten die Sitzung nicht.

## 0.10.0-beta.3

- Diagnosesitzung mit manueller Aktualisierung, eigener Endetaste und automatischer Rückstellung nach 60 Minuten ohne Bedienung. Virtuelles Display und Dashboard zeigen die Ablaufzeit.
- Am Compact C V2.20 blieb die Bedienteilrolle zwischen zwei Verbindungen erhalten. Die Fachhandwerkerfreigabe musste bei beiden Abrufen erfolgen. Die ursprüngliche Rolle wurde nach dem Test bestätigt.

## 0.10.0-beta.2

- Vier Sensoren und die Taste „Kesseldiagnose lesen“ im Fachhandwerker-Modus. Die letzte vollständige Probe bleibt mit ihrem ursprünglichen Zeitstempel erhalten.
- Kesseldiagnose auf Basis von 0.9.2 mit aktualisierter Dashboard-Vorlage. Leseroute und Rückkehr zur Rolle Heizkreis am Compact C V2.20 geprüft.

## 0.9.2

- Bei unbekannter Reglersoftware erscheint vor Heizkreisänderungen ein Hinweis. Fachhandwerkerzugang, Einzelbestätigung und Rücklesung bleiben für alle Versionen gleich.
- Die Dokumentation unterscheidet eigene Gerätetests und Bestätigungen aus der Community.

## 0.9.1

- Heizkreiseditor des Compact C V2.20 erkennt Teilansichten nach dem Öffnen eines geprüften Felds. Die Vorhaltezeit lässt sich in Schritten von zwei Minuten ändern.
- [Gerätetest](ANLEITUNG.md) für alle fünf Felder mit separater Rücklesung nach Änderung und Rückstellung dokumentiert.
- Beide Installationsanleitungen beginnen mit der Suche in HACS.

## 0.9.0

- Nach längerer Displaybedienung bleiben die Startabfragen gestaffelt. Der Mindestabstand von 35 Sekunden zwischen den Starts gilt auch beim Übergang zur ersten regulären Abfrage.
- Ungültige Speicherstrukturen im lokalen Messwert-Cache blockieren den Start nicht mehr.

## 0.9.0-beta.3

- Gestaffelte Messungen nach dem Start von Home Assistant. Kessel nach 30 Sekunden, Heizkreis nach 90 Sekunden, Warmwasser und Zirkulation nach 150 Sekunden, System nach 210 Sekunden. Nach 300 Sekunden folgt die Fälligkeitsprüfung für Anlagendaten.
- Letzte gültige Messungen werden beim Start gekennzeichnet übernommen. Vorübergehend fehlgeschlagene Bereiche werden einzeln wiederholt.
- Die Anzeige „Warmwassererwärmung gesperrt“ lässt die übrigen Warmwasserwerte weiterhin zu.

## 0.9.0-beta.2

- Alle drei Heizzeitprogramme sowie Warmwasser und Zirkulation können einzeln ausgelesen werden. Die Anzeige unterscheidet Normal und Komfort.

## 0.9.0-beta.1

- Wochenprogramme in der virtuellen Displaykarte.
