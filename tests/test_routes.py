"""Independent checks for standalone simai paths and slide skip protection."""

import sys
import unittest
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/maimai-review/scripts")
)
from routes import paths, protected


def canonical(lanes):
    """Only the order of lanes and alternatives within a segment is arbitrary."""
    return sorted(
        tuple(tuple(sorted(segment.split("/"))) for segment in lane) for lane in lanes
    )


class RoutesTest(unittest.TestCase):
    def check_lanes(self, notation, *lanes):
        expected = [lane.split() for lane in lanes]
        self.assertEqual(canonical(paths(notation)), canonical(expected), notation)

    def test_inner_line_and_neighbouring_outer_zone(self):
        self.check_lanes("1-4", "A1 B2 B3 A4")
        self.check_lanes("1-6", "A1 B8 B7 A6")
        self.check_lanes("1-3", "A1 A2/B2 A3")
        self.check_lanes("1-7", "A1 A8/B8 A7")

    def test_center_is_one_logical_segment(self):
        self.check_lanes("1-5", "A1 B1 C1/C2 B5 A5")
        self.check_lanes("7v2", "A7 B7 C1/C2 B2 A2")

    def test_rotation_preserves_the_center_and_wraps_edges(self):
        for start in range(1, 9):
            with self.subTest(start=start):
                a, b, c, d, e = [(start + n - 1) % 8 + 1 for n in range(5)]
                self.check_lanes(f"{a}-{d}", f"A{a} B{b} B{c} A{d}")
                self.check_lanes(f"{a}-{c}", f"A{a} A{b}/B{b} A{c}")
                self.check_lanes(f"{a}-{e}", f"A{a} B{a} C1/C2 B{e} A{e}")

    def test_arc_directions_depend_on_start(self):
        # The arrow denotes the initial direction viewed from the front.
        for start in range(1, 9):
            with self.subTest(start=start):
                clockwise = ">" if start in (7, 8, 1, 2) else "<"
                reverse = "<" if clockwise == ">" else ">"
                a, b, c = [(start + n - 1) % 8 + 1 for n in range(3)]
                self.check_lanes(f"{a}{clockwise}{c}", f"A{a} A{b} A{c}")
                a, b, c = [(start - n - 1) % 8 + 1 for n in range(3)]
                self.check_lanes(f"{a}{reverse}{c}", f"A{a} A{b} A{c}")
        self.check_lanes("1>1", "A1 A2 A3 A4 A5 A6 A7 A8 A1")
        self.check_lanes("6^1", "A6 A7 A8 A1")
        self.check_lanes("1^6", "A1 A8 A7 A6")

    def test_lightning_mirror(self):
        self.check_lanes("1s5", "A1 B8 B7 C1/C2 B3 B4 A5")
        self.check_lanes("1z5", "A1 B2 B3 C1/C2 B7 B6 A5")

    def test_small_curves_do_not_always_take_the_short_way(self):
        self.check_lanes("1p5", "A1 B8 B7 B6 A5")
        self.check_lanes("1q5", "A1 B2 B3 B4 A5")
        self.check_lanes("1p6", "A1 B8 B7 B6 B5 B4 B3 B2 B1 B8 B7 A6")
        self.check_lanes("1q4", "A1 B2 B3 B4 B5 B6 B7 B8 B1 B2 B3 A4")

    def test_grand_curves_and_alternatives(self):
        self.check_lanes("1pp3", "A1 B1 C1/C2 B4 A3")
        self.check_lanes("1qq7", "A1 B1 C1/C2 B6 A7")
        self.check_lanes("1pp8", "A1 B1 C1/C2 B4 A3 A2 A1/B1 A8")
        self.check_lanes("1qq2", "A1 B1 C1/C2 B6 A7 A8 A1/B1 A2")
        self.check_lanes("1pp6", "A1 B1 C1/C2 B4 A3 A2 B1 B8/C1/C2 B7/B6 A6")
        self.check_lanes("8pp5", "A8 B8 C1/C2 B3 A2 A1 B8 B7/C1/C2 B5/B6 A5")
        self.check_lanes("1qq4", "A1 B1 C1/C2 B6 A7 A8 B1 C1/C2/B2 B3/B4 A4")

    def test_fan_has_three_lanes_and_three_distinct_or_endings(self):
        self.check_lanes("1w5", "A1 B2 B3 A4/D5", "A1 B1 C1/C2 B5/A5", "A1 B8 B7 A6/D6")
        self.check_lanes("5w1", "A5 B6 B7 A8/D1", "A5 B5 C1/C2 B1/A1", "A5 B4 B3 A2/D2")

    def test_corner_shape_and_protected_segments_are_one_based(self):
        self.check_lanes("1V75", "A1 A8/B8 A7 A6/B6 A5")
        self.check_lanes("1V35", "A1 A2/B2 A3 A4/B4 A5")
        for shape, expected in {
            "1-3": [2],
            "8<7": [1],
            "1>3": [2],
            "1V75": [2, 4],
            "1V35": [2, 4],
            "5V73": [2],
            "1-4": [],
            "1w5": [],
            "1s5": [],
        }.items():
            with self.subTest(shape=shape):
                self.assertEqual(protected(shape), expected)

    def test_chain_has_one_shared_turn_and_its_own_protection(self):
        self.check_lanes("7>8>1", "A7 A8 A1")
        self.assertEqual(protected("7>8>1"), [2])
        self.check_lanes("1-3-5", "A1 A2/B2 A3 A4/B4 A5")
        self.assertEqual(protected("1-3-5"), [])
        self.assertEqual(protected("1V35"), [2, 4])

    def test_invalid_syntax_and_geometry(self):
        for bad in (
            "",
            "0-4",
            "1-9",
            "1x3",
            "1-2",
            "1^5",
            "1w4",
            "1s6",
            "1V45",
            "1V31",
        ):
            with self.subTest(shape=bad), self.assertRaises(ValueError):
                paths(bad)


if __name__ == "__main__":
    unittest.main()
