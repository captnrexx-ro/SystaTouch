"""Interactive display never accepts arbitrary touch coordinates."""

from unittest import TestCase

from reader import display, protocol
from reader.pages import BOUNDS, ROUTE


class LiveTest(TestCase):
    def setUp(self):
        self.events = []
        self.s = display.Live(self.events.append)
        self.s.step = 5
        self.s.labels = dict(ROUTE[5].labels)
        self.s.buttons = {33: BOUNDS[33], 32: BOUNDS[32]}
        self.t = self.s.started
        self.s._navigate(self.t)

    def test_revision_and_routes(self):
        self.assertFalse(self.s.choose(6, 0))
        self.assertFalse(self.s.choose(13, 1))
        self.assertTrue(self.s.choose(6, 1))
        self.assertFalse(self.s.choose(19, 1))
        self.assertEqual(self.s._navigate(self.t + 0.25)[0], 33)
        self.assertEqual(self.s.step, 6)
        self.assertFalse(self.s.labels)

    def test_wrong_button(self):
        self.s.buttons[32] = (0, 0, 10, 10)
        self.assertTrue(self.s.choose(19, 1))
        self.assertEqual(self.s._navigate(self.t + 0.2), protocol._NO_TOUCH)

    def test_timeout(self):
        self.s.choose(6, 1)
        self.s._navigate(self.t + 6)
        self.assertEqual(self.events[-1]["state"], "unknown")
        self.assertIsNotNone(self.s.reading)

    def test_idle(self):
        with self.assertRaises(TimeoutError):
            self.s._navigate(self.t + 91)
        self.assertTrue(self.s.expired)

    def test_redact(self):
        self.assertEqual(
            display.diagnostic({(2, 3): "45,8 °C", (4, 5): "private"}, {}),
            {"schema": 1, "fields": [[2, 3, "°C"], [4, 5, None]], "buttons": []},
        )

    def test_return(self):
        self.s.step = 34
        self.assertEqual(self.s._next(), 5)
        self.s.step = 17
        self.assertEqual(self.s._next(), 5)
        self.s.step = 4
        self.assertEqual(self.s._next(), 5)
