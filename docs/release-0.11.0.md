## Störungen erkennen und die Heizkreispumpe prüfen

SystaTouch verfolgt Fühler- und Kesselstörungen getrennt. Bei unvollständiger Ablesung bleibt der letzte bestätigte Stand erhalten. Wer Modbus bereits nutzt, kann bei einem geänderten Störcode gezielt nachlesen lassen.

Unter **Konfigurieren → Störungsüberwachung konfigurieren** lassen sich zusätzliche Abfragen und Benachrichtigungen einschalten. Beides ist standardmäßig aus. Für eigene Automationen steht das Ereignis `systatouch_fault` bereit. Das Profil Modula NT ergänzt bei bekannten Fehlern Hinweise für den Fachbetrieb.

Die manuelle Kesseldiagnose zeigt jetzt auch Heizkreisstatus und Pumpenansteuerung PHK. Beide Werte stammen aus derselben Sitzung. Wer die Dashboardvorlage bereits übernommen hat, kann die beiden Sensoren aus der neuen Vorlage ergänzen.

Getestet mit Compact C V2.20 und deutscher Displayanzeige. Die erweiterte Diagnose und das Auslesen der störungsfreien Anlage wurden am Gerät geprüft. Störungen und Entwarnungen wurden simuliert.

## English

SystaTouch now tracks probe and boiler faults separately. Extra checks and notifications are opt-in. You can trigger a targeted reading from a Modbus fault code change or use the `systatouch_fault` event in your own automation. Fault messages and Modula NT guidance are in German. On-demand diagnostics now include heating circuit status and the PHK pump command. The controller display must use German.

[Anleitung](https://github.com/captnrexx-ro/SystaTouch/blob/v0.11.0/ANLEITUNG.md) · [English instructions](https://github.com/captnrexx-ro/SystaTouch/blob/v0.11.0/README.en.md)
