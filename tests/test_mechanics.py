"""Regression cases for mechanism reviews and optional BREAK PERFECT events."""

import sys
import unittest
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/maimai-review/scripts")
)
from types import SimpleNamespace

from build import optional_p, paper_view, validate
from evidence import audit
from mechanics import check_mechanics, mechanics_warnings, resolve_cues
from routes import paths, route_note


class ReviewTest(unittest.TestCase):
    def test_each_requires_before_hit_evidence(self):
        event = {"title": "左侧双押", "why": "两次判定只隔了一帧。"}
        self.assertTrue(mechanics_warnings(event))
        self.assertTrue(
            mechanics_warnings({**event, "pattern": "两个粉圈半径不同，先后到线。"})
        )
        self.assertFalse(
            mechanics_warnings(
                {**event, "pattern": "两个橙色绝赞同步扩张，黄色引导线重合。"}
            )
        )
        self.assertFalse(mechanics_warnings({"title": "不是双押"}))

    def test_slide_explanation(self):
        event = {"good": 1, "cause": "星头可能偏早"}
        self.assertTrue(mechanics_warnings(event))
        self.assertTrue(mechanics_warnings({"cause": "这里跳区了"}))
        self.assertFalse(mechanics_warnings({"cause": "没有证据指向中途漏区"}))
        self.assertFalse(
            mechanics_warnings({"cause": "可能跳区", "why": "轨道连续消除，尾判为 CP"})
        )
        self.assertFalse(
            mechanics_warnings(
                {"cause": "蹭入 A4", "hands": "手缘经过 B4", "slide": "3-6"}
            )
        )

    def test_zone_and_route(self):
        self.assertIn("之外", route_note({"slide": "3-6", "check_zone": "A4"}))
        self.assertIn("属于", route_note({"slide": "3-5", "check_zone": "A4"}))
        self.assertIn("属于", route_note({"slide": "1w5", "check_zone": "D6"}))
        self.assertIn("属于", route_note({"slide": "1w5", "check_zone": "C2"}))
        with self.assertRaises(ValueError):
            route_note({"check_zone": "A4"})
        with self.assertRaises(ValueError):
            route_note({"slide": "3-6", "check_zone": "A9"})

    def test_exact_checkpoints(self):
        event = {"checkpoints": [[1.0, "头判"], [1.017, "尾判"]]}
        check_mechanics(event, 0, 2)
        self.assertEqual(
            resolve_cues(event, [0.983, 1.0, 1.016667], 60), [[1, "头判"], [2, "尾判"]]
        )
        with self.assertRaises(ValueError):
            resolve_cues(event, [0.983, 1.0], 60)
        for invalid in (
            [[1.5, ""], [2, "A"]],
            [[1.1, "A"], [1.0, "B"]],
            [[2, "A"]],
            [[float("nan"), "B"]],
        ):
            with self.assertRaises(ValueError):
                check_mechanics({"checkpoints": invalid}, 0, 2)

    def test_break_filter_priority(self):
        self.assertTrue(optional_p({"break_p": 1, "great": 0, "good": 0, "miss": 0}))
        self.assertFalse(optional_p({"note_type": "BREAK", "great": 1}))
        for key in ("great", "good", "miss"):
            self.assertFalse(optional_p({"break_p": 1, key: 1}))
        self.assertFalse(optional_p({"break_p": 0, "note_type": "BREAK"}))

    def test_same_numbering_in_filtered_pdf(self):
        output = {
            "has_break_p": True,
            "events": [{"id": 1}, {"id": 2, "optional_p": True}, {"id": 3}],
            "check": "full",
            "basic": {"check": "normal"},
        }
        report = paper_view(output, False)
        self.assertEqual(report["check"], "normal")
        self.assertEqual([e["id"] for e in report["events"]], [1, 3])
        self.assertEqual(len(paper_view(output, True)["events"]), 3)
        self.assertEqual(output["check"], "full")

    def test_filtered_audit_and_simultaneous_p(self):
        common = {
            "a": 1.0,
            "b": 1.05,
            "title": "判定",
            "judge": "MISS",
            "why": "没压满",
            "how": "回看",
            "confidence": "画面可见",
            "miss": 1,
        }
        p = {
            **common,
            "miss": 0,
            "break_p": 1,
            "note_type": "BREAK",
            "judge": "PERFECT",
        }
        m = SimpleNamespace(size=(100, 100), duration=3)
        rows = validate({"events": [p, common]}, m)
        self.assertEqual(len(rows), 2)
        issues = audit({}, [common.copy()], [2])
        self.assertTrue(all("第 2 组" in s for s in issues))
        self.assertTrue(any("力度" in s for s in issues))
        with self.assertRaises(ValueError):
            validate({"events": [p, common, p]}, m)

    def test_single_slide_inventory(self):
        valid = 0
        for i in range(1, 9):
            for j in range(1, 9):
                for shape in [
                    "-",
                    "v",
                    ">",
                    "<",
                    "^",
                    "p",
                    "q",
                    "pp",
                    "qq",
                    "s",
                    "z",
                    "w",
                    *[f"V{k}" for k in range(1, 9)],
                ]:
                    try:
                        routes = paths(f"{i}{shape}{j}")
                    except ValueError:
                        continue
                    self.assertEqual(len(routes), 3 if shape == "w" else 1)
                    self.assertTrue(all(lane[0] == f"A{i}" for lane in routes))
                    if shape != "w":
                        self.assertEqual(routes[0][-1], f"A{j}")
                    valid += 1
        self.assertEqual(valid, 608)
