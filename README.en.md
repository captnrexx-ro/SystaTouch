# SystaTouch for Home Assistant

[Deutsch](README.md) · **English** · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Français](README.fr.md) · [Español](README.es.md)

**Controller discovery** – Setup continues only for Compact C. If SystaTouch detects a SystaComfort II or an unknown controller, it stops before accessing the display. You can copy the anonymous device report and [report your model](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=regler.md). SystaComfort II discovery has only been tested with simulated replies.

SystaTouch reads a Paradigma Compact C heating controller directly over the local network. It does not require a separate server or a cloud account. This is an independent community project with no affiliation to the manufacturer.

**Compatibility.** Tested with Compact C 2.20 using German display labels. Home Assistant can use English. The controller must display German text because the reader checks page labels before navigating. Other firmware, solar and pellet systems have not been verified.

## 0.11.0 – Fault monitoring and notifications

- SystaTouch automatically detects sensor and boiler faults. A change in a Modbus fault code can also trigger a targeted check.
- Home Assistant can send optional notifications. For known Modula NT faults, messages include a description and troubleshooting guidance in German.
- Extended diagnostics show the heating circuit status and the heating circuit pump command (PHK) as a percentage.

Extra checks and notifications are off by default. In the integration options, select fault monitoring and choose a notify entity or use the `systatouch_fault` event in an automation. Diagnostic values reflect the last manual reading.

## 🚀 Coming soon

### 0.12.0 – Maintenance and reports

- Save settings automatically or on demand and compare two snapshots taken before and after a service visit.
- Print a system overview, a maintenance worksheet or a change report for your technician, or save them as PDFs. Reports are in German.
- Review operating hours and boiler starts over the selected period and export the data as JSON or CSV.

### 0.13.0 – Measurements without display access

A separate prototype reads measurements over UDP 7260. We are testing which readings we can identify reliably and how data collection works alongside the virtual display.

### 0.14.0 and 0.15.0 – Planned work

- **0.14.0** will focus on checking readings and settings for inconsistencies. We are also investigating how to detect clock drift and offer optional clock synchronization.
- **0.15.0** will lay the groundwork for recognizing display pages in other languages. We plan to compare actual labels with the manuals. The stable release still requires German on the controller.

**Using solar thermal collectors, a pellet boiler or a different controller configuration?** Help us support more systems. [Tell us about a menu page](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=menue.md) and include your controller model, software version and the values you'd like to read. Please leave out personal details and access codes.

## Features

- Monitor boiler pressure, flow and return temperatures, operating hours and starts.
- In installer mode, request a boiler diagnostic sample with pump or valve overrun, minimum runtime, model and timestamped demand. The session holds the master role until you end it or leave it idle for 60 minutes. Each sample releases the display and requires fresh authentication using the stored code. This is a snapshot of controller demand. It cannot establish actual burner runtime.
- Read the heating circuit, outdoor temperature, hot water, circulation and system status.
- Browse the virtual display and read three heating schedules, hot water and circulation schedules on demand.
- After startup, cached values carry the `systatouch_restored` attribute until each fresh reading arrives. An open display session can delay automatic reads.

## Using SystaTouch alongside Modbus

For frequent readings we recommend [nussfuellung’s Paradigma integration](https://github.com/nussfuellung/paradigma-homeassistant). It uses Modbus TCP and leaves the virtual display free. Its domestic hot water status is particularly useful. In our test, Modbus captured two tank heating cycles lasting 11 and 12 minutes and recorded the pump overrun after each cycle. Both cycles fell between full SystaTouch reads scheduled six hours apart.

- **Modbus** for temperature trends, operating states and short events such as tank heating.
- **SystaTouch** for the virtual display, on-demand schedules and long-term monitoring of boiler pressure and heating curve settings. Installer mode also supports selected heating circuit changes after confirmation. Read the [German instructions](ANLEITUNG.md) first.

On our test system, Paradigma 2.6.4 provided 24 entities. In installer mode, SystaTouch provided 46 entities in 0.9.2 and 52 in 0.10.0. These counts include controls and vary by system and configuration. For overlapping measurements, choose one source per metric for long-term statistics.

## Installation

1. Back up your configuration. In HACS, search for **SystaTouch** and download the integration. If it is not yet listed, add `https://github.com/captnrexx-ro/SystaTouch` as a custom repository of type **Integration**, then download SystaTouch. For a manual installation, extract the release ZIP and copy `custom_components/systatouch` to `/config/custom_components/systatouch`.
2. Restart Home Assistant Core. Open **Settings → Devices & services → Add integration → SystaTouch** and enter the local IPv4 address of the controller. Allow local UDP traffic to port 8001 and the S-Touch port announced by the controller.
3. Check the first readings. The reader shares the controller display with other clients. If it is busy, close the other session and retry later.
4. Optionally import [dashboard.yaml](dashboard.yaml) into a new empty dashboard. Adapt the German entity IDs to your installation. The virtual display requires a Home Assistant administrator account.

## Installer access and privacy

The optional installer mode reads eleven additional settings. Heating adjustments remain experimental and require installer access and explicit confirmation on every version. SystaTouch warns when the software version is unverified. To [confirm a version](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=reglerversion.md), send the full software string with the date and a short “heating adjustments work”. See the [Compact C V2.20 test results](ANLEITUNG.md#einmalige-änderung-am-heizkreis-ab-060) for the observed step sizes and restored values. Check each change on the controller. Home Assistant stores the installer code locally in plain text and may include it in backups. Review diagnostic data before sharing it. Never post credentials or complete backups.

[German user guide](ANLEITUNG.md) · [Diagnostics](DIAGNOSE.md) · [License](LICENSE)

Parts of the display communication are based on [SystaPi 3.1](https://github.com/beep-projects/SystaPi/tree/3.1), copyright (c) 2025, The beep-projects contributors. GPL-3.0-or-later.
