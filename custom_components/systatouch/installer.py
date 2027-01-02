"""Read the Compact C heating curve. Edits require an explicit single-field plan."""

import asyncio
import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from . import protocol as p
from .curve import Change
from .pages import BOUNDS, ROUTE, main, menu

ROOM = "Heizkreis"
MASTER = "Hauptbedienteil"
ROLE = "Bedienteil auswählen"
CODE = "Zugangscode"
FIELDS = (
    ("base_temp", "Fusspunkt", "", "°C"),
    ("slope", "Steilheit", "", "K/K"),
    ("control", "Regelung Heizkreis nach", "", ""),
    ("max_flow_temp", "Maximale Vorlauf-", "temperatur", "°C"),
    ("heating_limit_temp", "Heizgrenze", "Heizbetrieb", "°C"),
    ("reduced_limit_temp", "Heizgrenze", "Absenken", "°C"),
    ("freeze_temp", "Frostschutz", "Außentemperatur", "°C"),
    ("preheat", "Vorhaltezeit", "Aufheizen", "min"),
    ("boiler_lift", "Überhöhung", "Kesseltemperatur", "K"),
)
WATER_FIELDS = (
    ("water_delta", "Schaltdifferenz", "Warmwasser", "K"),
    ("circulation_delta", "Schaltdifferenz", "Zirkulationspumpe", "K"),
)
HEATING_KEYS = tuple(row[0] for row in FIELDS)
KEYS = HEATING_KEYS + tuple(row[0] for row in WATER_FIELDS)
BOILER_FIELDS = (
    ("boiler_overrun", "Nachlaufzeit Kessel-", "pumpe / Umschaltventil", "min"),
    ("boiler_min_runtime", "Minimale Laufzeit", "Kessel", "min"),
    ("boiler_type", "Kesseltyp", "", ""),
    ("boiler_demand", "Status Kessel", "", ""),
)
CIRCUIT_FIELDS = (
    ("circuit_status", "Status", "Heizkreis", ""),
    ("pump_phk", "Heizkreispumpe PHK", "", "%"),
)
CIRCUIT_MENU = menu(ROOM, "Messwerte", 22).labels | {
    (46, 87): "Einstellungen",
    (46, 121): "Anlagendaten",
    (46, 155): "Kontrolle",
}
BOILER_KEYS = tuple(row[0] for row in BOILER_FIELDS + CIRCUIT_FIELDS)
BOILER_MENU = {
    (15, 28): "Kessel",
    (46, 53): "Zähler",
    (46, 87): "Anlagendaten",
    (46, 121): "Kontrolle",
}
BUTTONS = BOUNDS | {
    37: (86, 137, 156, 207),
    23: (268, 210, 309, 237),
    25: (268, 210, 309, 237),
    26: (10, 210, 51, 237),
    4: (102, 210, 143, 237),
    3: (170, 210, 211, 237),
}


class AccessError(p.DisplayError):
    """No verified, protected first page."""


class RestoreError(p.DisplayError):
    """Restoration still pending."""


class IncompleteData(p.DisplayError):
    """A read ended without all required fields."""


@dataclass
class Move:
    labels: dict
    key: int | None
    y: int = 0
    field: tuple | None = None
    mark: bool = False
    selected: int | None = None
    role: bool = False
    auth: bool = False
    expected: float | None = None
    editing: bool = False


def system_role():
    yield Move(main(35).labels, 35)
    yield Move(menu("System", "Einstellungen", 22).labels, 22)
    for title in ("Uhrzeit", "Datum"):
        yield Move({(31, 28): "System", (20, 53): title}, 5)


def role_page(key, value=None, mark=False):
    labels = {(31, 28): "System", (20, 53): ROLE}
    if value:
        labels[300, 134] = value
    return Move(labels, key, mark=mark, role=True)


def select_role(value):
    choices = {(55, 53): ROOM, (55, 80): MASTER}
    y = 80 if value == MASTER else 53
    yield Move(choices, 21, y)
    yield Move(choices, 25, selected=19 if y == 80 else 20, mark=value == MASTER)
    yield role_page(1 if value == MASTER else None, value)


def field_move(index):
    field = FIELDS[index]
    _, first, second, _ = field
    labels = {(31, 28): ROOM, (20, 53): first}
    if second:
        labels[20, 77] = second
    return Move(
        labels, 5 if index < len(FIELDS) - 1 else 1, field=field, auth=index == 2
    )


class ChangeRefused(p.DisplayError):
    """The live display no longer matches the confirmed adjustment."""


