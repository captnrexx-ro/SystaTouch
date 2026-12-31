"""Simulate display changes without an active controller."""

from unittest import TestCase

from reader import installer as i
from reader import protocol as p
from reader.curve import LIMITS, Change


class ChangeTests(TestCase):
    def test_denied(self):
        for args in [
            ("water_delta", 5, 6),
            ("circulation_delta", 5, 6),
            ("water_follows_heating", 0, 1),
            ("circulation_follows_water", 0, 1),
            ("control", 1, 2),
            ("max_flow_temp", 70, 69),
            ("freeze_temp", 2, 3),
            ("boiler_lift", 0, 1),
            ("base_temp", 35, 35),
            ("base_temp", 35, 37),
            ("preheat", 120, 150),
            ("preheat", 120, 119),
            ("preheat", 120, 110),
            ("slope", 1.3, 1.35),
            ("slope", 1.6, 1.7),
            ("slope", 1.3, "NaN"),
            ("base_temp", 35, True),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                Change(*args)

    def simulate(self, change, wrong=None):
        screen = i.InstallerScreen("0001", change=change)
        screen.stage = "menu"
        screen.deadline = 300
        role = i.MASTER
        keys = []
        for t in range(1, 80):
            m = screen.move
            screen.labels = m.labels.copy()
            screen.buttons = i.BUTTONS.copy()
            if m.role:
                screen.labels[300, 134] = role
            if m.key == 22:
                screen.buttons[19] = (102, 210, 143, 237)
            if m.field:
                unit = m.field[-1]
                raw = m.expected if m.expected is not None else 1
                if m.expected is not None:
                    if m.editing:
                        screen.buttons = {k: i.BUTTONS[k] for k in (3, 4, 25, 26)}
                        screen.labels.clear()
                    else:
                        screen.buttons.pop(25)
                    if wrong == "buttons" and m.editing:
                        screen.buttons[4] = (0, 0, 1, 1)
                    if wrong == "other_field" and m.editing:
                        screen.labels[20, 53] = "Steilheit"
                    if wrong == "cancel_missing" and m.editing:
                        del screen.buttons[26]
                    if wrong == "lost_context" and m.editing:
                        screen.edit_field = None
                    if wrong == "stale" and m.key == 23:
                        raw += 1
                    if wrong == "target" and m.key == 25:
                        raw += 1
                screen.labels[300, 133 if unit else 134] = (
                    f"{raw} {unit}" if unit else "Außentemperatur"
                )
            result = screen._navigate(t)
            if screen.reading:
                break
            if result == p._NO_TOUCH:
                with self.assertRaises(p.NavigationTimeout):
                    screen._navigate(500)
                return keys
            if m.field and m.expected is not None:
                keys.append(result[0])
        self.assertTrue(screen.reading)
        self.assertEqual(screen.data[change.field], change.target)
        return keys

    def test_all_fields_both_directions(self):
        for key, old in zip(LIMITS, [35, 1.3, 20, 10, 120], strict=True):
            for direction in [-1, 1]:
                change = Change(key, old, round(old + direction * LIMITS[key][2], 1))
                self.assertEqual(
                    self.simulate(change), [23, 3 if direction > 0 else 4, 25, 5]
                )

    def test_no_save_on_wrong_display(self):
        for wrong in [
            "buttons",
            "target",
            "stale",
            "other_field",
            "cancel_missing",
            "lost_context",
        ]:
            keys = self.simulate(Change("base_temp", 35, 36), wrong)
            self.assertNotIn(25, keys)
            if wrong == "stale":
                self.assertFalse(keys)
