"""Known German Compact C display pages and a strictly read-only route.

Coordinates on the left identify labels. Values on the right are accepted
only in the context of their page. No page can request a value edit.
"""

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Page:
    name: str
    labels: dict[tuple[int, int], str]
    button: int | None
    values: dict[str, tuple[int, int]] = field(default_factory=dict)
    row: int = 0

    def water_blocked(self, labels):
        return (
            self.name in ("hot water", "water return")
            and labels.get((20, 87)) == "Warmwassererwärmung gesperrt"
            and not labels.get((300, 86))
        )

    def matches(self, labels):
        if self.water_blocked(labels):
            labels = {**labels, (20, 87): "Warmwasser Soll"}
        return all(labels.get(pos) == value for pos, value in self.labels.items())


# Only navigation buttons are legal. Never press editable values, +/-,
# program controls, or the hot water and circulation boost buttons.
BOUNDS = {
    1: (10, 210, 51, 237),
    9: (10, 210, 51, 237),
    5: (170, 210, 211, 237),
    17: (268, 210, 309, 237),
    21: (20, 36, 290, 206),
    22: (268, 210, 309, 237),
    32: (86, 36, 156, 106),
    33: (8, 36, 78, 106),
    35: (8, 137, 78, 207),
}


def action(page, buttons):
    key = page.button
    if key is None or key not in BOUNDS or buttons.get(key) != BOUNDS[key]:
        return None
    if key == 22 and buttons.get(21) != BOUNDS[21]:
        return None
    left, top, right, bottom = BOUNDS[key]
    y = page.row or (top + bottom) // 2
    if not top < y < bottom:
        return None
    return key, (left + right) // 2, y


def number(raw, unit):
    if not raw:
        return None
    if unit == "°C":
        if re.fullmatch(r"-?\d{1,3}(?:[.,]\d)? °C", raw):
            return float(raw[:-3].replace(",", "."))
    elif re.fullmatch(r"\d{1,9}" + unit, raw):
        return int(raw.removesuffix(unit))
    return None


def read_value(key, raw):
    if key in ("water_follows_heating", "circulation_follows_water"):
        return raw if raw in ("Ja", "Nein") else None
    if key in ("hours", "starts"):
        return number(raw, " h" if key == "hours" else "")
    if key.endswith("_temp"):
        return number(raw, "°C")
    if not raw or len(raw) > 100:
        return None
    return " ".join(raw.split())


def main(key):
    return Page(
        "overview",
        {
            (43, 107): "Heiz-",
            (121, 107): "Warm-",
            (43, 208): "System",
            (121, 208): "Kessel",
        },
        key,
    )


def menu(title, first, button, row=0):
    labels = {(15, 28): title, (46, 53): first}
    if title == "System":
        labels.update({(46, 121): "Kontrolle", (46, 155): "Störungen"})
    elif first == "Messwerte":
        labels[(46, 87)] = "Einstellungen"
    return Page(title + " menu", labels, button, row=row)


def settings(title, level, key, button):
    return Page(
        key,
        {
            (31, 28): title,
            (20, 53): "Raumtemperatur"
            if title == "Heizkreis"
            else "Warmwassertemperatur",
            (20, 77): level,
        },
        button,
        {key: (300, 133)},
    )


def system(title, key, button=5):
    return Page(
        title,
        {(31, 28): "System", (20, 53): title},
        button,
        {key: (300, 134)} if key else {},
    )


def program_pages(title, question, key, last=False):
    # Both program entry and reset expose buttons 6 and 7. Only page forward.
    def page(first, second, button, values):
        return Page(
            f"{first} {second}",
            {(31, 28): "Warmwasser", (20, 53): first, (20, 77): second},
            button,
            values,
        )

    yield page(title, "einstellen", 5, {})
    yield page(title, "auf Standard setzen", 5, {})
    yield page(*question, 1 if last else 5, {key: (300, 134)})


