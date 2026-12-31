# Änderungen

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