def visit(screen, index):
    m = field_move(index)
    plan = screen.change
    if plan and plan.field == m.field[0]:
        yield replace(m, key=23, expected=plan.old)
        yield replace(
            m, key=3 if plan.target > plan.old else 4, editing=True, expected=plan.old
        )
        yield replace(m, key=25, editing=True, expected=plan.target)
        m.expected = plan.target
    yield m


def water_route(original):
    """Reuse the authenticated session. Never enter a water editor."""
    title = "Warmwasser"
    overview = {
        (15, 28): title,
        (20, 53): "Warmwasser Ist",
        (20, 87): "Warmwasser Soll",
    }
    pages = menu(title, "Messwerte", 22).labels | {(46, 121): "Anlagendaten"}
    yield Move(main(32).labels, 32)
    yield Move(overview, 17)
    yield Move(pages, 21, 121)
    yield Move(pages, 22, selected=19)
    for field, key in zip(WATER_FIELDS, (5, 1), strict=True):
        labels = {(31, 28): title, (20, 53): field[1], (20, 77): field[2]}
        yield Move(labels, key, field=field)
    yield Move(pages, 1)
    yield Move(overview, 9 if original == ROOM else None)


def circuit_route():
    """Only the verified last row. Never select pump controls."""
    yield Move(CIRCUIT_MENU, 21, 155)
    yield Move(CIRCUIT_MENU, 22, 155, selected=19)
    for field, key in zip(CIRCUIT_FIELDS, (5, 1), strict=True):
        labels = {(31, 28): ROOM, (20, 53): field[1]}
        if field[2]:
            labels[20, 77] = field[2]
        yield Move(labels, key, field=field)


def boiler_route():
    """Verified Compact C pages. Only open a confirmed selection or go back/next."""
    yield Move(main(37).labels, 37)
    yield Move(ROUTE[0].labels, 17)
    for row, fields in ((87, BOILER_FIELDS[:3]), (121, BOILER_FIELDS[3:])):
        yield Move(BOILER_MENU, 21, row)
        yield Move(BOILER_MENU, 22, row, selected=19)
        for index, field in enumerate(fields):
            labels = {(31, 28): "Kessel", (20, 53): field[1]}
            if field[2]:
                labels[20, 77] = field[2]
            yield Move(labels, 5 if index + 1 < len(fields) else 1, field=field)
    yield Move(BOILER_MENU, 1)
    yield Move(ROUTE[0].labels, 1)


def route(screen):
    yield from system_role()
    original = yield role_page("inspect")
    if screen.restore_only:
        if original == MASTER:
            yield from select_role(ROOM)
        return
    if original == ROOM:
        yield from select_role(MASTER)
    yield Move(menu("System", "Einstellungen", 1).labels, 1)
    yield Move(main(33).labels, 33)
    heating = {(15, 28): ROOM, (20, 87): "Raumtemperatur Soll"}
    yield Move(heating, 17)
    pages = menu(ROOM, "Messwerte", 22).labels | {(46, 121): "Anlagendaten"}
    yield Move(pages, 21, 121)
    yield Move(pages, 22, selected=19)
    yield from visit(screen, 0)
    yield from visit(screen, 1)
    for n in range(screen.steps + 1):
        yield Move(
            {(31, 28): ROOM, (20, 53): CODE, (300, 134): str(n)},
            3 if n < screen.steps else 25,
            auth=True,
        )
    for i in range(2, len(FIELDS)):
        yield from visit(screen, i)
    if screen.boiler:
        yield from circuit_route()
    yield Move(pages, 1)
    if screen.boiler:
        yield Move(heating, 9)
        yield from boiler_route()
        if original == MASTER or screen.hold:
            yield Move(main(37).labels, None)
    elif screen.change is None:
        yield Move(heating, 9)
        yield from water_route(original)
    else:
        # Keep the actual edit session confined to the heating circuit.
        yield Move(heating, 9 if original == ROOM else None)
    if original == ROOM:
        yield from system_role()
        yield role_page(23, MASTER)
        yield from select_role(ROOM)


