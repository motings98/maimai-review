"""Small deterministic clocks and coloured video frames, no player footage."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/maimai-review/scripts")
)
from build import reconcile, validate
from evidence import audit, check_views, joined, views
from frames import collect

GAME = [80, 0, 80, 80]
HAND = [0, 0, 80, 80]
PAIR = {"crop": GAME, "hand_crop": HAND, "events": []}


class Movie:
    duration = 2
    fps = 10
    size = (160, 80)

    def read(self, start, end, box, hz=0, max_side=None):
        for i in range(20):
            t = i / 10
            if start <= t < end:
                rgb = (255, i, 0) if box == HAND else (0, i, 255)
                yield t, Image.new("RGB", (80, 80), rgb)


class EvidenceTest(unittest.TestCase):
    def test_basic_views(self):
        for t, game, hand, ht, side in views(Movie(), PAIR, 0.2, 0.6, 120):
            self.assertEqual(t, ht)
            im = joined(game, hand, side)
            self.assertEqual(im.size, (160, 80))
            self.assertEqual(im.getpixel((10, 10)), (255, round(t * 10), 0))
            self.assertEqual(im.getpixel((90, 10)), (0, round(t * 10), 255))
        self.assertIn("未校准", check_views(PAIR, Movie.size))

    def test_single_view(self):
        _t, g, h, ht, side = next(views(Movie(), {"crop": GAME}, 0.0, 0.3, 120))
        self.assertIsNone(h)
        self.assertIsNone(ht)
        self.assertIs(joined(g, h, side), g)

    def test_offset_both_signs(self):
        for shift in (-0.2, 0.2):
            d = dict(PAIR, hand_offset=shift, sync_evidence="起点与末尾相差两帧")
            check_views(d, Movie.size)
            for t, game, hand, ht, side in views(Movie(), d, 0.5, 1.1, 120):
                self.assertAlmostEqual(ht, t + shift)
                self.assertEqual(hand.getpixel((0, 0))[1], round(ht * 10))

    def test_invalid_shift_and_views(self):
        for data in (
            dict(PAIR, hand_offset=0),
            dict(PAIR, crop=HAND),
            dict(PAIR, crop_a=GAME),
            dict(PAIR, events=[{"crop_b": HAND}]),
        ):
            with self.assertRaises(ValueError):
                check_views(data, Movie.size)
        with self.assertRaisesRegex(ValueError, "超出片源"):
            list(views(Movie(), dict(PAIR, hand_offset=-0.4), 0, 0.8, 120))

    def test_independent_marks(self):
        g = Image.new("RGB", (80, 80), "blue")
        h = Image.new("RGB", (80, 80), "red")
        both = joined(g, h, 80, None, [0.5, 0.5, 0.18])
        self.assertEqual(both.crop((80, 0, 160, 80)).tobytes(), g.tobytes())
        self.assertNotEqual(both.crop((0, 0, 80, 80)).tobytes(), h.tobytes())

    def test_unverified_cause_and_loss(self):
        r = {
            "a": 1,
            "b": 1.06,
            "miss": 1,
            "why": "2 号位 MISS。手指没压满。",
            "how": "用掌根压满。请回看落点。",
            "cause": "没压满",
            "confidence": "画面可见",
            "loss": 0.02,
        }
        notes = "".join(audit({}, [r]))
        self.assertIn("到线", notes)
        self.assertIn("力度", notes)
        self.assertNotIn("没压满", r["cause"])
        self.assertEqual(r["why"], "2 号位 MISS。")
        self.assertEqual(r["how"], "请回看落点。")
        self.assertEqual(r["confidence"], "待核实")
        self.assertIsNone(r["loss"])

    def test_no_claim_about_pressure(self):
        r = {"a": 0.4, "b": 0.6, "why": "看不出是否没压满", "confidence": "画面可见"}
        self.assertFalse(audit({}, [r]))
        self.assertEqual(r["confidence"], "画面可见")

    def test_local_evidence_without_total(self):
        r = {"miss": 1, "good": 0, "great": 0, "confidence": "画面可见"}
        text = reconcile({}, [r])
        self.assertIn("MISS 1", text)
        self.assertIn("片段", text)
        self.assertNotIn("/?", text)
        self.assertNotIn("数量相符", text)
        totals = {"miss": 1, "great": 0, "good": 0}
        text = reconcile(
            {"totals": totals, "breakdown": {"BREAK": [1, 1, 0, 0, 0]}}, [r]
        )
        self.assertIn("绝赞普通 P 数量未对齐", text)

    def test_overlapping_windows_not_duplicate_frames(self):
        r = {
            "title": "局部",
            "judge": "待核实",
            "why": "待核实",
            "how": "复查",
            "a": 0.4,
            "b": 0.6,
            "confidence": "待核实",
        }
        d = dict(PAIR, events=[r, dict(r, a=0.5, b=0.7)])
        self.assertEqual(len(validate(d, Movie())), 2)
        with self.assertRaisesRegex(ValueError, "时间相同"):
            validate(dict(PAIR, events=[r, r]), Movie())

    def test_consecutive_changes(self):
        class Digits:
            def read(self, *args):
                for i, x in enumerate([255, 254, 1, 255, 255, 251]):
                    yield i, Image.new("L", (8, 8), x)

        opts = SimpleNamespace(hud=0, changes=3, crop=[0, 0, 8, 8])
        self.assertEqual([i for i, _ in collect(Digits(), 0, 6, opts)], [0, 2, 3, 5])


if __name__ == "__main__":
    unittest.main()
