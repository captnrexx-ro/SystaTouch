"""Bounded S-Touch observations. Never replay a command or export raw frames."""

from time import monotonic

from .pages import BOUNDS, ROUTE

_STATIC = {text for page in ROUTE for text in page.labels.values()}


class Trace:
    """One attempt. Only the report, never this object, survives the session."""

    def __init__(self, report):
        self.report = report
        report.update(
            phase="discovery",
            packets=0,
            replies=0,
            repeats=0,
            repeated_after_touch=0,
            sync=0,
            clear_all=0,
            sequence_mode=None,
            sequence_mismatches=0,
            steps=[],
            max_gap_ms=0,
        )
        self.started = monotonic()
        self.previous = None
        self.last = None
        self.op = None
        self.offset = None
        self.first_packet = 0
        self.touch_packet = None
        self.baseline = {
            k: 0 for k in ("sequence_mismatches", "sync", "clear_all", "repeats")
        }
        self.step_gap = 0

    def frame(self, packet, now):
        r = self.report
        r["packets"] += 1
        self.op = self.offset = None
        if self.last is not None:
            gap = round((now - self.last) * 1000)
            r["max_gap_ms"] = max(gap, r["max_gap_ms"])
            r["last_gap_ms"] = gap
            self.step_gap = max(gap, self.step_gap)
        self.last = now
        if packet == self.previous:
            r["repeats"] += 1
            if self.touch_packet == r["packets"] - 1:
                r["repeated_after_touch"] += 1
        self.previous = packet

    def command(self, op, arg, expected, received, accepted):
        """Observe the decision made by the session, even on a duplicate."""
        r = self.report
        if op == 247:
            r["sequence_mode"] = bool(arg[0] & 1)
        elif op == 22:
            r["sync"] += 1
        elif not accepted:
            r["sequence_mismatches"] += 1
            r.setdefault(
                "first_mismatch",
                {
                    "packet": r["packets"],
                    "expected": expected,
                    "received": received,
                    "opcode": op,
                },
            )
        if accepted and op == 145 and arg == b"\xff":
            r["clear_all"] += 1

    def step(self, screen, now, reason=None):
        r = self.report
        page = ROUTE[screen.step] if screen.stage == "route" else None
        item = {
            "step": screen.step + 1 if page else 0,
            "page": page.name if page else screen.stage,
            "ms": round((now - self.started) * 1000),
            "packets": r["packets"] - self.first_packet,
        }
        item["max_gap_ms"] = self.step_gap
        self.step_gap = 0
        for key, base in self.baseline.items():
            if r[key] != base:
                item[key] = r[key] - base
                self.baseline[key] = r[key]
        if reason:
            item["reason"] = reason
        if (
            not reason
            and page
            and page.button is not None
            and not (screen.boiler_only and page.name == "counters")
        ):
            self.touch_packet = r["packets"]
            item["button"] = page.button
        r["steps"].append(item)
        self.first_packet = r["packets"]
        self.started = now

    def failure(self, screen, reason, now):
        r = self.report
        r["reason"] = reason
        r["since_packet_ms"] = (
            round((now - self.last) * 1000) if self.last is not None else None
        )
        if self.op is not None:
            r.update(opcode=self.op, command_offset=self.offset)
        if screen is None or r["phase"] == "open":
            return
        self.step(screen, now, reason)
        page = ROUTE[screen.step] if screen.stage == "route" else None
        expected = page.labels if page else {}
        buttons = set()
        if page and page.button is not None:
            buttons.add(page.button)
            if page.button == 22:
                buttons.add(21)
            if screen.step and ROUTE[screen.step - 1].button == 21:
                buttons.add(19)
        elif not page:
            buttons = {"home": {30}, "menu": {33, 35, 37}, "boiler": {17, 18}}.get(
                screen.stage, set()
            )
        r["expected_buttons"] = {
            str(k): list(BOUNDS[k]) if k in BOUNDS else None for k in sorted(buttons)
        }
        r["received_buttons"] = {
            str(k): list(v) for k, v in sorted(screen.buttons.items())[:48]
        }
        r["missing_buttons"] = sorted(buttons - screen.buttons.keys())
        r["wrong_bounds"] = sorted(
            k
            for k in buttons & BOUNDS.keys() & screen.buttons.keys()
            if BOUNDS[k] != screen.buttons[k]
        )
        r["expected_labels"] = {str(k): v for k, v in expected.items()}
        r["unmatched_labels"] = [
            str(k) for k, v in expected.items() if screen.labels.get(k) != v
        ]
        # Never retain arbitrary text, including IP addresses on the network page.
        r["received_labels"] = {
            str(k): v if v in _STATIC else "<dynamic>"
            for k, v in list(screen.labels.items())[:48]
        }
