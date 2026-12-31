"""Read Compact C schedules without selecting days, editing values or saving."""

import re

from .display import Live
from .pages import BOUNDS, ROUTE
from .protocol import _NO_TOUCH, DisplayError

DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
# Last step on normal read path, entry title and exact chart title.
PLANS = {
    "heat": (15, "Heizzeitprogramm einstellen", "Heizzeitprogramm 1"),
    "heat2": (15, "Heizzeitprogramm einstellen", "Heizzeitprogramm 2"),
    "heat3": (15, "Heizzeitprogramm einstellen", "Heizzeitprogramm 3"),
    "water": (27, "Warmwasserprogramm", "Warmwasserprog."),
    "pump": (30, "Zirkulationsprogramm", "Zirkulationsprog"),
}


def decode(labels, rectangles, title, *, partial=False):
    """Only publish complete weeks. Each horizontal pixel represents five minutes."""
    if labels.get((31, 28)) != title:
        return None
    seen = set()
    rows = []
    for y in (51, 105, 159):
        days = labels.get((30, y), "").split()
        if not days:
            break
        if any(day not in DAYS or day in seen for day in days) or len(set(days)) != len(
            days
        ):
            return None
        seen.update(days)
        base = y + 33
        if (16, base - 16, 303, base) not in rectangles:
            return None
        cursor = 16
        segments = []
        for left, top, right, bottom in rectangles:
            # Final bar can have reversed vertical coordinates. Ignore grid lines.
            height = abs(bottom - top)
            if max(top, bottom) != base or height == 16 or left < 16 or right > 303:
                continue
            if left != cursor or right < left or height not in (4, 9, 14):
                return None
            cursor = right + 1
            segments.append(
                [(left - 16) * 5, (cursor - 16) * 5, (4, 9, 14).index(height)]
            )
        if cursor != 304:
            return None
        rows.append({"days": days, "segments": segments})
    return rows if (partial and rows) or seen == set(DAYS) else None


def merge(groups, rows):
    for row in rows:
        days = tuple(row["days"])
        if days in groups:
            if groups[days] != row["segments"]:
                raise DisplayError("Chart changed")
        elif any(set(days).intersection(other) for other in groups):
            raise DisplayError("Conflicting days")
        groups[days] = row["segments"]


def levels(groups, points, kind):
    """Carry the previous day's final setting through midnight. Verify against the chart."""
    by_day = {d: days for days in groups for d in days}
    if set(by_day) != set(DAYS) or groups.keys() != points.keys():
        raise DisplayError("Incomplete week")
    low = "Gesperrt" if kind == "water" else "Absenken"
    rows = []
    for days, chart in groups.items():
        switches = sorted(points[days].items())
        if not switches or any(
            v not in (low, "Normal", "Komfort") for _, v in switches
        ):
            raise DisplayError("Unknown level")
        start = switches[0][0]
        if start:
            previous = {
                max(points[by_day[DAYS[DAYS.index(d) - 1]]].items(), default=(0, None))[
                    1
                ]
                for d in days
            }
            if len(previous) != 1 or None in previous:
                raise DisplayError("Ambiguous midnight")
            switches.insert(0, (0, previous.pop()))
        seg = []
        for i, (minute, value) in enumerate(switches):
            end = switches[i + 1][0] if i + 1 < len(switches) else 1440
            if any(
                (value == low) != (height == 0)
                for a, b, height in chart
                if a < end and b > minute
            ):
                raise DisplayError("Schedule changed")
            seg.append([minute, end, value])
        rows.append({"days": list(days), "segments": seg})
    return rows