class InstallerScreen(p.Screen):
    def __init__(
        self,
        code=None,
        *,
        mark=None,
        change=None,
        boiler=False,
        hold=False,
        resume=False,
        **kwargs,
    ):
        super().__init__(extended=True, **kwargs)
        if change is not None and (code is None or not isinstance(change, Change)):
            raise ValueError
        if boiler and (change is not None or code is None):
            raise ValueError("Boiler diagnostics require a dedicated read")
        if (hold or resume) and not boiler:
            raise ValueError("Only diagnostic reads can hold a role")
        self.hold = hold
        self.resume = resume
        self.boiler = boiler
        self.sampled_at = None
        self.change = change
        self.edit_field = None
        self.restore_only = code is None
        self.steps = 0
        if not self.restore_only:
            if not valid_code(code):
                raise AccessError("Unsupported code format")
            self.steps = int(code)
        self.additional_timeout = self.steps * (self.page_delay + 1)
        self.mark = mark
        self.pending_mark = False
        self.moves = route(self)
        self.move = next(self.moves)

    async def before_send(self):
        if self.pending_mark:
            await self.mark()
            self.pending_mark = False

    def _navigate(self, now):
        if self.stage == "home":
            return super()._navigate(now)
        m = self.move
        if now > self.deadline:
            # A missing page alone is no evidence of a rejected code.
            if (
                m.auth
                and self.labels.get((20, 53)) == CODE
                and (
                    m.field
                    or self.labels.get((300, 134))
                    not in (None, m.labels.get((300, 134)))
                )
            ):
                raise AccessError("Code screen did not advance")
            raise p.NavigationTimeout("Installer page timeout")
        if now < self.ready:
            return p._NO_TOUCH
        # V2.20 redraws only the value and controls in the field editor.
        # Accept that delta only immediately after verifying this exact field.
        if m.editing or (self.edit_field and m.expected is not None):
            if self.edit_field != m.field or any(
                k != (300, 133) and m.labels.get(k) != v for k, v in self.labels.items()
            ):
                return p._NO_TOUCH
        elif any(self.labels.get(k) != v for k, v in m.labels.items()):
            return p._NO_TOUCH
        key = m.key
        role = None
        if m.role:
            role = self.labels.get((300, 134))
            if role not in (ROOM, MASTER):
                return p._NO_TOUCH
            if key == "inspect":
                if self.resume and role != MASTER:
                    raise IncompleteData("Diagnostic role changed")
                key = (
                    (None if self.restore_only else 23)
                    if role == ROOM
                    else (23 if self.restore_only else 1)
                )
        if m.labels is CIRCUIT_MENU and any(
            x == 46 and y > 155 for x, y in self.labels
        ):
            return p._NO_TOUCH
        if m.labels is BOILER_MENU or m.labels is CIRCUIT_MENU:
            if self.buttons.get(21) != BUTTONS[21] or 25 in self.buttons:
                return p._NO_TOUCH
            if key == 22 and ((20 in self.buttons) != (m.y == 87)):
                return p._NO_TOUCH
        if m.field:
            name, _, _, unit = m.field
            raw = self.labels.get(
                (300, 133 if unit and name != "pump_phk" else 134), ""
            )
            if m.field in BOILER_FIELDS + CIRCUIT_FIELDS and (
                25 in self.buttons or self.buttons.get(1) != BUTTONS[1]
            ):
                return p._NO_TOUCH
            if m.field in CIRCUIT_FIELDS:
                if set(self.buttons) - {1, 2, 5, 8, 10}:
                    return p._NO_TOUCH
                if name == "pump_phk":
                    if not re.fullmatch(r"(?:100|[1-9]?[0-9]) %", raw):
                        return p._NO_TOUCH
                    self.data[name] = int(raw.split()[0])
                elif raw in {
                    "Heizbetrieb",
                    "Absenkbetrieb",
                    "Komfortbetrieb",
                    "Vorhaltezeit",
                    "Aus Heizgrenze",
                    "Aus TI",
                    "WW-Modus",
                    "Kühlen",
                    "Frostschutz",
                    "Aus",
                    "Estrich trocknen",
                }:
                    self.data[name] = raw
                else:
                    return p._NO_TOUCH
            elif unit:
                if not re.fullmatch(r"-?\d{1,3}(?:[.,]\d+)? " + re.escape(unit), raw):
                    return p._NO_TOUCH
                value = float(raw.split()[0].replace(",", "."))
                if m.field in WATER_FIELDS and (value < 0 or 25 in self.buttons):
                    return p._NO_TOUCH
                if (
                    m.field in BOILER_FIELDS
                    and not (0.5 if name == "boiler_overrun" else 0) <= value <= 60
                ):
                    return p._NO_TOUCH
                self.data[name] = value
            elif name == "boiler_type":
                model = self.labels.get((300, 158))
                if raw != "Gasbrennwert" or model != "Modula NT/III":
                    return p._NO_TOUCH
                self.data[name] = f"{raw} {model}"
            elif name == "boiler_demand":
                if raw not in ("Ein Heizung", "Ein Warmwasser", "Aus"):
                    return p._NO_TOUCH
                self.data[name] = raw
                self.sampled_at = datetime.now(UTC).isoformat()
            elif raw and len(raw) <= 50:
                self.data[name] = raw
            else:
                return p._NO_TOUCH
        if m.expected is not None:
            if self.data[name] != m.expected:
                return p._NO_TOUCH
            if m.editing:
                if self.buttons != {k: BUTTONS[k] for k in (3, 4, 25, 26)}:
                    return p._NO_TOUCH
            elif 25 in self.buttons or self.buttons.get(23) != BUTTONS[23]:
                return p._NO_TOUCH
        if key is None:
            self.reading = 1
            return p._NO_TOUCH
        if m.selected and m.selected not in self.buttons:
            return p._NO_TOUCH
        bounds = (
            (20, 36, 260, 206)
            if key == 21
            and m.y != 121
            and m.labels is not BOILER_MENU
            and m.labels is not CIRCUIT_MENU
            else BUTTONS[key]
        )
        if self.buttons.get(key) != bounds:
            return p._NO_TOUCH
        if m.auth and key in (3, 25) and 4 not in self.buttons:
            return p._NO_TOUCH
        if m.mark:
            self.pending_mark = True
        x, y, r, b = bounds
        if m.field and m.expected is not None and not m.editing:
            self.edit_field = m.field if key == 23 else None
        if m.editing and key in (3, 4):
            self.labels.pop((300, 133), None)
        elif key not in (3, 21):
            self.labels.clear()
            self.buttons.clear()
        if key == 3:
            self.labels.pop((300, 134), None)
        self.ready = now + self.page_delay
        self.deadline = self.ready + self.page_timeout
        self.move = self.moves.send(role)
        if (m.labels is BOILER_MENU or m.labels is CIRCUIT_MENU) and key == 21:
            return key, 155, m.y - 4
        return key, (x + r) // 2, (m.y if key == 21 else 0) or (y + b) // 2


