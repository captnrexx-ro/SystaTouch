"""Inspect a live S-Touch screen. Only verified navigation can emit a touch."""

from time import monotonic

from . import protocol
from .display import Live, diagnostic
from .pages import BOUNDS, ROUTE

# Label and rectangle are both required. Additional tiles stay visible but inert.
TILES = {
    33: ("Heizkreis", 43, 107),
    32: ("Warmwasser", 121, 107),
    31: ("Solar", 199, 107),
    34: ("Speicher", 277, 107),
    35: ("System", 43, 208),
    37: ("Kessel", 121, 208),
}
ROWS = {
    "Kessel": {"Zähler"},
    "Heizkreis": {"Messwerte"},
    "Warmwasser": {"Messwerte"},
    "Solar": {"Messwerte"},
    "Speicher": {"Messwerte"},
    "System": {"Kontrolle", "Störungen"},
}
SAFE_WORDS = set(ROWS) | {
    "Messwerte",
    "Zähler",
    "Kontrolle",
    "Störungen",
    "Einstellungen",
    "Sprache",
    "Pellet",
    "Pellets",
    "Kollektor",
    "Puffer",
    "Solar",
    "Speicher",
    "Heiz-",
    "kreis",
    "Warm-",
    "wasser",
}
NO = protocol._NO_TOUCH


def shape(labels, buttons):
    data = diagnostic(labels, buttons)
    data["fields"].sort()
    data["buttons"].sort()
    data["names"] = sorted(
        [[x, y, v] for (x, y), v in labels.items() if v in SAFE_WORDS]
    )[:32]
    return data


def commands(path, labels, buttons):
    """Build fresh server-side choices from the page that is actually visible."""
    out = {}

    def add(key, name, dest, y=None):
        box = buttons.get(key)
        if box is None or box != BOUNDS.get(key):
            return
        x, t, r, b = box
        out[key] = (name, (key, (x + r) // 2, y or (t + b) // 2), dest)

    if not path:
        if ROUTE[5].matches(labels):
            for key, (title, x, y) in TILES.items():
                text = (labels.get((x, y), "") + labels.get((x, y + 14), "")).replace(
                    "-", ""
                )
                if text == title and buttons.get(key) == (
                    x - 35,
                    y - 71,
                    x + 35,
                    y - 1,
                ):
                    out[key] = (title, (key, x, y - 36), (title,))
        return out
    branch = path[0]
    if len(path) == 1 and branch != "System":
        if labels.get((15, 28)) != branch:
            return out
        add(17, "Untermenü", path + ("Untermenü",))
        add(1 if branch == "Kessel" else 9, "Hauptmenü", ())
    elif path[-1] in ("System", "Untermenü"):
        if labels.get((15, 28)) != branch or buttons.get(21) != BOUNDS[21]:
            return out
        add(1, "Zurück", path[:-1])
        if buttons.get(22) != BOUNDS[22]:
            return out
        for index in range(5):
            y = 53 + 34 * index
            name = labels.get((46, y))
            if name in ROWS[branch]:
                # Select then verify the list before opening. Never send editable keys.
                out[100 + index] = (name, (21, 155, y - 4), path + (name,))
    else:
        if not any(labels.get((x, 28)) == branch for x in (15, 27, 31)):
            return out
        parent = path[:1] if branch == "System" else path[:2]
        add(1, "Zurück", parent)
        if (
            path[len(parent)] in ROWS[branch]
            and len(path) < 16
            and (
                not any(k in buttons for k in (6, 7, 23, 24))
                or ROUTE[42].matches(labels)
            )
        ):
            add(5, "Weiter", path + ("Weiter",))
    return out


class Explorer(Live):
    def __init__(self, send):
        super().__init__(send)
        self.path = ()
        self.pending = None
        self.selection = None
        self.actions = {}
        self.last_shape = None
        self.notice = ""

    def choose(self, target, revision):
        if (
            self.present is None
            or self.pending
            or revision != self.revision
            or target not in self.actions
        ):
            return False
        self.pending = (target, self.actions[target])
        self.present = None
        self.requested = self.last_input = monotonic()
        self.deadline = self.requested + 6
        return True

    def touch(self, touch, now):

        self.last_shape = None
        self.actions = {}
        self.labels.clear()
        if self.path not in (("Solar",), ("Speicher",)):
            self.buttons.clear()
        self.ready = now + 0.65
        self.deadline = now + 5
        return touch

    def _navigate(self, now):
        if now - self.last_input >= 90 or now - self.started >= 295:
            self.expired = True
            raise TimeoutError
        if self.step == -1:
            result = protocol.Screen._navigate(self, now)
            if result != NO:
                self.step = 0
                self.ready = now + 0.7
            return result
        if now < self.ready:
            return NO
        if self.pending:
            key, expected = self.pending
            self.pending = None
            if commands(self.path, self.labels, self.buttons).get(key) == expected:
                _name, touch, dest = expected
                self.notice = ""
                if touch[0] == 21 and key == 100 and 19 not in self.buttons:
                    touch = (22, 288, 223)
                if touch[0] == 21:
                    self.selection = (key, expected)
                    self.ready = now + 0.9
                    self.deadline = now + 5
                    return touch
                self.path = dest
                return self.touch(touch, now)
            self.notice = "Seite geändert. Auswahl verworfen."
        if self.selection:
            key, expected = self.selection
            self.selection = None
            if 21 not in self.buttons and any(
                self.labels.get((x, 28)) == self.path[0] for x in (15, 27, 31)
            ):
                self.path = expected[2]
                self.last_shape = None
                return NO
            checked = commands(self.path, self.labels, self.buttons)
            index = key - 100
            last = max(
                (i for i in range(5) if (46, 53 + i * 34) in self.labels), default=-1
            )
            if (
                checked.get(key) == expected
                and (19 in self.buttons) == (index > 0)
                and (20 in self.buttons) == (index < last)
            ):
                self.path = expected[2]
                return self.touch((22, 288, 223), now)
            self.notice = "Listenauswahl nicht bestätigt."
        data = shape(self.labels, self.buttons)
        if self.last_shape != data:
            self.last_shape = data
            self.since = now
        timeout = self.deadline and now > self.deadline
        if not timeout and (
            not self.labels or not self.buttons or now - self.since < 0.35
        ):
            return NO
        if self.path and ROUTE[5].matches(self.labels):
            self.notice = self.path[0] + " hat keine Unterseite geliefert."
            self.path = ()
        choices = commands(self.path, self.labels, self.buttons)
        if timeout:
            choices = {}
            self.notice = (
                self.notice or "Seite nicht vollständig erkannt. Bitte trennen."
            )
        # Free text is confined to this administrator's live panel.
        rows = [
            [x, y, v[:80]]
            for (x, y), v in sorted(self.labels.items(), key=lambda z: z[0][::-1])
            if 0 <= x < 320 and 0 <= y < 240 and v
        ][:48]
        state = (data, rows, self.notice)
        if self.present != state:
            self.present = state
            self.deadline = 0
            self.revision += 1
            self.actions = choices
            self.send(
                {
                    "state": "explore",
                    "revision": self.revision,
                    "path": list(self.path),
                    "rows": rows,
                    "notice": self.notice,
                    "choices": {k: v[0] for k, v in choices.items()},
                    "used": [v[1][0] for v in choices.values()],
                    "diagnostic": data,
                    "record": bool(rows and data["buttons"] and not timeout),
                }
            )
        return NO