class Week(Live):
    def __init__(self, send, kind):
        super().__init__(send)
        self.kind = kind
        self.end, self.name, self.title = PLANS[kind]
        self.target = 15 if self.end == 15 else 32
        self.groups = {}
        self.points = {}
        self.active = None
        self.scrolls = 0
        self.need_next = False
        self.last_chart = None
        self.detail_scrolls = 0
        self.wait_until = 0
        self.phase = "route"
        self.rectangles = []
        self.result = None
        self.last_shape = None

    def choose(self, target, revision):
        return False

    def rectangle(self, *box):
        # The status icon redraws even on a stationary selection list.
        # Only the three chart baselines can change the schedule.
        if (
            self.phase in ("selected", "chart")
            and 16 <= box[0] <= box[2] <= 303
            and max(box[1], box[3]) in (84, 138, 192)
        ):
            if len(self.rectangles) >= 512:
                raise DisplayError("Unexpected chart size")
            self.rectangles.append(box)

    def advance(self, now, phase, key):
        left, top, right, bottom = self.buttons[key]
        self.labels.clear()
        self.buttons.clear()
        self.rectangles.clear()
        self.last_chart = None
        self.phase = phase
        self.last_shape = None
        self.deadline = now + 10
        return key, (left + right) // 2, (top + bottom) // 2

    def _navigate(self, now):
        if self.phase == "route" and self.step != self.end:
            if self.step == 6 and ROUTE[6].matches(self.labels):
                mode = self.labels.get((155, 181))
                if mode in [PLANS[k][2] for k in ("heat", "heat2", "heat3")]:
                    self.active = mode
            before = self.step
            touch = super()._navigate(now)
            if self.step != before:
                self.deadline = now + 10
            return touch
        if self.deadline and now > self.deadline:
            raise DisplayError("Incomplete schedule")
        if now < self.wait_until:
            return _NO_TOUCH
        shape = (self.labels.copy(), self.buttons.copy(), len(self.rectangles))
        if self.last_shape != shape:
            self.last_shape = shape
            self.ready = now + 0.65
        if now < self.ready:
            return _NO_TOUCH
        b = self.buttons
        heating = self.end == 15
        if self.phase == "route" and heating:
            if ROUTE[15].matches(self.labels) and b.get(5) == BOUNDS[5]:
                return self.advance(now, "entry", 5)
        elif self.phase in ("route", "entry"):
            expected = {
                (31, 28): "Heizkreis" if heating else "Warmwasser",
                (20, 53): self.name,
            }
            if not heating:
                expected[(20, 77)] = "einstellen"
            # The reset screen has the same button IDs. Require exact labels.
            if (
                self.labels == expected
                and b.get(6) == BOUNDS[22]
                and b.get(7) == (0, 35, 319, 184)
                and b.get(5) == BOUNDS[5]
            ):
                return self.advance(now, "list" if heating else "chart", 6)
        elif (
            self.phase == "selected"
            and self.labels.get((31, 28)) == self.title
            and b.get(21) == BOUNDS[21]
            and b.get(1) == BOUNDS[1]
        ):
            # A row tap can open the chart immediately when already highlighted.
            self.phase = "chart"
            return self.chart(now)
        elif self.phase in ("list", "selected"):
            y = 26 + 27 * int(self.title[-1])
            if (
                self.labels.get((31, 28)) == "Heizzeitprogramm"
                and self.labels.get((72, y)) == self.title
                and self.labels.get((155, 155)) == "Name Zeitprogramm"
                and b.get(21) == (20, 36, 260, 206)
                and b.get(25) == BOUNDS[22]
            ):
                if self.phase == "list" and (self.kind != "heat" or 19 in b):
                    self.rectangles.clear()
                    self.phase = "selected"
                    self.wait_until = now + 1.15
                    return 21, 150, y
                return self.advance(now, "chart", 25)
        elif self.labels.get((31, 28)) == self.title and b.get(1) == BOUNDS[1]:
            if self.phase == "chart" and b.get(21) == BOUNDS[21]:
                return self.chart(now)
            if (
                self.phase == "days"
                and b.get(21) == (13, 63, 210, 178)
                and b.get(25) == BOUNDS[22]
                and self.labels
                == {
                    (31, 28): self.title,
                    **{
                        (55 if i < 4 else 150, 80 + 27 * (i % 4)): day
                        for i, day in enumerate(DAYS)
                    },
                }
            ):
                # Open the untouched group. Never touch the day grid.
                self.detail_scrolls = 0
                return self.advance(now, "detail", 25)
            if (
                self.phase == "detail"
                and b.get(21) == (20, 36, 250, 206)
                and b.get(23) == BOUNDS[22]
            ):
                return self.detail(now)
        return _NO_TOUCH

    def finish(self, rows):
        self.result = {
            "state": "week",
            "kind": self.kind,
            "rows": rows,
            "active": self.active,
        }
        self.reading = 0
        return _NO_TOUCH

    def down(self, now):
        if self.buttons.get(20) != BOUNDS[5]:
            raise DisplayError("No next row")
        self.wait_until = now + 0.65
        self.last_shape = None
        self.deadline = now + 10
        return 20, 190, 224

    def chart(self, now):
        rows = decode(self.labels, self.rectangles, self.title, partial=True)
        # Within a page only the cursor is redrawn. Reuse an identical
        # chart when no bars were transmitted since the last arrow.
        if rows:
            self.last_chart = (self.labels.copy(), rows)
        elif (
            self.last_chart
            and self.labels == self.last_chart[0]
            and not any(max(r[1], r[3]) in (84, 138, 192) for r in self.rectangles)
        ):
            rows = self.last_chart[1]
        else:
            return _NO_TOUCH
        merge(self.groups, rows)
        if self.kind == "pump" and sum(map(len, self.groups)) == 7:
            return self.finish(
                [
                    {"days": list(days), "segments": seg}
                    for days, seg in self.groups.items()
                ]
            )
        if self.kind == "pump" or self.points and self.need_next:
            self.scrolls += 1
            if self.scrolls > 12:
                raise DisplayError("No progress")
            self.need_next = False
            self.rectangles.clear()
            return self.down(now)
        if self.buttons.get(25) == BOUNDS[22]:
            return self.advance(now, "days", 25)
        return _NO_TOUCH

    def detail(self, now):
        days = tuple(self.labels.get((20, 53), "").split())
        if days not in self.groups:
            return _NO_TOUCH
        if not self.detail_scrolls:
            if days in self.points:
                raise DisplayError("Repeated days")
            self.current = days
            self.points[days] = {}
        if days != self.current:
            raise DisplayError("Day changed")
        points = self.points[days]
        empty = False
        for y in (87, 121, 155, 189):
            raw = self.labels.get((85, y))
            mode = self.labels.get((130, y))
            if raw == "--:--" and mode == "---":
                empty = True
                break
            if raw is None and mode is None:
                break
            if not mode or not re.fullmatch(r"[0-9]{1,2}:[0-9]{2}", raw or ""):
                raise DisplayError("Missing switch")
            h, m = map(int, raw.split(":"))
            minute = h * 60 + m
            if h >= 24 or m >= 60 or points.get(minute, mode) != mode:
                raise DisplayError("Bad switch")
            points[minute] = mode
        if not empty and len(points) < 8 and 20 in self.buttons:
            self.detail_scrolls += 1
            if self.detail_scrolls > 8:
                raise DisplayError("No last switch")
            return self.down(now)
        if not points:
            raise DisplayError("Empty group")
        if sum(map(len, self.points)) == 7:
            return self.finish(levels(self.groups, self.points, self.kind))
        self.need_next = True
        return self.advance(now, "chart", 1)
