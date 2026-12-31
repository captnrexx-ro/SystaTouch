"""Interactive Compact C reader. The client can select named destinations only."""

import re
from time import monotonic

from . import protocol
from .pages import ROUTE, action, read_value

# Each branch follows the existing read route back to overview. No address,
# button, value or coordinate is ever accepted from a remote client.
TITLES = {
    0: "Kessel",
    2: "Zähler",
    5: "Menü",
    6: "Heizkreis",
    8: "Außentemperatur",
    9: "Vorlauf Soll",
    13: "Raum · Normal",
    14: "Raum · Komfort",
    15: "Raum · Absenken",
    19: "Warmwasser",
    21: "Zirkulation",
    25: "Warmwasser · Normal",
    26: "Warmwasser · Komfort",
    29: "Warmwasserprogramm",
    32: "Zirkulationsprogramm",
}
BRANCHES = ((0, 2), (6, 8, 9, 13, 14, 15), (19, 21, 25, 26, 29, 32))
NAMES = {
    "hours": "Betriebsstunden",
    "starts": "Starts",
    "program": "Betriebsart",
    "room_target_temp": "Raumsoll",
    "outdoor_temp": "Außen",
    "flow_target_temp": "Vorlauf Soll",
    "normal_temp": "Raumsoll",
    "comfort_temp": "Raumsoll",
    "reduced_temp": "Raumsoll",
    "water_temp": "Speicher Ist",
    "water_target_temp": "Speicher Soll",
    "circulation_temp": "Rücklauf",
    "water_normal_temp": "Soll",
    "water_comfort_temp": "Soll",
    "water_follows_heating": "Wie Heizzeitprogramm?",
    "circulation_follows_water": "Wie Warmwasserprogramm?",
}
MENU = {i: TITLES[i] for i in (0, 6, 19)}
IDLE = 90


def diagnostic(labels, buttons):
    """Fixed schema. No display strings, addresses, identifiers or measurements."""
    fields = []
    for (x, y), value in labels.items():
        if 0 <= x < 320 and 0 <= y < 240:
            unit = re.fullmatch(
                r"[+-]?\d{1,8}(?:[.,]\d{1,3})? *(°C|K|%|kW|kWh|h|l/min|bar)", value
            )
            fields.append([x, y, unit[1] if unit else None])
    return {
        "schema": 1,
        "fields": fields[:48],
        "buttons": [
            [k, *rect]
            for k, rect in buttons.items()
            if 0 <= rect[0] < rect[2] < 320 and 0 <= rect[1] < rect[3] < 240
        ][:48],
    }


class Live(protocol.Screen):
    def __init__(self, send):
        super().__init__(extended=True)
        self.send = send
        self.step = -1
        self.target = 5
        self.present = None
        self.stable = None
        self.started = self.last_input = self.requested = monotonic()
        self.page_ms = 0
        self.additional_timeout = 180
        self.revision = 0
        self.unexpected = None
        self.expired = False

    def choices(self):
        if self.step == 5:
            return MENU
        group = next(group for group in BRANCHES if self.step in group)
        return {k: TITLES[k] for k in (5, *group) if k != self.step}

    def choose(self, target, revision):
        if (
            self.present is None
            or revision != self.revision
            or target not in self.choices()
        ):
            return False
        self.target = target
        self.present = None
        self.requested = self.last_input = monotonic()
        self.deadline = self.requested + 5
        return True

    def _next(self):
        if self.step == 5:
            if self.target < 5:
                return 0
            return 6 if self.target < 19 else 19
        if self.step in (4, 17, 34):
            return 5
        return self.step + 1

    def _unexpected(self, now):
        # Exclude empty, transient and already recognisable screens.
        if (
            self.step < 0
            or len(self.labels) < 2
            or not self.buttons
            or any(page.matches(self.labels) for page in ROUTE)
        ):
            self.unexpected = None
            return False
        shape = diagnostic(self.labels, self.buttons)
        if not shape["buttons"] or len(shape["fields"]) < 2:
            self.unexpected = None
            return False
        if self.unexpected is None or self.unexpected[0] != shape:
            self.unexpected = (shape, now)
            return False
        return now - self.unexpected[1] >= 1.0

    def _navigate(self, now):
        if now - self.last_input >= IDLE or now - self.started >= 295:
            self.expired = True
            raise TimeoutError
        if self.deadline and now > self.deadline:
            self.send(
                {
                    "state": "unknown",
                    "target": TITLES[self.target],
                    "step": self.step + 1,
                    "stable": self._unexpected(now),
                    "diagnostic": diagnostic(self.labels, self.buttons),
                }
            )
            self.reading = 0
            return protocol._NO_TOUCH
        if self.step == -1:
            touch = super()._navigate(now)
            if touch != protocol._NO_TOUCH:
                self.step = 5
                self.deadline = now + 5
            return touch

        page = ROUTE[self.step]
        if not page.matches(self.labels):
            self._unexpected(now)
            self.stable = None
            if self.present is not None:
                self.deadline = now + 5
                self.present = None
                self.send({"state": "loading"})
            return protocol._NO_TOUCH
        self.unexpected = None
        values = {}
        if self.step == 0:
            pressure = [
                v for v in self.labels.values() if re.fullmatch(r"\d[,.]\d bar", v)
            ]
            if len(pressure) != 1:
                return protocol._NO_TOUCH
            values["Druck"] = pressure[0]
            for pos, name in (((75, 76), "Vorlauf"), ((75, 163), "Rücklauf")):
                if pos in self.labels:
                    values[name] = self.labels[pos]
        for key, pos in page.values.items():
            value = self.labels.get(pos)
            if read_value(key, value) is None:
                self.stable = None
                return protocol._NO_TOUCH
            if self.step in TITLES:
                values[NAMES[key]] = value
        if self.stable is None or self.stable[0] != values:
            self.stable = (values, now)
        if self.target == self.step:
            if self.present != values:
                if self.present is None:
                    self.page_ms = round(1000 * (now - self.requested))
                self.present = values
                self.deadline = 0
                self.revision += 1
                self.send(
                    {
                        "state": "page",
                        "revision": self.revision,
                        "title": TITLES[self.step],
                        "page_id": self.step,
                        "values": values,
                        "choices": self.choices(),
                        "ms": self.page_ms,
                        "diagnostic": diagnostic(self.labels, self.buttons),
                    }
                )
            return protocol._NO_TOUCH

        if now - self.stable[1] < 0.15 or (
            self.step in (11, 23) and now - self.stable[1] < 0.85
        ):
            return protocol._NO_TOUCH
        if self.step == 5:
            if self.target < 5:
                box = self.buttons.get(37)
                if not box or not (
                    80 <= box[0] < 120 < box[2] <= 170
                    and 110 <= box[1] < 170 < box[3] <= 239
                ):
                    return protocol._NO_TOUCH
                touch = (37, 120, 170)
            else:
                touch = action(ROUTE[5 if self.target < 19 else 18], self.buttons)
        else:
            if self.step in (11, 23) and 19 not in self.buttons:
                return protocol._NO_TOUCH
            touch = action(page, self.buttons)
        if touch is None:
            return protocol._NO_TOUCH
        if touch[0] != 21:
            self.labels.clear()
            self.buttons.clear()
        self.step = self._next()
        self.stable = None
        self.deadline = now + 5
        return touch