def route():
    hk = "Heizkreis"
    ww = "Warmwasser"
    actual = "Messwerte"
    hview = {(15, 28): hk, (20, 87): "Raumtemperatur Soll", (159, 155): "Betriebsart"}
    wview = {(15, 28): ww, (20, 53): "Warmwasser Ist", (20, 87): "Warmwasser Soll"}
    # After selecting a list row the same menu remains on screen. Only
    # the list's open button is allowed, never the parameter editor (23).
    return (
        Page("boiler", {(15, 28): "Kessel", (235, 77): "Status"}, 17),
        menu("Kessel", "Zähler", 22),
        Page(
            "counters",
            {
                (31, 28): "Kessel",
                (20, 53): "Betriebsstunden",
                (20, 107): "Anzahl Kessel-",
                (20, 131): "starts",
            },
            1,
            {"hours": (300, 76), "starts": (300, 130)},
        ),
        menu("Kessel", "Zähler", 1),
        Page("boiler return", {(15, 28): "Kessel", (235, 77): "Status"}, 1),
        main(33),
        Page(
            "heating", hview, 17, {"program": (155, 181), "room_target_temp": (300, 86)}
        ),
        menu(hk, actual, 22),
        Page(
            "outdoor",
            {(27, 28): hk, (20, 53): "Außentemperatur", (20, 77): "TA"},
            5,
            {"outdoor_temp": (300, 76)},
        ),
        Page(
            "flow target",
            {(27, 28): hk, (20, 110): "Sollwert Vorlauf-"},
            1,
            {"flow_target_temp": (300, 133)},
        ),
        menu(hk, actual, 21, 82),
        menu(hk, actual, 22),
        Page("mode", {(31, 28): hk, (20, 53): "Betriebsart Heizkreis"}, 5),
        settings(hk, "Normal", "normal_temp", 5),
        settings(hk, "Komfort", "comfort_temp", 5),
        settings(hk, "Absenken", "reduced_temp", 1),
        menu(hk, actual, 1),
        Page("heating return", hview, 9),
        main(32),
        Page(
            "hot water",
            wview,
            17,
            {"water_temp": (300, 52), "water_target_temp": (300, 86)},
        ),
        menu(ww, actual, 22),
        Page(
            "circulation",
            {(27, 28): ww, (20, 191): "temperatur TZR"},
            1,
            {"circulation_temp": (300, 190)},
        ),
        menu(ww, actual, 21, 82),
        menu(ww, actual, 22),
        Page(
            "one-time heating status",
            {(31, 28): ww, (20, 53): "Warmwasser ein-", (20, 77): "malig erwärmen"},
            5,
            {"water_once": (300, 134)},
        ),
        settings(ww, "Normal", "water_normal_temp", 5),
        settings(ww, "Komfort", "water_comfort_temp", 5),
        *program_pages(
            "Warmwasserprogramm",
            ("Warmwasserprogramm", "wie Heizzeitprogramm ?"),
            "water_follows_heating",
        ),
        *program_pages(
            "Zirkulationsprogramm",
            ("Zirkulation wie", "Warmwasserprogramm ?"),
            "circulation_follows_water",
            last=True,
        ),
        menu(ww, actual, 1),
        Page("water return", wview, 9),
        main(35),
        menu("System", "Einstellungen", 21, 152),
        menu("System", "Einstellungen", 22),
        system("Störung Fühler", "probe_fault"),
        system("Störung Kessel", "boiler_fault", 1),
        menu("System", "Einstellungen", 21, 117),
        menu("System", "Einstellungen", 22),
        system("Betriebsart", "mode"),
        system("Status SystaWeb", "systaweb"),
        system("Status SD-Karte", "sd_card"),
        system("Gebäudeleitsystem", "building_link"),
        system("Netzwerk", None),
        Page(
            "version",
            {
                (31, 28): "System",
                (20, 53): "Version",
                (40, 87): "Software",
                (40, 121): "Hardware",
            },
            None,
            {"software": (300, 87), "hardware": (300, 121), "base": (300, 155)},
        ),
    )


ROUTE = route()
