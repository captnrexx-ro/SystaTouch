"""Per-controller memory and unknown structure tests."""

import json
from unittest import TestCase

from reader.display import Live
from reader.menu import GROUPS, MAX_UNKNOWN, Menu
from reader.pages import ROUTE


class MenuTest(TestCase):
    def setUp(self):
        self.menu = Menu()
        self.events = []
        self.screen = Live(self.events.append)
        self.screen.step = self.screen.target = 8
        self.screen.labels = {(10, 10): "Private", (60, 70): "89,4 °C"}
        self.screen.buttons = {16: (5, 5, 20, 20)}
        self.t = self.screen.started
        self.screen.deadline = self.t + 5

    def test_no_visit_status(self):
        self.menu.observe({"state": "page", "page_id": 8, "values": {"x": "private"}})
        restored = Menu(json.loads(json.dumps(self.menu.snapshot())))
        self.assertFalse(self.menu.dirty)
        self.assertEqual(restored.snapshot(), Menu({"confirmed": [8]}).snapshot())
        self.assertNotIn("confirmed", restored.snapshot())
        self.assertNotIn("private", json.dumps(restored.snapshot()))
        self.assertEqual(sum(map(len, GROUPS)), 14)

    def test_unknown(self):
        self.screen._navigate(self.t)
        self.screen._navigate(self.t + 5.1)
        event = self.events[-1]
        self.assertTrue(event["stable"])
        self.menu.observe(event)
        self.menu.observe(event)
        self.assertEqual(len(self.menu.discovered), 1)
        saved = json.dumps(self.menu.snapshot())
        self.assertNotIn("Private", saved)
        self.assertNotIn("89,4", saved)
        self.assertFalse(self.screen.choose(16, 0))
        for i in range(30):
            self.menu.observe({**event, "step": i})
        self.assertEqual(len(self.menu.discovered), MAX_UNKNOWN)

    def test_transient(self):
        self.screen._navigate(self.t)
        self.screen.labels[(99, 99)] = "another"
        self.screen._navigate(self.t + 5.1)
        self.menu.observe(self.events[-1])
        self.assertFalse(self.menu.discovered)

    def test_other_known_page(self):
        self.screen.labels = dict(ROUTE[13].labels)
        self.screen._navigate(self.t)
        self.screen._navigate(self.t + 5.1)
        self.menu.observe(self.events[-1])
        self.assertFalse(self.menu.discovered)

    def test_origins_survive_visits(self):
        from reader.explore import shape
        from reader.pages import BOUNDS

        labels = {**ROUTE[36].labels, (46, 87): "Sprache"}
        entry = {
            "path": ["System"],
            "structure": shape(labels, {k: BOUNDS[k] for k in (21, 22)}),
        }
        menu = Menu({"explored": [entry], "confirmed": [5, 8]})
        expected = {
            "Einstellungen": True,
            "Sprache": True,
            "Kontrolle": False,
            "Störungen": False,
        }
        for target in [5, 8, 6, 5]:
            event = menu.observe({"state": "page", "page_id": target})
            self.assertEqual(
                {e["name"]: e["locked"] for e in event["extras"]}, expected
            )
            self.assertNotIn("confirmed", event)
            menu = Menu(json.loads(json.dumps(menu.snapshot())))
