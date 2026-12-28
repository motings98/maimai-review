"""Synthetic hand observations. A second camera or a second contact adds no score."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

SKILL = Path(__file__).resolve().parents[1] / "skills/maimai-review"
sys.path.insert(0, str(SKILL / "scripts"))

from build import compile_review
from contacts import input_note, input_points
from evidence import audit, proofs
from mechanics import check_mechanics, mechanics_warnings, resolve_cues


def event(**edits):
    c = {
        "case": "外蹭内",
        "key": 2,
        "outer": "指尖向 2 号外键移动",
        "inner": "掌侧移入 A2",
        "outer_at": 1.2,
        "inner_at": 1.25,
        "first_key": 2,
        "first_at": 1.217,
        "cross": "新跨入",
        "window": "已入窗",
    }
    c.update(edits)
    return {
        "a": 1.2,
        "b": 1.3,
        "title": "同号连点",
        "judge": "FAST GOOD",
        "note_type": "TAP",
        "good": 1,
        "great": 0,
        "miss": 0,
        "pattern": "两颗 2 先后靠线",
        "hands": "同一手沿盘边下扫，另一手在 7",
        "why": "第一颗 CP，后一个 2 消失并出早绿",
        "how": "保持节拍，收窄手缘",
        "confidence": "画面可见",
        "input_check": c,
    }


def timing(**edits):
    c = {
        "case": "内外时差",
        "outer_key": 1,
        "outer_at": 1.25,
        "outer": "一手点在键帽上",
        "comparison": "同机同设置两组 1+2 都是 1 外键 CP，2 内屏 LATE GREAT",
    }
    c.update(edits)
    r = event(**c)
    for k in ("first_at", "first_key", "cross", "window"):
        del r["input_check"][k]
    r.update(
        title="混打",
        pattern="两颗黄圈同径",
        hands="左手贴屏，右手落在键帽",
        good=0,
        great=1,
        judge="LATE GREAT",
        why="1 号 CP，2 号 LATE GREAT",
    )
    return r


class ContactChecks(unittest.TestCase):
    def test_both_directions_are_inferences(self):
        for row in [
            event(),
            event(case="内蹭外", inner_at=1.2, outer_at=1.25),
            dict(event(), judge="早粉", great=1, good=0),
        ]:
            check_mechanics(row, 1, 2)
            self.assertFalse(audit({}, [row]))
            self.assertIn("推断", input_note(row))
            self.assertEqual(row["great"] + row["good"], 1)

    def test_no_claim_without_repeat_or_new_input(self):
        for fields in [
            {"first_key": 3},
            {"first_at": None},
            {"first_at": 1.3},
            {"first_at": 1.18},
            {"window": "不明"},
            {"window": "未入窗"},
            {"cross": "持续覆盖"},
            {"cross": None},
            {"outer_at": None},
            {"outer_at": 1.25},
            {"outer_key": 8},
            {"case": "内蹭外"},
            {"inner_at": 1.32},
            {"inner": "被挡"},
            {"outer": "未拍到"},
        ]:
            with self.subTest(fields=fields):
                row = event(**fields)
                self.assertTrue(audit({}, [row]))
                self.assertIn("待核实", input_note(row))

    def test_target_evidence(self):
        for fields in [
            {"note_type": "TOUCH"},
            {"note_type": "SLIDE"},
            {"good": 0},
            {"judge": "LATE GOOD"},
            {"judge": "疑似 FAST GOOD"},
            {"judge": "MISS"},
            {"judge": "FAST GREAT"},
            {"hands": ""},
            {"pattern": ""},
        ]:
            self.assertTrue(mechanics_warnings(dict(event(), **fields)), fields)

    def test_timing_is_not_two_hits(self):
        row = timing()
        check_mechanics(row, 1, 2)
        self.assertFalse(audit({}, [row]))
        self.assertIn("1 号外键", input_note(row))
        self.assertIn("A2", input_note(row))
        self.assertEqual(
            resolve_cues(row, [1.2, 1.25, 1.3], 60),
            [[1, "内屏 A2 · 1 号外键"], [2, "目标出判"]],
        )
        for fields in [
            {"comparison": None},
            {"outer_key": 3, "inner_key": 5},
            {"inner_at": 1.32},
            {"inner_at": None},
            {"comparison": "内屏固定慢 2 帧"},
        ]:
            self.assertTrue(mechanics_warnings(timing(**fields)))

    def test_uncalibrated_dual(self):
        for r in (event(), timing()):
            self.assertTrue(audit({"hand_crop": [0, 0, 40, 40]}, [r]))
            self.assertEqual(r["confidence"], "待核实")
        self.assertFalse(
            audit({"hand_crop": [0, 0, 40, 40], "hand_offset": 0}, [event()])
        )

    def test_no_automatic_second_hit(self):
        self.assertTrue(mechanics_warnings({"cause": "内屏一定比外键慢两帧"}))
        self.assertTrue(mechanics_warnings({"why": "同帧必定判两次"}))
        self.assertTrue(mechanics_warnings({"cause": "外蹭内"}))
        self.assertFalse(mechanics_warnings({"how": "不能说内屏一定比外键慢两帧。"}))
        row = event(
            case="边界复核", inner="看不清", outer_at=None, inner_at=None, first_at=None
        )
        self.assertEqual(input_points(row), [])
        self.assertFalse(audit({}, [row]))
        self.assertNotIn("推断", input_note(row))
        self.assertEqual(input_note({}), "")
        self.assertFalse(mechanics_warnings({}))

    def test_nested_claims_are_not_presented_as_facts(self):
        r = timing(comparison="同机同段两次出现外 CP 内粉。内屏固定慢两帧。")
        r["cause"] = "同帧必定判两次。"
        old = r["input_check"]
        self.assertTrue(audit({}, [r]))
        self.assertNotIn("固定慢", input_note(r))
        self.assertIn("外 CP 内粉", input_note(r))
        self.assertIn("固定慢", old["comparison"])
        self.assertNotIn("必定", r["cause"])
        self.assertTrue(audit({}, [dict(event(), hands="两手主动交替落在 2 号")]))
        self.assertTrue(audit({}, [event(outer="没有压满")]))

    def test_time_and_field_validation(self):
        for k, v in [
            ("outer", None),
            ("inner", " "),
            ("case", []),
            ("key", 0),
            ("key", True),
            ("first_key", 9),
            ("window", False),
            ("cross", "可能"),
            ("inner_at", False),
            ("outer_at", float("nan")),
            ("inner_at", 2),
            ("first_at", -1),
            ("comparison", 7),
        ]:
            with self.assertRaises(ValueError):
                check_mechanics(event(**{k: v}), 1, 2)

    def test_workflow_examples(self):
        examples = re.findall(
            r"```json\s*(.*?)```",
            (SKILL / "references/workflow.md")
            .read_text(encoding="utf-8")
            .split("### 内外输入复核")[1]
            .split("### 星星收尾复核")[0],
            re.DOTALL,
        )
        a, b = map(json.loads, examples)
        for row in [a, dict(timing(), input_check=b, b=24.2)]:
            check_mechanics(row, 0, 25)
            self.assertFalse(mechanics_warnings(row))

    def test_proof_order_and_replay(self):
        m = SimpleNamespace(duration=4, size=(200, 100), fps=60)
        image = Image.new("RGB", (100, 100))
        frames = [(1 + i / 60, image, None, None, None) for i in range(61)]
        r = event()
        r["checkpoints"] = [[1.2, "手缘"]]
        r.update(
            slide="6-1",
            check_zone="A2",
            tail_check={"case": "待核实", "track_at": 1.2, "tap_at": 1.3},
        )
        self.assertEqual(
            resolve_cues(r, [t[0] for t in frames], 60)[0],
            [12, "手缘 · 轨道末段 · 2 号外键"],
        )
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("evidence.views", return_value=frames),
        ):
            proofs(m, {}, [r], tmp)
            for name, h in [("tail", 2), ("input", 4)]:
                with Image.open(Path(tmp) / f"001-{name}.jpg") as im:
                    self.assertEqual(im.size, (450, 403 * h))

    def test_mapped_frame_collisions(self):
        m = SimpleNamespace(duration=4, size=(200, 100), fps=60)
        image = Image.new("RGB", (100, 100))
        frames = [
            (1 + i / 60, image, image, 1 + (12 if i == 15 else i) / 60, 100)
            for i in range(61)
        ]
        data = {
            "song": "demo",
            "crop": [100, 0, 100, 100],
            "hand_crop": [0, 0, 100, 100],
            "hand_offset": 0,
            "sync_evidence": "合成双画面",
        }
        for row in (event(), event(first_at=1.299)):
            with (
                patch("build.views", return_value=frames),
                patch("build.encode", return_value=""),
            ):
                out = compile_review(dict(data, events=[row]), m, [row], 360)
                self.assertEqual(len(out["events"]), 1)
                self.assertIn("待核实", out["events"][0]["input_note"])
                self.assertTrue(any("同一原帧" in s for s in out["audit"]))
