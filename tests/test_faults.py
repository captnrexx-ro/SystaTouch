"""No live access or notification targets."""

from datetime import UTC, datetime, timedelta
from unittest import TestCase

from reader.faults import (
    FIELDS,
    NT,
    confirmed_pair,
    describe,
    modbus_value,
    observe,
    sample,
)
from reader.protocol import READ_RANGES, ROUTE, SECTIONS


class FaultTests(TestCase):
    def setUp(self):
        self.events = []
        self.now = datetime.now(UTC)

    def test_route(self):
        self.assertEqual(len(SECTIONS), 4)
        start, end = READ_RANGES["faults"]
        self.assertEqual([p.button for p in ROUTE[start : end + 1]], [35, 21, 22, 5, 1])
        self.assertEqual(
            {key for p in ROUTE[start : end + 1] for key in p.values}, FIELDS.keys()
        )

    def test_inputs(self):
        for value in [None, "unknown", "unavailable", "", "--", "n/a", "-1", "80000"]:
            self.assertIsNone(modbus_value(value))
        self.assertEqual(modbus_value("no_error"), "0")
        self.assertEqual(modbus_value("0010"), "10")

    def test_preserve_fault_pair(self):
        old = dict(FIELDS, boiler_fault="E:34")
        self.assertEqual(confirmed_pair(dict(FIELDS, complete=False), old), old)
        self.assertEqual(
            confirmed_pair({"probe_fault": "--", "complete": True}, old), old
        )
        self.assertEqual(confirmed_pair(dict(FIELDS, complete=True), old), FIELDS)
        self.assertEqual(confirmed_pair({}, {}), {})

    def test_partial(self):
        for value in [None, "unknown", "unavailable", "", "---", "  "]:
            self.assertIsNone(sample(dict(FIELDS, boiler_fault=value)))
        self.assertIsNone(sample({"probe_fault": "--"}))

    def test_catalog(self):
        for code, (title, _, _) in NT.items():
            self.assertEqual(describe("boiler_fault", "E:" + code, True)[0], title)
            self.assertNotEqual(describe("boiler_fault", "E:" + code)[0], title)
            self.assertNotEqual(describe("boiler_fault", code, True)[0], title)
        self.assertIn("TA", describe("probe_fault", "10")[0])
        self.assertIn("Nicht", describe("boiler_fault", "E:99", True)[0])

    def test_lifecycle(self):
        def feed(minutes, **kw):
            return [
                k
                for k, _ in observe(
                    self.events,
                    dict(FIELDS, **kw),
                    self.now + timedelta(minutes=minutes),
                    1,
                )
            ]

        self.assertEqual(feed(0), [])
        a = {"probe_fault": "10", "boiler_fault": "E:14"}
        self.assertEqual(feed(1, **a), ["started", "started"])
        self.assertEqual(feed(60, **a), [])
        self.assertEqual(feed(61, **a), ["reminder", "reminder"])
        self.assertEqual(feed(62, boiler_fault="E:34"), ["cleared", "changed"])
        self.assertEqual(feed(64), ["cleared"])
        self.assertEqual(self.events[0]["seconds"], 120)
        self.assertEqual(feed(65), [])

    def test_keep_active_when_trimming(self):
        for n in range(50):
            observe(
                self.events, {"probe_fault": "10", "boiler_fault": str(n)}, self.now
            )
        self.assertEqual(len(self.events), 22)
        self.assertIn("probe_fault", [x["field"] for x in self.events])
