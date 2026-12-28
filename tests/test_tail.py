"""Synthetic SLIDE / neighbouring TAP cases. No recording or sensor feed required."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/maimai-review/scripts")
)

from build import compile_review
from evidence import audit, proofs
from mechanics import check_mechanics, mechanics_warnings, resolve_cues
from tail import tail_note


def event(short=False, **timing):
    case = (
        {
            "case": "防蹭留尾",
            "track_state": "末段未消",
            "slide_result": "LATE GOOD",
            "tap_result": "PERFECT",
            "track_at": 1.4,
            "motion_at": 1.3,
        }
        if short
        else {
            "case": "收尾过冲",
            "track_state": "消尽",
            "slide_result": "CP",
            "tap_result": "FAST GOOD",
            "track_at": 1.3,
            "motion_at": 1.4,
        }
    )
    return {
        "title": "收尾",
        "a": 1.2,
        "b": 1.5,
        "confidence": "画面可见",
        "judge": "GOOD",
        "why": "对照末段和邻键",
        "how": "复查收手位置",
        "slide": "8-5" if short else "1>4",
        "check_zone": "A6" if short else "A5",
        "hands": "经 B6 内收，在 A5 前离开" if short else "越过 A4 扫入 A5",
        "pattern": "终点旁有待击打的 TAP",
        "note_type": "SLIDE" if short else "TAP",
        "good": 1,
        "great": 0,
        "miss": 0,
        "tail_check": {**case, "tap_at": 1.5, **timing},
    }


class TailReviewTest(unittest.TestCase):
    def test_independent_judgements_no_double_count(self):
        for short in (True, False):
            r = event(short)
            check_mechanics(r, 1, 2)
            self.assertFalse(audit({}, [r]))
            self.assertEqual(r["confidence"], "推断")
            self.assertEqual(r["good"], 1)
            line = tail_note(r)
            self.assertIn("终点 A5" if short else "终点 A4", line)
            self.assertIn("SLIDE LATE GOOD" if short else "SLIDE CP", line)
            self.assertIn("TAP PERFECT" if short else "TAP FAST GOOD", line)

    def test_overrun_alternatives(self):
        for field in (
            {"motion_at": 1.25},
            {"motion_at": 1.3},
            {"tap_at": 1.35},
            {"tap_at": 1.4},
            {"track_state": "末段未消"},
            {"slide_result": "MISS"},
            {"slide_result": None},
            {"tap_at": None},
            {"track_at": None},
            {"motion_at": None},
        ):
            self.assertTrue(mechanics_warnings(event(**field)), field)
        for grade in (
            "GOOD",
            "GOOD，早晚未知",
            "不是 FAST GOOD",
            "FAST GOOD / MISS",
            "LATE GOOD",
            "PERFECT",
            "MISS",
            "早晚不明的绿",
            None,
        ):
            self.assertTrue(mechanics_warnings(event(tap_result=grade)), grade)
        self.assertFalse(mechanics_warnings(event(tap_result="早绿")))
        self.assertFalse(
            mechanics_warnings(dict(event(tap_result="FAST GREAT"), great=1, good=0))
        )

    def test_no_false_short_tail(self):
        for field in (
            {"track_state": "后来补完"},
            {"track_state": "前段停滞"},
            {"track_state": "消尽"},
            {"track_state": None},
            {"track_at": 1.2},
            {"tap_at": 1.25},
            {"slide_result": "CP"},
            {"slide_result": "FAST GOOD"},
            {"slide_result": "MISS"},
            {"slide_result": "PERFECT"},
            {"slide_result": "GOOD 又变 CP"},
        ):
            self.assertTrue(mechanics_warnings(event(True, **field)), field)

    def test_ambiguity_and_position(self):
        for short in (True, False):
            for field in (
                {"hands": ""},
                {"hands": "手被挡住，看不清。"},
                {"pattern": ""},
                {"check_zone": None},
                {"check_zone": "A1"},
                {"check_zone": "B2"},
                {"check_zone": "A5" if short else "A4"},
                {"slide": "1w5"},
                {"good": 0},
                {"note_type": "HOLD"},
            ):
                r = dict(event(short), **field)
                self.assertTrue(audit({}, [r]), field)
                self.assertEqual(r["confidence"], "待核实")
                self.assertIn("待核实", tail_note(r))
            self.assertTrue(audit({"hand_crop": [0, 0, 100, 100]}, [event(short)]))
        self.assertFalse(
            mechanics_warnings(
                dict(event(), slide="5>8", check_zone="A1", hands="划完 A8 扫入 A1")
            )
        )

    def test_validation_and_legacy(self):
        for obj in (
            "",
            {},
            [],
            {"case": "猜测"},
            dict(event()["tail_check"], track_state="猜测"),
        ):
            with self.assertRaises(ValueError):
                check_mechanics({"tail_check": obj}, 0, 2)
        for invalid in (False, 1.99 + 0.01, float("nan"), -1, "1.41"):
            with self.assertRaises(ValueError):
                check_mechanics(event(tap_at=invalid), 0, 2)
        with self.assertRaises(ValueError):
            check_mechanics(event(slide_result=42), 0, 2)
        self.assertFalse(tail_note({}))
        self.assertEqual(resolve_cues({}, [1], 60), [])
        self.assertTrue(audit({}, [event(case="待核实")]))

    def test_free_text_claim_prompts_evidence(self):
        self.assertIn(
            "tail_check",
            " ".join(mechanics_warnings({"cause": "划过头蹭绿下一颗 TAP"})),
        )
        self.assertFalse(mechanics_warnings({"how": "收住手，别划过头蹭绿下一颗 TAP"}))
        self.assertFalse(mechanics_warnings({"cause": "排除收尾过冲，邻键出判在先"}))

    def test_checkpoints_and_merged_frames(self):
        times = [1.2, 1.3, 1.4, 1.5]
        self.assertEqual(
            resolve_cues(event(True), times, 60),
            [[1, "收尾动作"], [2, "轨道末段"], [3, "邻键判定"]],
        )
        r = dict(event(motion_at=1.301), checkpoints=[[1.3, "手缘"]])
        self.assertEqual(
            resolve_cues(r, times, 60),
            [[1, "手缘 · 轨道末段 · 收尾动作"], [3, "邻键判定"]],
        )
        with self.assertRaises(ValueError):
            resolve_cues(event(), [1.2, 1.3, 1.5], 60)

    def test_real_frame_collapse_and_proof_strip(self):
        from types import SimpleNamespace

        m = SimpleNamespace(size=(100, 100), duration=3, fps=60)
        row = event(motion_at=1.301)
        data = {"song": "demo", "events": [row]}
        frames = [
            (1 + i / 60, Image.new("RGB", (100, 100)), None, None, None)
            for i in range(61)
        ]
        with (
            patch("build.views", return_value=frames),
            patch("build.encode", return_value=""),
        ):
            out = compile_review(data, m, [row], 360)
            self.assertEqual(out["events"][0]["confidence"], "待核实")
            self.assertTrue(any("同一原帧" in warning for warning in out["audit"]))
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("evidence.views", return_value=frames),
        ):
            old = event()
            del old["tail_check"]
            proofs(m, data, [event(), old], tmp)
            with Image.open(Path(tmp) / "001-tail.jpg") as strip:
                self.assertEqual(strip.size, (450, 3 * 403))
            self.assertTrue((Path(tmp) / "002.jpg").is_file())
            self.assertFalse((Path(tmp) / "002-tail.jpg").exists())