def valid_code(code):
    # This firmware uses an incremental numeric field. Bound the number of taps.
    return (
        isinstance(code, str)
        and re.fullmatch("[0-9]{4}", code) is not None
        and 0 < int(code) <= 99
    )


async def restore(host, identity, **options):
    for delay in (0, 3, 7):
        if delay:
            await asyncio.sleep(delay)
        try:
            await p._session(host, identity, InstallerScreen(**options))
            return
        except (OSError, p.DisplayError):
            continue
    raise RestoreError("Display role not confirmed")


async def read(
    host,
    identity,
    code,
    journal,
    *,
    change=None,
    boiler=False,
    hold=False,
    resume=False,
    **options,
):
    changed = False

    async def mark():
        nonlocal changed
        await journal(True)
        changed = True

    screen = InstallerScreen(
        code,
        mark=mark,
        change=change,
        boiler=boiler,
        hold=hold,
        resume=resume,
        **options,
    )
    try:
        values = await p._session(host, identity, screen)
        if change and values.get(change.field) != change.target:
            raise ChangeRefused("Unconfirmed display value")
        expected = (
            HEATING_KEYS + BOILER_KEYS if boiler else (HEATING_KEYS if change else KEYS)
        )
        if set(values) != set(expected) or (boiler and not screen.sampled_at):
            raise IncompleteData("Incomplete installation data")
    except BaseException as exc:
        # Never report display text, keypresses, or an index into the code entry.
        if isinstance(exc, (OSError, p.DisplayError)):
            exc.read_phase = (
                "access"
                if screen.move.auth
                else screen.move.field[0]
                if screen.move.field
                else "role"
                if screen.move.role
                else "navigation"
            )
        if changed:
            try:
                await restore(host, identity, **options)
            except RestoreError as failure:
                if isinstance(exc, AccessError):
                    raise AccessError(
                        "Access unconfirmed, restore pending"
                    ) from failure
                raise
            await journal(False)
        if (
            screen.move.auth
            and isinstance(exc, p.DisplayError)
            and not isinstance(exc, (p.NavigationTimeout, p.Busy, AccessError))
        ):
            raise AccessError("Protected page not verified") from exc
        raise
    if changed and not hold:
        await journal(False)
    if boiler:
        return {**{k: values[k] for k in BOILER_KEYS}, "sampled_at": screen.sampled_at}
    return values
