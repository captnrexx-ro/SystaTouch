# Diagnose und Fehlermeldungen

## Abfrage bleibt unvollständig

1. Nach einem Neustart mindestens fünf Minuten warten. Der Sensor **Abfrage** nennt offene Bereiche in `startup_pending`. Während `startup_running` aktiv ist, können Wiederholungen folgen.
2. Andere S-Touch-Sitzungen schließen und den nächsten Abruf abwarten. Die Diagnose des Integrationseintrags enthält unter `startup.attempts` den Bereich, den Startzeitpunkt relativ zum Start von Home Assistant und das Ergebnis jedes Versuchs.
3. Bei wiederholten Fehlern in den Optionen die erweiterte Diagnose aktivieren. Das Speichern lädt den Eintrag neu. Den Fehler erneut beobachten und die Diagnose unter **Einstellungen → Geräte & Dienste → SystaTouch** herunterladen.
4. Für einen Fehlerbericht genügen meist Versionen, Bereich, erwartete Anzeige, Ergebnis und gegebenenfalls die letzte fehlerhafte Seite. Vor dem Teilen die Datei selbst prüfen.

Wenn die Warmwassererwärmung gesperrt ist, fehlt am Regler der aktive Sollwert. Das Attribut `warmwasser_gesperrt` erklärt in diesem Fall den unbekannten Wert.

## Unbekannte Seiten, Solar und Pellet

Auf der Displaykarte als Administrator **Menü erkunden** öffnen. Über die angebotenen Menüpunkte zur betreffenden Seite navigieren. Bei einer gesperrten Taste oder unklarem Rückweg die Sitzung trennen. Unter **Erkundete Seiten** die Struktur prüfen und **Erkundung als JSON speichern** wählen. Nur den benötigten Ausschnitt mit Regler, Softwareversion, Sprache und Menüpfad melden.

Keine Seriennummern, IP-Adressen, Zugangscodes, Tokens, ungeschwärzten Bildschirmfotos oder vollständigen HA-Sicherungen in ein öffentliches Issue stellen. Bei einem unklaren Schreibvorgang zuerst den Zustand vor Ort prüfen und den Auftrag nicht automatisch wiederholen.
