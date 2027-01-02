# SystaTouch voor Home Assistant

[Deutsch](README.md) · [English](README.en.md) · [Italiano](README.it.md) · **Nederlands** · [Polski](README.pl.md) · [Français](README.fr.md) · [Español](README.es.md)

Met SystaTouch lees je een Paradigma Compact C uit via je lokale netwerk. Je krijgt een virtueel display met een menuoverzicht. Een extra server of cloudaccount is overbodig.

**Compatibiliteit van 0.10.1** · Getest met Compact C 2.20 en een **Duitstalig display**. De integratie herkent schermen aan de Duitse teksten. Home Assistant mag in het Engels staan. Bij een SystaComfort II of onbekende regelaar stopt de installatie voordat het display wordt geopend. De herkenning van de SystaComfort II is alleen met gesimuleerde antwoorden getest. Je kunt [je model doorgeven](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=regler.md) met de anonieme gegevens uit de configuratie.

## Beschikbare functies

- Bekijk keteldruk, aanvoer- en retourtemperatuur, bedrijfsuren en starts. Volg het verwarmingscircuit, de buitentemperatuur, warm water, circulatie en systeemstatus.
- Raadpleeg de drie verwarmingsprogramma’s en de tijdprogramma’s voor warm water en circulatie op het virtuele display. Van de SD-kaart zie je alleen de status.
- In de installateursmodus kun je elf extra instellingen uitlezen en keteldiagnose opvragen. De actuele warmtevraag zegt niets over de werkelijke branderduur. Na elke meting komt het display vrij. Voor de volgende meting is opnieuw aanmelden met de opgeslagen code nodig. De hoofdbediening blijft actief totdat je de diagnose afsluit of 60 minuten niets doet.

## In ontwikkeling

- **0.11.0 en 0.12.0 · In de praktijk getest in proefversies** — Sensor- en ketelstoringen, optionele meldingen, controle bij een gewijzigde Modbus-storingscode en pompaansturing in procenten. Vergelijk instellingen voor en na onderhoud, druk drie soorten rapporten af en exporteer JSON/CSV. Rapporten en tips voor Modula NT zijn in het Duits.
- **0.13.0 · Prototype** — Meetwaarden via UDP 7260 uitlezen terwijl het display vrij blijft.
- **0.14.0 en 0.15.0 · Gepland** — Meetwaarden op plausibiliteit controleren, optionele kloksynchronisatie onderzoeken en displayteksten in verschillende talen vergelijken.

## Samen met Modbus

Voor frequente metingen raden we [de Paradigma-integratie van nussfuellung](https://github.com/nussfuellung/paradigma-homeassistant) aan. Modbus TCP houdt het display vrij. Tijdens onze test registreerde Modbus twee opwarmcycli van 11 en 12 minuten en het nadraaien van de pomp. Beide vielen tussen twee volledige SystaTouch-metingen met zes uur ertussen. Gebruik SystaTouch voor het display, de tijdprogramma’s en langdurige bewaking van keteldruk en verwarmingscurve. Kies per meetwaarde één bron voor de langetermijnstatistieken.

## Installatie

1. Maak een back-up. Zoek **SystaTouch** in HACS. Ontbreekt het, voeg dan `https://github.com/captnrexx-ro/SystaTouch` toe als aangepaste repository van het type **Integration**. Je kunt ook `custom_components/systatouch` uit het ZIP-bestand van de release naar `/config/custom_components/systatouch` kopiëren.
2. Herstart Home Assistant Core. Kies **Instellingen → Apparaten en diensten → Integratie toevoegen → SystaTouch**. Vul het lokale IPv4-adres van de regelaar in. Sta lokaal UDP-verkeer toe op poort 8001 en de S-Touch-poort die de regelaar opgeeft.
3. Controleer de eerste metingen. Herstelde waarden houden het attribuut `systatouch_restored` tot de eerstvolgende meting. Probeer het later opnieuw als het display bezet is. Voor het virtuele display heb je beheerdersrechten nodig. Importeer eventueel [dashboard.yaml](dashboard.yaml) in een leeg dashboard en pas de entiteits-ID’s aan.

## Toegang en privacy

Het wijzigen van verwarmingsinstellingen is experimenteel. Hiervoor zijn installateurstoegang en een bevestiging per wijziging nodig. Bij een onbevestigde versie verschijnt een waarschuwing. Lees de [Duitse handleiding](ANLEITUNG.md) en controleer elke wijziging op de regelaar. De opgeslagen code staat lokaal in leesbare tekst en kan in back-ups terechtkomen. Bij zonnecollectoren, pelletketels of afwijkende menu’s kun je [een pagina melden](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=menue.md). Controleer de [diagnosegegevens](DIAGNOSE.md) en deel geen persoonsgegevens, codes of back-ups.

Onafhankelijk project zonder band met Paradigma. De communicatie met het display is deels gebaseerd op [SystaPi 3.1](https://github.com/beep-projects/SystaPi/tree/3.1), © 2025 The beep-projects contributors. [GPL-3.0-or-later](LICENSE).
