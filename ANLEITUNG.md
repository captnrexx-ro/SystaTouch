# SystaTouch im Detail

## Regler erkennen

Die [S-Touch-App von Paradigma](https://www.paradigma.de/produkte/regelungen-2/s-touch-app-2/) unterstützt Compact C und SystaComfort II ab Version 1.20. Diese Home-Assistant-Integration bedient derzeit nur Compact C mit deutschem Display.

Bei einer passenden Antwort eines anderen Reglers stoppt die Einrichtung vor der Abfrage von Displayport und Sitzungsdaten. Bestätige den Hinweis für eine neue Adresse oder schließe den Dialog. Bei fehlender oder ungültiger Antwort prüfe IP und Netzwerk.

Die JSON-Geräteinfo kannst du als Text kopieren. Sie enthält die Modellkategorie und zwei Versionsfelder aus der Geräteantwort. Diese belegen keine bestimmte Reglersoftware. Fehlende oder unerwartet formatierte Versionen erscheinen als `null`. Der GitHub-Link übermittelt diese Angaben beim Öffnen an GitHub. Prüfe den Entwurf und ergänze bei Bedarf den Modellnamen vom Display. Erst das Absenden veröffentlicht ihn.

Ab Version 0.4.0 läuft jede Sensorabfrage in einem eigenen, kurzlebigen Thread mit eigener asyncio-Ereignisschleife. Die Messung endet mit dem Schließen der Sitzung. Die Ablesezeit wird dort erfasst, auch wenn Home Assistant den Messwert erst später übernimmt. Zeitplan, Sensoren und Wiederholungen bleiben in Home Assistant. Die Option „Erweiterte Diagnose“ aktiviert zusätzlich die getrennte Zeitmessung beider Ereignisschleifen. Neue Einstellungen oder Dienste sind dafür nicht erforderlich.

Seit Version 0.3.2 prüft SystaTouch bei aktivem Sequenzmodus die Befehlsnummern wie SystaPi 3.1. Die Prüfung funktioniert auch bei ausgeschalteter Diagnose. Bei verworfenen Befehlen setzt der Leser im selben Antworttelegramm keine virtuelle Taste.

## Störungsüberwachung

Ab 0.11.0 wertet SystaTouch bei erfolgreicher Systemabfrage zum Start und bei vollständigen Vollabfragen die Anzeigen „Störung Fühler“ und „Störung Kessel“ aus. Dazu ist keine Fachhandwerkerfreigabe erforderlich.

Unter **Konfigurieren → Störungsüberwachung konfigurieren** öffnet sich ein eigenes Formular. Andere Änderungen auf der ersten Seite bitte zuvor getrennt speichern.

- **Modbus** ist optional. Wähle den Sensor „Störcode Heizungsregler“ von Paradigma. Ein neuer numerischer Code oder die Rückkehr zu `no_error` bzw. `0` stößt eine Displayabfrage an. Ein bereits aktiver Code beim Start löst ebenfalls eine Prüfung aus. Unbekannte, wiederhergestellte und nicht verfügbare Zustände werden ignoriert. Der Sensor kann andere Störungen erfassen als der Kessel. Kurze Störungen zwischen zwei Ablesungen können unentdeckt bleiben.
- **Zusatzabfrage** ermöglicht eine unabhängige Kontrolle alle 15 bis 1440 Minuten. 0 schaltet den Timer aus. Beide Auslöser lassen sich kombinieren. Die Anzeige bleibt während einer Abfrage kurz belegt. Im Einzeltest dauerte eine Abfrage rund 19 Sekunden. Bedienung, Diagnose und reguläre Messungen haben Vorrang. Zusatzabfragen starten frühestens 60 Sekunden auseinander. Bei unvollständiger Antwort, belegtem Display oder Zeitüberschreitung folgt ein weiterer Versuch nach frühestens zwei Minuten.
- **Modula NT** nur bei passendem Kessel und passender Anleitung TH-2287 aktivieren. Dann erhalten bekannte Kesselcodes wie `E:34` oder `E34` eine Erklärung, einen Prüfhinweis für den Fachbetrieb und die Fundstelle. Reine Ziffern im Kesselfeld bleiben unzugeordnet. Fühlercode 10 wird gemäß Compact C TH-2884 S. 60 separat ausgewertet. Unbekannte Codes bleiben im Original erhalten. Keine automatische Entriegelung oder Änderung von Parametern.
- **Benachrichtigungsziel** leer lassen oder eine vorhandene notify-Entität wählen, etwa für E-Mail. Der Versand läuft über `notify.send_message`. Zugangsdaten und Empfänger verwaltet der jeweilige Dienst. Versandfehler erscheinen im HA-Protokoll. Eine Zustellbestätigung gibt es nicht. Optional lassen sich Entwarnungen je Feld und die letzten Kesselwerte mit Ablesezeit ergänzen. Erinnerungen erfolgen erst bei der nächsten bestätigten Beobachtung nach 1 bis 168 Stunden. 0 deaktiviert sie.

Für eigene Automationen oder ältere Maildienste steht das Ereignis `systatouch_fault` bereit. Das Feld `kind` enthält `started`, `changed`, `reminder` oder `cleared`. Weitere Felder sind `entry_id`, `field`, `code`, `observed`, `title` und `message`. Bei eigener Versandautomation das direkte Ziel leer lassen, um doppelte Nachrichten zu vermeiden. Die Meldungstexte sind deutsch.

Die beiden Sensoren zeigen über `checked_at` die letzte bestätigte Ablesung und über `history` den jeweiligen Verlauf. Gespeichert werden aktive Fälle und insgesamt die letzten 20 abgeschlossenen Fälle. Die Dauer misst den Zeitraum zwischen Beobachtungen. Ein neuer Code im selben Feld beendet den vorherigen Fall. Erst ein vollständig gelesenes Paar mit dem jeweiligen Freizeichen (`--` beim Fühler, `----` beim Kessel) beendet einen Fall mit Entwarnung. Eine unterbrochene Abfrage löst keine Entwarnung aus.

## Kesseldiagnose ab 0.10.0

Im Fachhandwerker-Modus **Diagnose starten** am virtuellen Display oder **Kesseldiagnose lesen** im Dashboard drücken. Bei Bedarf wechselt SystaTouch einmal von Heizkreis auf Hauptbedienteil. **Aktualisieren** oder ein erneuter Druck auf die Lesetaste liest die Werte erneut. Zwischen den Abrufen bleibt das Display frei. Es gibt keine zusätzlichen automatischen Messungen.

Ab 0.11.0 liest dieselbe Sitzung unter **Heizkreis → Kontrolle** den Status und die Pumpenansteuerung PHK in Prozent. Die Anzeige beschreibt die letzte Diagnose. Die Prozentzahl gibt weder Drehzahl noch Volumenstrom an. Bei unbekannten Seiten oder sichtbaren Einstelltasten bricht die Abfrage ab. Der letzte vollständige Datensatz bleibt mit seinem Zeitstempel erhalten.

**Kesseldiagnose beenden** stellt die ursprüngliche Rolle wieder her. Ein bereits aktives Hauptbedienteil bleibt aktiv. Auch das Schließen des Browsers lässt die Sitzung bis zum Ablauf weiterlaufen. Nach 60 Minuten ohne manuelle Diagnoseabfrage oder bestätigte Navigation am virtuellen Display endet sie automatisch. Automatische Abfragen verlängern die Sitzung nicht. Physische Tasten am Regler kann die Integration nicht erfassen. Bei belegtem Display wartet die Rückstellung auf die laufende Abfrage.

Heizkreisänderungen sind während der Diagnose gesperrt. Eine fehlgeschlagene Diagnoselesung beendet die Sitzung. Bei einem Ausfall bleibt eine notwendige Rückstellung gespeichert. SystaTouch holt sie vor der nächsten regulären Messung nach, auch nach einem Neustart.

**Wie häufig wechselt die Rolle?** Die normale Kesselabfrage und die Vollabfrage wechseln die Rolle nie. Die freigeschaltete Anlagendatenabfrage wechselt im Normalbetrieb einmal pro 24 Stunden hin und zurück. Manuell ausgelöste Abfragen und Wiederholungen können weitere Wechsel auslösen. Jede erfolgreiche Heizkreisänderung umfasst drei Sitzungen mit jeweils eigener Rollenprüfung. Bei bereits aktivem Hauptbedienteil entfällt der Wechsel.

Mit der ursprünglichen Kesseldiagnose ohne Heizkreiskontrolle am Compact C V2.20 dauerte der erste Abruf 59 Sekunden und der zweite 56 Sekunden. Nach fünf Sekunden Verbindungspause blieb das Hauptbedienteil aktiv. Der Regler verlangte bei beiden Abrufen den Fachhandwerkercode. Die Integration gibt ihn automatisch ein. Die Rückstellung über eine eigene Verbindung dauerte rund 22 Sekunden. Der Regler zeigte „Ein Heizung“. „Ein Warmwasser“ und „Aus“ wurden in Simulationen geprüft. Der normale Schnellzugriff zeigte nur „Ein“. In der Rolle Heizkreis war im Kesselmenü nur „Zähler“ sichtbar.

SystaTouch prüft die deutsche Menüfolge des Compact C mit der zweizeiligen Typanzeige „Gasbrennwert Modula NT/III“. Bei abweichenden Seiten bricht sie ab. Die Taste löst einen einzelnen Versuch aus. Bei einem belegten Display später erneut drücken.

| Sensor | Bedeutung |
|---|---|
| Nachlauf Kesselpumpe oder Umschaltventil | Vorgabe des Reglers in Minuten. Bei Anschluss am Kessel kann dessen eigener Nachlauf maßgeblich sein. |
| Minimale Kessellaufzeit | Vorgabe für den Heizbetrieb in Minuten. Sie gilt laut Anleitung TH-2884 S. 37 nicht für die Speicherladung. |
| Kesseltyp | Beide Zeilen der Typanzeige |
| Letzte Kesselanforderung | „Ein Heizung“, „Ein Warmwasser“ oder „Aus“ zum Ablesezeitpunkt gemäß TH-2884 S. 44 |
| Letzter Heizkreisstatus | Betriebszustand beim Abruf, beispielsweise „Heizbetrieb“ |
| Letzte Pumpenansteuerung PHK | Ansteuerung der Heizkreispumpe in Prozent |

Die Anforderung beschreibt, was der Regler beim Kessel anfordert. Ob der Brenner tatsächlich läuft, lässt sich daraus allein nicht ableiten. Einzelne Ablesungen eignen sich nicht zur Bestimmung von Ladezeiten. Der bisherige Kesselstatus wird weiterhin im normalen Messintervall aktualisiert.

Alle sechs Sensoren zeigen bis zur ersten erfolgreichen Diagnose „unbekannt“. Das Attribut `sampled_at` enthält den Zeitpunkt der Statusablesung, `read_status` den Stand des aktuellen Versuchs. Eine fehlgeschlagene Sitzung lässt die letzte vollständige Probe samt Zeitstempel stehen. Nach einem Neustart steht der Versuch auf `idle`. Die zuletzt gespeicherte Probe bleibt erhalten.

## Gestaffelter Start ab 0.9.0-beta.3

Wenn das Display „Warmwassererwärmung gesperrt“ meldet und keinen Sollwert zeigt, ist Speicher Soll unbekannt (Attribut `warmwasser_gesperrt`). Die anderen Warmwasserwerte bleiben ablesbar.

Nach dem vollständigen Start von Home Assistant liest SystaTouch den Kessel nach 30 Sekunden, den Heizkreis nach 90 Sekunden, Warmwasser und Zirkulation nach 150 Sekunden und das System nach 210 Sekunden. Nach 300 Sekunden prüft die Integration, ob die Fachhandwerkerabfrage fällig ist. Die Zeiten sind frühestmögliche Startpunkte. Eine laufende Displaybedienung hat Vorrang. Ab 0.9.0 liegen auch bei einem Rückstau mindestens 35 Sekunden zwischen den Starts der automatischen Startabfragen. Dieser Abstand gilt bis zur ersten regulären Abfrage. Bei vorübergehenden Fehlern wird nur der betroffene Messbereich mit wachsendem Abstand erneut gelesen.

Bis neue Daten eintreffen, kennzeichnet das Attribut `systatouch_restored` übernommene Sensorwerte. Beim ersten Upgrade kann die Integration dazu den Verlauf der letzten 24 Stunden verwenden. Danach nutzt sie einen lokalen Speicher je Eintrag. Der Sensor „Abfrage“ zeigt ausstehende Bereiche und die Diagnose enthält den tatsächlichen Zeitablauf unter `startup`. Die normalen Intervalle bleiben erhalten. Wochenprogramme werden weiterhin auf Anforderung gelesen.

## Wochenprogramme ab 0.9.0-beta.2

In der Admin-Displaykarte unter **Wochenprogramme** auf **Lesen** tippen.
Heizzeitprogramm 1, 2 und 3, Warmwasser und Zirkulation lassen sich einzeln abrufen.
Die Auswahl dient der Anzeige. Die aktive Betriebsart bleibt unverändert.
„Aktiv“ zeigt das vom Heizkreis gemeldete Programm. Die Karte verwendet den
Betriebsartsensor der Standardinstallation und aktualisiert die Markierung
bei jeder Heizprogrammabfrage direkt vom Regler. Bei mehreren Reglern die
entry_id der Karte angeben. Dann zählt nur die direkte Ablesung.

Der Regler bleibt während der Abfrage belegt. Ein Durchlauf kann je nach Anzahl
der Tagesgruppen über eine Minute dauern. Die Sitzung endet nach dem Abruf.
Die Ergebnisse bleiben bis zum Neuladen in der Karte. „Neu lesen“ ersetzt den
letzten erfolgreichen Stand mit Zeitstempel. Nach einem Fehler bleibt dieser
sichtbar. Zeitfenster sind Vorgaben, keine gemessenen Heiz- oder Pumpenlaufzeiten.

Der Leser prüft die deutschen Standardnamen und Seitengeometrien am Compact C.
Er führt überlappende Wochenansichten zusammen und öffnet die bestehenden
Tagesgruppen unverändert. Er liest Schaltzeiten und Stufen aus der Textliste.
Die Tasten für Änderungen, Tagesauswahl, Umbenennen und Zurücksetzen bleiben
unberührt. Die Stufe vor dem ersten Schaltpunkt wird vom Vortag übernommen.
Bei mehrdeutiger Zuordnung, geänderten Namen, fehlenden Tagen oder Widersprüchen
zur Grafik bricht der Abruf ab. Zirkulation verwendet die grafischen Freigaben
mit fünf Minuten pro Pixel. Grün steht für Normal oder Freigabe, Orange für
Komfort, Blau für Absenken und Grau für Gesperrt. Alle Stufen haben Textlabels.

## Messumfang

| Bereich | Sensoren |
|---|---|
| Kessel | Druck, Vorlauf, Rücklauf, Kesselstatus, Betriebsstunden, Starts |
| Heizkreis | Betriebsart, aktuelles Raumsoll, Außentemperatur, Vorlaufsoll, Normal-, Komfort- und Absenksoll |
| Warmwasser | Ist, Soll, Zirkulationsrücklauf, Status der einmaligen Erwärmung, Normal- und Komfortsoll, Bindung beider Zeitprogramme |
| Diagnose | Fühler- und Kesselstörung, Reglerbetrieb, SystaWeb, SD-Karte, Gebäudeleitsystem, Software-, Hardware- und Basisversion |
| Abfrage | Abschlusszeit der letzten Ablesung und Status vollständig oder unvollständig |

Die Störanzeigen geben den Text des Reglers unverändert wieder, beispielsweise `--` oder `----`. Der Kesselstatus „Ein“ allein belegt keine laufende Gasverbrennung. Die Temperaturen sind Messungen am Kessel, keine Durchflussmessung an den Heizkörpern. Der Regler zeigte für die Raum-Isttemperatur keinen Messwert, daher gibt es dafür keinen Sensor. Die Heizkennlinie steht im optionalen Fachhandwerker-Modus zur Verfügung. Andere Sprachen, Mehrkreisregler und abweichende Bedienoberflächen sind nicht validiert.

## Warmwasser und Zirkulation ab 0.7.0

Die normale Vollabfrage liefert zusätzlich „Warmwasser nach Heizzeitprogramm“ und „Zirkulation nach Warmwasserprogramm“. Ja bedeutet, dass der Regler das jeweils andere Programm übernimmt. Nein bedeutet eine eigene Programmwahl. Die Anzeigen beschreiben weder die aktuellen Pumpenzustände noch die einzelnen Schaltzeiten. Der Leser blättert an den Einstell- und Rücksetzseiten vorbei und öffnet keinen Programmeditor.

Die Fachhandwerkerabfrage liest nach dem Heizkreis beide Schaltdifferenzen in Kelvin. Sie navigiert über die bereits freigeschaltete Sitzung und prüft die ursprüngliche Bedienteilrolle. Die vier neuen Werte sind nur lesbar. Insgesamt gibt es 32 Standardentitäten und bei aktiviertem Fachhandwerker-Modus 46 Entitäten einschließlich der Taste.

Beim Umstieg von 0.6.1 ersetzt eine neue Lesung den bisher vollständigen Neuner-Datensatz. Gespeicherte Freischaltung, Sperren und Fehlerfristen bleiben erhalten. Die erste Vollabfrage und die Anlagendatenabfrage teilen sich das Display und können zusammen mehrere Minuten dauern. Bei einem bereits angepassten Dashboard nur die beiden Programmzeilen unter Warmwasser und die neue Karte im Bereich Fachhandwerker aus der Vorlage übernehmen.

## Fachhandwerker-Modus für Heizkreis und Warmwasser

Die Option ist anfangs ausgeschaltet. Die bisherigen 30 Sensoren und ihre eindeutigen IDs bleiben erhalten. Bei Freischaltung kommen elf Anlagendaten, ein Zeitstempel, ein Statussensor und eine Taste hinzu.

1. Unter **Einstellungen → Geräte & Dienste → SystaTouch → Konfigurieren** den Fachhandwerker-Modus aktivieren.
2. Den vierstelligen Reglercode mit führenden Nullen im maskierten Feld eingeben. Die unterstützte Compact-C-Anzeige zählt von null aufwärts. Die Implementierung begrenzt diese Eingabe auf 1 bis 99 Schritte.
3. Das Ergebnis der Abfrage abwarten. Der Regler muss die geschützte Seite und alle elf Werte anzeigen. Die erste Messung wird nach erfolgreicher Prüfung übernommen. Eine normale Vollabfrage kann die Wartezeit verlängern.
4. Zum Abschalten die Option abwählen. Beim Neuladen entfernt die Integration den gespeicherten Code und die zwischengespeicherte Messung. Alte Recorder-Daten und bereits vorhandene Sicherungen bleiben erhalten.

Die Freischaltung gilt pro Regler. Der Code wird für spätere Sitzungen in einem privaten lokalen HA-Speicher im Klartext abgelegt. Dateizugriff und Sicherungen entsprechend schützen. Er erscheint weder im Optionsdatensatz noch in den Entitäten oder im SystaTouch-Diagnoseexport. Es gibt keine zusätzliche Benutzerrolle in HA. Die Sichtbarkeit der Entitäten und die Berechtigung für die Abfragetaste richten sich nach den HA-Rechten.

| Gruppe | Anlagendaten |
|---|---|
| Heizkennlinie | Fußpunkt, Steilheit, Regelungsart |
| Grenzen | Maximaler Vorlauf, Heizgrenze im Heizbetrieb und bei Absenkung, Frostschutz außen |
| Betrieb | Vorhaltezeit fürs Aufheizen, Überhöhung der Kesseltemperatur |
| Warmwasser | Schaltdifferenzen für Warmwasser und Zirkulationspumpe |

Die Abfrage läuft 24 Stunden nach der letzten erfolgreichen Lesung. Ein manueller Lauf über **Anlagendaten aktualisieren** startet diese Frist neu. Bei belegtem Display, Navigationszeitüberschreitung, unvollständigen Anlagendaten oder einem vorübergehenden Verbindungsfehler folgt einmalig nach fünf Minuten ein weiterer Versuch. Scheitert auch dieser, gilt wieder das Tagesintervall. Solange die Rückstellung der Benutzerrolle aussteht, muss sie vor weiteren Messungen gelingen. Auch beim Zugang zählt eine ausgebliebene Seite als Zeitüberschreitung. Der Zeitpunkt für die nächste Lesung und die Begrenzung auf einen Zusatzversuch bleiben beim Neuladen erhalten. Der Zeitstempel zeigt die letzte erfolgreiche Messung. Bei einem Fehler bleiben die elf Werte bis zur erfolgreichen Aktualisierung nicht verfügbar.

Seit 0.6.1 bleibt der einmal bestätigte Code bei Kommunikationsfehlern, unbestätigtem Zugang, Neustart und Update gespeichert. Die bestehende Freischaltung aus 0.6.0 wird übernommen. Wenn die Codeanzeige nach dem Absenden erneut erscheint oder der Zugang unklar bleibt, pausiert die Integration die automatische Codeeingabe. Am Regler die Anzeige prüfen und über **Anlagendaten aktualisieren** eine neue Lesung mit dem gespeicherten Code anstoßen. Ein eventuell unterbrochener Schreibauftrag wird dabei nie wiederholt. Zum Wechseln des Codes den Fachhandwerker-Modus ausschalten, speichern und neu aktivieren. Wenn eine ältere Version den Code schon gelöscht hat, ist eine einmalige erneute Freischaltung notwendig.

Die Integration liest vor jedem Durchlauf die Bedienteilrolle. War „Heizkreis“ aktiv, merkt sie sich die ausstehende Rückstellung dauerhaft, wählt vorübergehend „Hauptbedienteil“ und überprüft anschließend die Rückkehr zu „Heizkreis“. Ein bereits aktives Hauptbedienteil bleibt unverändert. Bei Abbrüchen versucht sie die Rückstellung in einer neuen Sitzung. Falls der Regler offline bleibt, kann die vorübergehende Rolle bis zum nächsten erfolgreichen Versuch bestehen bleiben. Auch nach einem Neustart wird die Rückstellung vor dem normalen Abruf geprüft. Bei dauerhaftem Fehler unter **System → Einstellungen → Bedienteil auswählen** nachsehen, bevor die Integration entfernt wird. Die automatischen Abfragen und die Taste zur Aktualisierung ändern keine Heizparameter.

Die Ansichten in `dashboard.yaml` sind eine Vorlage. Ohne Freischaltung kann die Fachhandwerkeransicht entfallen. Die Vorlage enthält eine Verlaufsgrafik mit Kesselvorlauf, Rücklauf und Vorlaufsoll. Das Soll stammt aus der Vollabfrage und hat damit eine gröbere Zeitauflösung.

## Einmalige Änderung am Heizkreis ab 0.6.0

**Versionshinweis ab 0.9.2**

Mit freigeschaltetem Fachhandwerkerzugang kannst du auf jedem Softwarestand eine einzelne Änderung bestätigen. Bei einer unbestätigten oder fehlenden Version erscheint eine Warnung bei der Auswahl und vor dem Speichern. Dasselbe gilt, wenn nach einem Neustart nur ein gespeicherter Versionswert vorliegt oder die letzte Abfrage fehlgeschlagen ist. Tasten und Schrittweiten können abweichen. Den Ausgangswert notieren und das Ergebnis am Gerät prüfen.

| Quelle | Bestätigte Softwarestände |
|---|---|
| Eigener Gerätetest | `V2.20 25.01.22` |
| Rückmeldungen von Nutzern | Bisher keine |

Wenn das Ändern der Heizkreiseinstellungen bei dir funktioniert, genügt eine [kurze Rückmeldung](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=reglerversion.md) mit der vollständigen Anzeige des Sensors **Software** einschließlich Datum und „Läuft“. Ein Testprotokoll ist dafür nicht nötig. Bestätigte Versionen übernehmen wir in die nächste Ausgabe. Bitte keinen Fachhandwerkercode veröffentlichen.

**Praxistest für 0.9.1 am 31.12.2026** · Paradigma Compact C, Software V2.20 vom 25.01.2022, deutsche Anzeige, außentemperaturgeführter Heizkreis. Der Test lief über den S-Touch-Treiber auf einem lokalen Rechner. Die Bedienung über den Home-Assistant-Optionsdialog war kein Teil dieses Gerätetests.

| Feld | Regler | Schritt | Vorher | Nach Änderung ausgelesen | Nach Rückstellung ausgelesen |
|---|---|---|---|---|---|
| Fußpunkt | V2.20 | 1 °C | 35 °C | 34 °C | 35 °C |
| Steilheit | V2.20 | 0,1 K/K | 1,3 K/K | 1,2 K/K | 1,3 K/K |
| Heizgrenze Heizbetrieb | V2.20 | 1 °C | 20 °C | 21 °C | 20 °C |
| Heizgrenze Absenken | V2.20 | 1 °C | 10 °C | 11 °C | 10 °C |
| Vorhaltezeit Aufheizen | V2.20 | 2 min | 120 min | 118 min | 120 min |

Jeder Versuch betraf ein einzelnes Feld. Nach dem Öffnen (Taste 23) sendete der Regler nur den Wert und die Bedienelemente. Der Treiber ordnet diese Teilansicht dem zuvor geprüften Feld zu. Je ein Tastendruck auf Plus (3) oder Minus (4) änderte den angezeigten Wert um den angegebenen Schritt. Gespeichert wurde nur bei passendem Zielwert (25). Nach jeder Änderung und jeder Rückstellung wurden alle elf Anlagendaten in einer neuen Sitzung abgefragt. Die übrigen zehn Werte blieben gleich. Nach jedem Versuch stimmten alle elf mit dem Ausgangszustand überein.

Bei einem Vorversuch mit Ziel 110 min zeigte ein Minusdruck 118 min. Die Zielwertprüfung verhinderte das Speichern. Eine erneute Abfrage ergab weiterhin 120 min. Für diese Reglerversion gilt am geprüften Arbeitspunkt eine Schrittweite von zwei Minuten.

Die Angaben gelten für dieses Gerät und die geprüften Werte. Andere Firmwarestände und Bereichsgrenzen wurden nicht geprüft. Das Auswechseln der Integrationsdateien setzt geänderte Reglerwerte nicht zurück.

1. Im Fachhandwerker-Modus müssen die Anlagendaten vollständig vorliegen. Das Display während des gesamten Vorgangs frei lassen.
2. Unter **Einstellungen → Geräte & Dienste → SystaTouch → Konfigurieren** die einmalige Änderung wählen. Andere Eingaben im Startformular werden dabei verworfen.
3. Ein Feld und einen absoluten Zielwert eingeben. Den angezeigten Ausgangs- und Zielwert prüfen und innerhalb von zwei Minuten bestätigen. Ohne Häkchen endet der Vorgang ohne Schreibauftrag.
4. Die Integration liest alle elf Werte, prüft den Ausgangswert und die Regelungsart „Außentemperatur“ und protokolliert den Auftrag mit bisherigem Wert vor der Bearbeitung. Eine laufende Abfrage blockiert den Auftrag. Jeder Auftrag erlaubt nur einen Plus- oder Minusdruck. Erst bei passender Anzeige des Zielwerts wird die Speichertaste ausgelöst.
5. Die Integration liest nach der Bearbeitung in einer weiteren Sitzung alle elf Werte zurück. Nur wenn der Zielwert stimmt und alle zehn übrigen Werte unverändert sind, gilt der Auftrag als bestätigt. Ein Leseerfolg verschiebt die nächste automatische Anlagendatenabfrage um 24 Stunden.

| Feld | Lokaler Bereich | Schritt je Auftrag |
|---|---|---|
| Fußpunkt | 30–40 °C | 1 °C |
| Steilheit | 1,0–1,6 K/K | 0,1 K/K |
| Heizgrenze Heizbetrieb | 16–23 °C | 1 °C |
| Heizgrenze Absenken | 6–15 °C | 1 °C |
| Vorhaltezeit | 60–180 min | 2 min |

Diese Grenzen sind für den Test um die bisherigen Werte der Anlage gewählt. Die Schrittweite des Reglers kann abweichen. Bei unklarem Ausgang, unerwartetem Wert oder Verbindungsverlust keine automatische Wiederholung und keine automatische Rückschreibung. Den tatsächlichen Wert, die Anzeige und die Bedienteilrolle vor Ort prüfen. Danach über „Anlagendaten aktualisieren“ neu lesen. Zum Zurücksetzen den protokollierten Ausgangswert nach Prüfung als eigenen Auftrag bestätigen oder direkt am Regler einstellen.

Der lokale Änderungsverlauf enthält bis zu 100 Aufträge. Der Statussensor stellt die letzten zehn im Attribut `changes` für die Markdown-Karte im Reiter „Fachhandwerker“ bereit. Bei bestehendem Dashboard nur diese Karte ergänzen. Das Protokoll bleibt beim Abschalten des Fachhandwerker-Modus erhalten und wird bei Entfernung des Integrationseintrags gelöscht. Der Recorder und Sicherungen können weiterhin Kopien enthalten.

## Manuelle Installation

1. Den Ordner `custom_components/systatouch` aus dem Paket unter `/config/custom_components/systatouch` ablegen. Die Datei `manifest.json` muss direkt darin liegen.
2. Home Assistant Core in einem geeigneten Zeitfenster neu starten.
3. Unter Einstellungen → Geräte & Dienste → Integration hinzufügen → SystaTouch die private IPv4-Adresse des Compact C eingeben. Die Adresse sollte dauerhaft zugewiesen sein.
4. Abfrage und Messzeit prüfen. Bei deutscher HA-Sprache lautet die ID des Drucksensors standardmäßig `sensor.systatouch_kesseldruck`. Die eindeutige ID von Version 0.1.0 bleibt erhalten. Vor der Verwendung für Warnungen mit der Anzeige am Kessel vergleichen.
5. Optional `dashboard.yaml` als Rohkonfiguration eines neuen, leeren Dashboards verwenden. Bei abweichender Sprache, Namenskonflikten oder umbenannten Entitäten die IDs anpassen. Die Displaykarte ist in der Integration enthalten.

Zum Entfernen den Eintrag unter Geräte & Dienste löschen, den Integrationsordner entfernen und Core neu starten.

## Optionen

Unter Einstellungen → Geräte & Dienste → SystaTouch → Konfigurieren lassen sich die folgenden Werte ändern. Beim Speichern geänderter Optionen lädt Home Assistant nur diesen Eintrag neu. Dabei startet die Vollabfrage erneut und die Sensoren können kurz nicht verfügbar sein. Heizungsparameter bleiben unverändert.

| Option | Standard | Bereich |
|---|---:|---|
| Kesselintervall | 15 min | 5–120 min |
| Vollabfrage | 6 h | 1–24 h, mindestens das Kesselintervall |
| Zusätzliche Versuche | 0 | 0–2, je 10 s Pause |
| Wartezeit nach Seitenwechsel | 850 ms | 500–3000 ms |
| Zeitlimit je Menüseite | 5 s | 4–30 s |
| Erweiterte Diagnose | aus | an oder aus |

Bei Zeitüberschreitung, belegtem Display, Netzwerkfehler oder Teilergebnis kann SystaTouch die Sitzung wiederholen. Dabei bleibt die Ablesung mit den meisten Messwerten erhalten. Ablehnungen und geänderte Geräteidentitäten lösen keine Wiederholung aus. Ein permanentes Zeitlimit für die Gesamtsitzung bleibt bestehen. Die erweiterte Diagnose erfasst zusätzlich den letzten Abbruch, Zeiten, Tasten, bekannte Menütexte und Paketstatistiken. Siehe [Diagnose und Fehlermeldungen](DIAGNOSE.md). Die Integration schreibt keine Sitzungsdaten oder freien Displaytexte ins Protokoll.

## Verhalten

Die Geräteerkennung adressiert ausschließlich die konfigurierte IP und prüft bei jedem Abruf die Gerätekennung. Notwendig sind lokaler UDP-Zugriff auf Port 8001 und den vom Regler gemeldeten S-Touch-Port. Im Grundbetrieb werden IP und Gerätekennung gespeichert. Der Diagnoseexport enthält keine Sitzungsdaten und keine Netzwerkinformationen.

Die erste Abfrage läuft beim Einrichten im Hintergrund. Mit den Standardwerten nach der ersten Vollabfrage werden Druck, Vorlauf, Rücklauf, Kesselstatus, Betriebsstunden und Starts alle 15 Minuten gelesen. Die Kurzabfrage endet nach der Zählerseite (im Test rund 19 Sekunden). Alle sechs Stunden ersetzt ein vollständiger Durchlauf die Kurzabfrage. Für eine Einzelmessung die Aktion `homeassistant.update_entity` für den Drucksensor verwenden. Die Anzeige ist bei einem vollständigen Durchlauf ungefähr eine Minute belegt. Ein bereits belegtes Bedienteil wird nicht übernommen. Die normale Menüfolge öffnet ausschließlich Ansichten und blättert zwischen ihnen. Es gibt keinen Dienst für frei wählbare Berührungen.

Der Druck muss zwei Sekunden lang stabil angezeigt werden. Fehlt die Grundmessung, sind die Kesselsensoren nicht verfügbar. Die übrigen Messwerte behalten bei Kurzabfragen und Verbindungsfehlern den Stand der letzten Vollabfrage. Die Diagnose zeigt deren Zeitpunkt unter `last_full` und den letzten Abfragetyp unter `scope`. Die letzte Ablesung im Dashboard bezieht sich auch auf Kurzabfragen. Liefert eine reguläre Vollabfrage den Druck, aber nur einen Teil der Daten, erfolgt beim nächsten Kesseltermin einmalig eine weitere Vollabfrage. Das reguläre Sechs-Stunden-Raster bleibt erhalten. Fehlende Werte im jeweils abgefragten Bereich werden als nicht verfügbar markiert. Eine unvollständige Vollabfrage bleibt bis zur nächsten erfolgreichen Vollabfrage erkennbar. Die Diagnose nennt die fehlende Seite, soweit bekannt. Der Status wechselt auf unvollständig. Alte Daten werden weder als aktuell gemeldet noch durch Null ersetzt.

## Tests und Lizenz

- Offline mit Python 3.14 im Projektordner `python3 -B -m unittest discover -s tests`
- In einer eigenen Umgebung mit homeassistant==2026.12.4 den isolierten Test `python3 -B tests/core.py` ausführen. Er nutzt eine temporäre Konfiguration und simuliert Messwerte.
- Für die Ablesung vom eigenen Gerät optional `python3 -B tests/core.py --live REGLER_IP` verwenden. Belegung und Erholung werden anschließend lokal simuliert. Mit dem zusätzlichen Argument `--stall` pausiert die isolierte Testinstanz beim Wechsel zur Komfortseite 4,8 Sekunden. Die produktive HA-Instanz ist daran nicht beteiligt.
- Der isolierte Test `python3 -B tests/installer_core.py` simuliert den Fachhandwerker-Modus. Mit `--live REGLER_IP` fragt er den Code verdeckt ab und liest die Anlagendaten am echten Regler. Die reguläre Kesselabfrage ist in diesem Test simuliert.
- Für einen einzelnen lesenden Durchlauf mit maskiertem Diagnosebericht `python3 -B tests/live_read.py REGLER_IP` ausführen. Dabei die nächste automatische Abfrage von Home Assistant beachten.
- Der Test `python3 -B tests/startup_core.py` prüft den gestaffelten Start. Mit `python3 package.py` das Installationspaket in `dist/` erstellen.

GPL-3.0-or-later, siehe LICENSE. Die Python-Implementierung in protocol.py ist eine Teilportierung der Display-Kommunikation von [SystaPi 3.1](https://github.com/beep-projects/SystaPi/tree/3.1) mit eigener Menüerkennung und Messwertauswertung. Copyright (c) 2025, The beep-projects contributors. Keine offizielle Software von Paradigma.

## Virtuelles Display ab 0.8.0-beta.1

Alle Dateien einschließlich display-card.js kopieren, Core neu starten und
das Dashboard neu laden. Die Integration registriert die Karte selbst.
Die Karte `custom:systatouch-display` benötigt ein HA-Administratorkonto.
Bei mehreren Reglern zusätzlich `entry_id` der Konfiguration setzen.

„Display öffnen“ startet eine eigene Lesesitzung. Der Aufbau dauert am
Testgerät etwa 15 Sekunden. Kessel, Heizkreis und Warmwasser bieten insgesamt
14 Zielseiten. Für den Rückweg durchläuft der Leser bei Bedarf weitere bekannte
Seiten. Bei unbekannter Seite hält er an. Keine freie Tasteneingabe. Keine
Änderungen an Sollwerten und kein Wechsel der Bedienteilrolle.
„Seitendiagnose prüfen“ zeigt Positionen, erkannte Einheiten und Tastengeometrie.
Nur der lokale JSON-Download wird angeboten. Solar und Pellet sind noch offen.

Bei belegtem Display später erneut versuchen. Automatische Abfragen warten
auf dieselbe Sperre. „Trennen“, Verbindungsende, 90 Sekunden ohne Eingabe
oder spätestens fünf Minuten beenden die Sitzung. „Reglerantwort“ misst vom
Serverauftrag bis zum Empfang der erwarteten Felder, ohne Browserlaufzeit.

## Menübaum ab 0.8.0-beta.4

Die aktuelle Seite bleibt grün mit „Hier“ markiert. Unterstrichene Ziele
können vom aktuellen Standort aus geöffnet werden. Die Symbole ändern sich
beim Aufruf einer Seite nicht.

- ● Von SystaTouch unterstützt
- ◆ Durch die Erkundung entdeckt
- 🔒 Erkannt und für die Bedienung gesperrt

Zusätzliche Menüpunkte erscheinen unter „Aus der Erkundung“. Sie dienen
zur Orientierung. Die Navigation erfolgt über „Menü erkunden“ und die
aktuell am Regler geprüften Tasten. Die Karte verwendet keine Besuchsmarken
mehr. Alte Bestätigungslisten werden ignoriert. Vorhandene Strukturdaten
bleiben nutzbar.

Pro Konfigurationseintrag merkt sich HA bis zu zwölf
unbekannte Strukturen. Eine Abweichung muss bei Ablauf der Seitenfrist
mindestens eine Sekunde stabil gewesen sein und Felder und Tasten enthalten.
Es werden nur Geometrie, Tastenkennungen, Einheiten, erwarteter Schritt und
vorgegebenes Navigationsziel gespeichert. Strukturgleiche Seiten können
zusammenfallen. „Neu entdeckt“ ist ein Diagnosehinweis und gibt keine
zusätzlichen Tastendrücke frei. Beim Entfernen der Integration entfällt
die Historie. Nach dem Update das Dashboard einmal vollständig neu laden.

## Menü erkunden ab 0.8.0-beta.3

Im Dashboard „Display“ die separate Schaltfläche „Menü erkunden“ wählen.
Die normale Ansicht bleibt verfügbar. Die Erkundung zeigt die tatsächlich
empfangenen Beschriftungen mit Positionen und Tastenflächen. Nur ausdrücklich
freigegebene Navigation wird angeboten. Die Karte sendet keine frei gewählten
Koordinaten. Ein Eintrag im Hauptmenü belegt keine installierte Hardware.
Am getesteten Compact C führen Solar und Speicher zurück zur Übersicht.

Zum Beispiel System → Kontrolle → Weiter oder Heizkreis → Untermenü →
Messwerte. Auf jeder Seite werden Titel, erwarteter Navigationskontext und
Tastenposition erneut geprüft. Bei unbekannten Funktionen stehen die
Beschriftungen und die gesperrten Tasten zur Diagnose bereit. Bei fehlendem
Rückweg trennen. Keine Bedienung von Boost, Reset, Sprachwahl oder Editoren.
Nur sichtbare Listeneinträge werden ausgewertet. Es gibt keinen automatischen
Suchlauf und keine Freigabe durch wiederholte Beobachtung.

Die Ansicht für Administratoren kann aktuelle Messwerte und vertrauliche
Anzeigetexte enthalten. Vor einer Weitergabe „Erkundete Seiten“ aufklappen,
Strukturdaten prüfen und „Erkundung als JSON speichern“ wählen. Bis zu 48
unterschiedliche Strukturen pro Regler enthalten den geprüften Menüpfad,
Feldpositionen, erkannte Einheiten, eine feste Auswahl von Menünamen und
Tastengeometrie. Freie Displaytexte, Messwerte und Adressen werden weder
als Erkundung gespeichert noch in die Datei übernommen. Strukturgleiche
Seiten mit verschiedenen freien Texten können zusammenfallen. Keine automatische
Übermittlung. Das Entfernen des Konfigurationseintrags löscht die Historie.
