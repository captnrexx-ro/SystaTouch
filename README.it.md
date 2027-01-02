# SystaTouch per Home Assistant

[Deutsch](README.md) · [English](README.en.md) · **Italiano** · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Français](README.fr.md) · [Español](README.es.md)

SystaTouch legge i dati del regolatore Paradigma Compact C sulla rete locale e offre un display virtuale con una mappa dei menu. Non servono un server aggiuntivo o un account cloud.

**Compatibilità della versione 0.10.1** · I test sono stati eseguiti con Compact C 2.20 e **display in tedesco**. Il lettore riconosce le pagine dalle diciture tedesche. L'interfaccia di Home Assistant può essere in inglese. Se rileva un SystaComfort II o un regolatore sconosciuto, la configurazione si interrompe prima di accedere al display. Il rilevamento di SystaComfort II è stato simulato. Puoi [segnalare il modello](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=regler.md) con i dati anonimi della configurazione.

## Funzioni disponibili

- Leggi pressione, temperature di mandata e ritorno, ore di funzionamento e numero di avviamenti della caldaia. Controlla circuito di riscaldamento, temperatura esterna, acqua calda, ricircolo e stato del sistema.
- Consulta sul display virtuale i tre programmi di riscaldamento e quelli per acqua calda e ricircolo. La schermata della scheda SD mostra solo lo stato.
- In modalità installatore puoi leggere altri undici parametri e richiedere la diagnostica della caldaia. La richiesta istantanea non misura il tempo effettivo di funzionamento del bruciatore. A ogni lettura il display viene liberato e per la successiva serve una nuova autenticazione con il codice salvato. Il ruolo principale termina alla chiusura della diagnosi o dopo 60 minuti di inattività.

## In sviluppo

- **0.11.0 e 0.12.0 · In prova** — Guasti delle sonde e della caldaia, notifiche facoltative, controllo su variazione del codice Modbus e comando della pompa del circuito in percentuale. Confronto delle impostazioni prima e dopo la manutenzione, tre rapporti stampabili ed esportazione JSON/CSV. I rapporti e i suggerimenti per Modula NT sono in tedesco.
- **0.13.0 · Prototipo** — Lettura delle misure via UDP 7260 senza occupare il display.
- **0.14.0 e 0.15.0 · In programma** — Verifica della plausibilità, studio della sincronizzazione facoltativa dell'orologio e confronto dei testi del display in più lingue.

## Uso con Modbus

Per letture frequenti consigliamo [l'integrazione Paradigma di nussfuellung](https://github.com/nussfuellung/paradigma-homeassistant). Modbus TCP lascia libero il display. Nella nostra prova ha rilevato due cariche del bollitore di 11 e 12 minuti, con la postcircolazione della pompa, tra due letture complete di SystaTouch a sei ore di distanza. Usa SystaTouch per il display, i programmi e il monitoraggio a lungo termine della pressione e della curva di riscaldamento. Per ogni misura scegli una sola fonte per le statistiche.

## Installazione

1. Esegui un backup. Cerca **SystaTouch** in HACS. Se manca, aggiungi `https://github.com/captnrexx-ro/SystaTouch` come repository personalizzato di tipo **Integration**. In alternativa copia `custom_components/systatouch` dallo ZIP della versione in `/config/custom_components/systatouch`.
2. Riavvia Home Assistant Core. In **Impostazioni → Dispositivi e servizi → Aggiungi integrazione** scegli SystaTouch e inserisci l'IPv4 locale del regolatore. Consenti il traffico UDP locale sulla porta 8001 e sulla porta S-Touch indicata dal regolatore.
3. Controlla le prime letture. I valori ripristinati hanno l'attributo `systatouch_restored` fino all'aggiornamento. Se il display è occupato, riprova più tardi. Per il display virtuale servono diritti di amministratore. Puoi importare [dashboard.yaml](dashboard.yaml) in una nuova plancia vuota adattando gli ID delle entità.

## Accesso e riservatezza

Le modifiche al circuito sono sperimentali. Richiedono l'accesso installatore e una conferma per ogni modifica. Compare un avviso per le versioni non verificate. Leggi la [guida in tedesco](ANLEITUNG.md) e controlla ogni valore sul regolatore. Il codice salvato rimane in chiaro e può finire nei backup. Per impianti solari, a pellet o con menu diversi puoi [segnalare una pagina](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=menue.md). Controlla la [diagnostica](DIAGNOSE.md) e ometti dati personali, codici e backup.

Progetto indipendente da Paradigma. Parte della comunicazione con il display deriva da [SystaPi 3.1](https://github.com/beep-projects/SystaPi/tree/3.1), © 2025 The beep-projects contributors. [GPL-3.0-or-later](LICENSE).
