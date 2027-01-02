"""Read-only Compact C observations. No Modbus register is a boiler code."""

import re
from datetime import datetime

FIELDS = {"probe_fault": "--", "boiler_fault": "----"}

# Modula NT TH-2287, 09/11 V1.1, 13.2. Only explicit E codes, never bare numbers.
NT = {
    "00": ("Parameterspeicher nicht erkannt", "Parameterspeicher und Anschluss", 65),
    "01": ("Sicherheitsparameter passen nicht", "Zuordnung des Parameterspeichers", 65),
    "02": ("Kurzschluss am Vorlauffühler", "Vorlauffühler und Leitung", 65),
    "03": ("Unterbrechung am Vorlauffühler", "Vorlauffühler und Leitung", 65),
    "04": ("Wärmetauscher zu kalt", "Fühler und Durchfluss", 66),
    "05": ("Wärmetauscher zu heiß", "Fühler und Durchfluss", 66),
    "06": ("Kurzschluss am Rücklauffühler", "Rücklauffühler und Leitung", 66),
    "07": ("Unterbrechung am Rücklauffühler", "Rücklauffühler und Leitung", 66),
    "08": ("Rücklauf zu kalt", "Temperaturmessung und Durchfluss", 66),
    "09": ("Rücklauf zu heiß", "Temperaturmessung und Durchfluss", 67),
    "10": ("Zu hohe Temperaturspreizung", "Durchfluss und Temperaturfühler", 67),
    "11": ("Zu hohe Temperaturspreizung", "Durchfluss und Temperaturfühler", 67),
    "12": ("Temperaturgrenze am Wärmetauscher", "Durchfluss und Temperaturfühler", 68),
    "14": (
        "Brenner zündet nach fünf Versuchen nicht",
        "Zündung und Flammenerkennung",
        68,
    ),
    "16": ("Unplausibles Flammensignal", "Flammenerkennung", 69),
    "17": ("Störung am Gasventil", "Gasventil und Ansteuerung", 69),
    "34": ("Gebläsefehler", "Gebläse und Anschluss", 69),
    "35": (
        "Vor- und Rücklauf möglicherweise vertauscht",
        "Fühlerzuordnung und Flussrichtung",
        69,
    ),
    "36": ("Flamme fünfmal erloschen", "Flammenstabilität", 69),
    "37": ("Keine zuverlässige Kommunikation mit SU", "SU und Verbindung", 70),
    "38": ("Keine zuverlässige Kommunikation mit SCU", "SCU und Verbindung", 70),
    "39": ("Sperre am Blockiereingang", "Eingang und externe Sperren", 70),
    "40": ("Störung der Wärmerückgewinnung", "Wärmerückgewinnung und Anbindung", 70),
}


def describe(field, code, nt=False):
    if field == "probe_fault" and code == "10":
        return (
            "Außentemperaturfühler TA",
            "Fühler und Verkabelung",
            "Compact C TH-2884, S. 60",
        )
    if (
        field == "boiler_fault"
        and nt
        and (m := re.fullmatch(r"E:?(\d{2})", code))
        and (item := NT.get(m[1]))
    ):
        title, check, page = item
        return title, check, f"Modula NT TH-2287, Kap. 13.2, S. {page}"
    return "Nicht zugeordnete Anzeige", "Gerätetyp und Originalcode", "Geräteanleitung"


def modbus_value(raw):
    if raw in ("no_error", "0"):
        return "0"
    if isinstance(raw, str) and re.fullmatch(r"[0-9]{1,5}", raw) and int(raw) <= 65535:
        return str(int(raw))
    return None


def sample(data):
    fields = {}
    for key, clear in FIELDS.items():
        raw = data.get(key)
        if not isinstance(raw, str) or not (value := raw.strip()):
            return None
        if value != clear and (
            not any(c.isalnum() for c in value)
            or value.lower() in ("unknown", "unavailable", "none")
            or not value.isprintable()
        ):
            return None
        fields[key] = value
    return fields


def confirmed_pair(data, previous):
    """Keep both channels from the same confirmed display observation."""
    if data.get("complete") and (pair := sample(data)):
        return pair
    return sample(previous) or {}


def observe(events, fields, now, remind_hours=0):
    """Update persisted episodes per channel. Durations bound observations only."""
    changes = []
    stamp = now.isoformat()
    for key, clear in FIELDS.items():
        code = fields[key]
        active = next(
            (e for e in events if e["field"] == key and not e.get("end")), None
        )
        if active and active["code"] == code:
            if (
                remind_hours
                and (now - datetime.fromisoformat(active["sent"])).total_seconds()
                >= remind_hours * 3600
            ):
                active["sent"] = stamp
                changes.append(("reminder", active.copy()))
            continue
        if active:
            duration = (now - datetime.fromisoformat(active["start"])).total_seconds()
            active.update(end=stamp, seconds=max(0, int(duration)))
            if code == clear:
                changes.append(("cleared", active.copy()))
        if code != clear:
            event = {"field": key, "code": code, "start": stamp, "sent": stamp}
            events.insert(0, event)
            changes.append(("changed" if active else "started", event.copy()))
    closed = [e for e in events if e.get("end")]
    for item in closed[20:]:
        events.remove(item)
    return changes
