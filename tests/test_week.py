"""Week reader must stop at chart and never open reset or edit a weekday."""

import struct
from unittest import TestCase

from reader import pages, protocol, week


class WeekTest(TestCase):
    def setUp(self):
        self.s = week.Week(self.fail, "water")
        self.s.step = 27
        self.s.labels = dict(pages.ROUTE[27].labels)
        self.s.buttons = {5: pages.BOUNDS[5], 6: pages.BOUNDS[22], 7: (0, 35, 319, 184)}
        self.labels = {
            (31, 28): "Warmwasserprog.",
            (30, 51): "Mo Di Mi Do Fr",
            (30, 105): "Sa So",
        }
        self.boxes = [
            (16, 68, 303, 84),
            (16, 80, 75, 84),
            (76, 75, 279, 84),
            (280, 84, 303, 80),
            (88, 68, 88, 84),
            (16, 122, 303, 138),
            (16, 134, 87, 138),
            (88, 129, 291, 138),
            (292, 138, 303, 134),
        ]

    def step(self):
        t = self.s.started
        self.assertEqual(self.s._navigate(t), protocol._NO_TOUCH)
        return self.s._navigate(t + 1)

    def decode(self):
        return week.decode(self.labels, self.boxes, self.s.title)

    def test_graph(self):
        self.assertEqual(
            self.decode()[1]["segments"], [[0, 360, 0], [360, 1380, 1], [1380, 1440, 0]]
        )

    def test_gap(self):
        del self.boxes[2]
        self.assertIsNone(self.decode())

    def test_overlap(self):
        self.boxes.insert(2, self.boxes[1])
        self.assertIsNone(self.decode())

    def test_missing_and_duplicate(self):
        for days in ("Sa", "Sa So Mo", "Sa Sa So", "Wochenende"):
            self.labels[30, 105] = days
            self.assertIsNone(self.decode())

    def test_reset(self):
        self.s.labels = dict(pages.ROUTE[28].labels)
        self.assertEqual(self.step(), protocol._NO_TOUCH)

    def test_wrong_button(self):
        self.s.buttons[6] = (1, 2, 3, 4)
        self.assertEqual(self.step(), protocol._NO_TOUCH)

    def test_changed_page(self):
        t = self.s.started
        self.s._navigate(t)
        self.s.labels[20, 77] = "auf Standard setzen"
        self.assertEqual(self.s._navigate(t + 1), protocol._NO_TOUCH)

    def test_chart_opens_unchanged_group(self):
        self.assertEqual(self.step()[0], 6)
        self.assertFalse(self.s.choose(25, 1))
        self.s.buttons = {
            1: pages.BOUNDS[1],
            21: pages.BOUNDS[21],
            25: pages.BOUNDS[22],
        }
        self.s.labels = self.labels
        for box in self.boxes:
            self.s.rectangle(*box)
        self.assertEqual(self.step()[0], 25)
        self.assertIsNone(self.s.result)
        self.assertEqual(self.s.phase, "days")

    def test_wire(self):
        self.s.phase = "chart"
        self.s.reply(
            bytes([1, 0, 0, 0, 0, 10]) + struct.pack("<4H", *self.boxes[0]),
            self.s.started,
        )
        self.assertEqual(self.s.rectangles, self.boxes[:1])

    def test_unexpected_title(self):
        self.labels[31, 28] = "Zirkulationsprog"
        self.assertIsNone(self.decode())

    def test_incomplete(self):
        self.s.deadline = self.s.started - 1
        with self.assertRaises(protocol.DisplayError):
            self.s._navigate(self.s.started)

    def test_group_level_names(self):
        groups = {
            tuple(week.DAYS): [
                [0, 360, 0],
                [360, 720, 1],
                [720, 1080, 1],
                [1080, 1440, 0],
            ]
        }
        for kind, low in [("heat", "Absenken"), ("water", "Gesperrt")]:
            times = {tuple(week.DAYS): {360: "Normal", 720: "Komfort", 1080: low}}
            self.assertEqual(
                week.levels(groups, times, kind)[0]["segments"],
                [
                    [0, 360, low],
                    [360, 720, "Normal"],
                    [720, 1080, "Komfort"],
                    [1080, 1440, low],
                ],
            )

    def test_wrong_mode(self):
        for bad in ["Unbekannt", "Gesperrt", "Absenken"]:
            with self.assertRaises(protocol.DisplayError):
                week.levels(
                    {tuple(week.DAYS): [[0, 1440, 1]]},
                    {tuple(week.DAYS): {0: bad}},
                    "heat2",
                )

    def test_shifted_page(self):
        groups = {}
        rows = [
            {"days": d, "segments": [[0, 1440, 1]]}
            for d in [week.DAYS[:4], ["Fr"], ["Sa"], ["So"]]
        ]
        week.merge(groups, rows[:3])
        week.merge(groups, rows[1:])
        self.assertEqual(len(groups), 4)
        for days in [["Sa"], ["Sa", "So"]]:
            with self.assertRaises(protocol.DisplayError):
                week.merge(groups, [{"days": days, "segments": [[0, 1440, 0]]}])

    def test_program_selection(self):
        for k, idx in enumerate(("heat", "heat2", "heat3"), 1):
            s = week.Week(self.fail, idx)
            s.phase = "list"
            s.labels = {
                (31, 28): "Heizzeitprogramm",
                (155, 155): "Name Zeitprogramm",
                (72, 26 + 27 * k): s.title,
            }
            s.buttons = {21: (20, 36, 260, 206), 25: pages.BOUNDS[22]}
            s._navigate(s.started)
            self.assertEqual(
                s._navigate(s.started + 1),
                (21, 150, 26 + 27 * k) if k > 1 else (25, 288, 223),
            )
            if k > 1:
                s.labels[31, 28] = "Fremd"
                self.assertEqual(s._navigate(s.started + 3), protocol._NO_TOUCH)
                self.assertEqual(s._navigate(s.started + 4), protocol._NO_TOUCH)

    def test_day_grid_never_touched(self):
        self.s.phase = "days"
        self.s.buttons = {
            1: pages.BOUNDS[1],
            21: (13, 63, 210, 178),
            25: pages.BOUNDS[22],
        }
        self.s.labels = {(31, 28): self.s.title}
        self.assertEqual(self.step(), protocol._NO_TOUCH)

    def test_cursor_only(self):
        self.s.phase = "chart"
        self.s.buttons = {
            1: pages.BOUNDS[1],
            21: pages.BOUNDS[21],
            20: pages.BOUNDS[5],
            25: pages.BOUNDS[22],
        }
        self.s.labels = self.labels
        self.s.rectangles = self.boxes.copy()
        self.s.points = {tuple(week.DAYS[:5]): {300: "Normal", 1320: "Gesperrt"}}
        self.s.need_next = True
        self.assertEqual(self.step()[0], 20)
        self.s.rectangles = [(20, 92, 290, 120)]
        self.s._navigate(self.s.started + 3)
        self.assertEqual(self.s._navigate(self.s.started + 4)[0], 25)

    def test_partial_week(self):
        with self.assertRaises(protocol.DisplayError):
            week.levels({("Mo",): [[0, 1440, 1]]}, {("Mo",): {0: "Komfort"}}, "heat3")

    def test_blinking_icon_after_program_selection(self):
        for kind, y in (("heat2", 80), ("heat3", 107)):
            s = week.Week(self.fail, kind)
            s.phase = "list"
            s.labels = {
                (31, 28): "Heizzeitprogramm",
                (155, 155): "Name Zeitprogramm",
                (72, y): s.title,
            }
            s.buttons = {21: (20, 36, 260, 206), 25: pages.BOUNDS[22]}
            t = s.started
            s._navigate(t)
            self.assertEqual(s._navigate(t + 1), (21, 150, y))
            s.buttons[19] = (102, 210, 143, 237)
            for i in range(25):
                s.rectangle(296, 7, 314, 25)
                touch = s._navigate(t + 1.1 + i * 0.1)
                if touch != protocol._NO_TOUCH:
                    break
            self.assertEqual(touch, (25, 288, 223))
            self.assertEqual(s.phase, "chart")
