"""Exploration tests without controller traffic."""

import json
from unittest import TestCase

from reader.explore import NO, Explorer, commands, shape
from reader.menu import Menu
from reader.pages import BOUNDS, ROUTE


class TestExplore(TestCase):
    def setUp(self):
        self.events = []
        self.s = Explorer(self.events.append)
        self.s.step = 0
        self.t = self.s.started
        self.s.labels = {
            **ROUTE[5].labels,
            (199, 107): "Solar",
            (277, 107): "Speicher",
            (199, 208): "Pellet",
        }
        self.s.buttons = {
            31: (164, 36, 234, 106),
            34: (242, 36, 312, 106),
            36: (164, 137, 234, 207),
            35: BOUNDS[35],
        }
        self.s._navigate(self.t)
        self.s._navigate(self.t + 0.5)

    def test_tiles(self):
        self.assertEqual(
            self.events[-1]["choices"], {31: "Solar", 34: "Speicher", 35: "System"}
        )
        self.assertFalse(self.s.choose(36, 1))
        self.assertFalse(self.s.choose(31, 2))
        self.assertTrue(self.s.choose(31, 1))
        self.assertFalse(self.s.choose(34, 1))
        self.assertEqual(self.s._navigate(self.t + 0.6), (31, 199, 71))

    def test_recheck(self):
        self.assertTrue(self.s.choose(31, 1))
        self.s.labels[(199, 107)] = "Einmalig erwärmen"
        self.assertEqual(self.s._navigate(self.t + 0.6), NO)
        self.assertEqual(self.s.path, ())

    def test_coordinates(self):
        self.s.buttons[34] = (242, 37, 312, 106)
        self.assertNotIn(34, commands((), self.s.labels, self.s.buttons))

    def test_list(self):
        labels = {**ROUTE[36].labels, (46, 87): "Sprache"}
        b = {k: BOUNDS[k] for k in (21, 22, 1)}
        self.assertEqual(set(commands(("System",), labels, b)), {1, 102, 103})
        labels[(46, 121)] = "Brenner starten"
        self.assertNotIn(102, commands(("System",), labels, b))

    def test_mask(self):
        self.s.labels[(99, 18)] = "secret"
        self.s.labels[(70, 40)] = "91,1 °C"
        m = Menu()
        event = {
            "state": "explore",
            "path": [],
            "diagnostic": shape(self.s.labels, self.s.buttons),
            "record": True,
        }
        m.observe(event)
        m.observe(event)
        saved = json.dumps(m.snapshot())
        self.assertIn("Solar", saved)
        self.assertNotIn("secret", saved)
        self.assertNotIn("91,1", saved)
        self.assertEqual(len(Menu(json.loads(saved)).explored), 1)

    def test_unknown_action_locked(self):
        b = {5: BOUNDS[5], 23: (1, 1, 1, 1)}
        self.assertFalse(commands(("System", "Kontrolle"), {(31, 28): "System"}, b))
