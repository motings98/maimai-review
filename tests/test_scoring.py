"""Synthetic judgement tables only. Run with python -m unittest discover -s tests."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/maimai-review/scripts")
)
from scoring import enrich


def ledger(**rows):
    table = {k: [0] * 5 for k in ("TAP", "HOLD", "SLIDE", "TOUCH", "BREAK")}
    table.update(rows)
    return {"breakdown": table, "events": []}


def event(kind, great=0, good=0, miss=0, **fields):
    return dict(note_type=kind, great=great, good=good, miss=miss, **fields)


class ScoringTest(unittest.TestCase):
    def test_old_format_untouched(self):
        data = {"events": [event("TAP", great=1)]}
        self.assertIs(enrich(data), data)

    def test_weighted_ordinary_groups(self):
        data = ledger(
            TAP=[1, 2, 1, 1, 0],
            HOLD=[0, 0, 0, 0, 1],
            SLIDE=[0, 0, 1, 0, 0],
            TOUCH=[0, 0, 0, 1, 0],
            BREAK=[1, 0, 0, 0, 0],
        )
        data["totals"] = {"great": None, "good": 2}
        data["events"] = [
            event("TAP", 1, 1),
            event("HOLD", miss=1),
            event("SLIDE", 1),
            event("TOUCH", good=1, loss=None),
        ]
        original = deepcopy(data)
        out = enrich(data)
        self.assertEqual(out["totals"], {"great": 2, "good": 2, "miss": 1})
        self.assertEqual([e["loss"] for e in out["events"]], [4.375, 12.5, 3.75, 3.125])
        self.assertIn("23.7500", out["score_note"])
        self.assertEqual(data, original)
        self.assertEqual(enrich(out), out)

    def test_no_assumed_judgements(self):
        data = ledger(TAP=[1, 1, 2, 0, 0], BREAK=[0, 1, 1, 0, 0])
        data["events"] = [
            {"great": 1},
            event("TAP", 1, None),
            event("BREAK", 1, break_p=1),
        ]
        out = enrich(data)
        self.assertEqual(out["events"], data["events"])
        self.assertIn("未核对", out["score_note"])

    def test_display_truncated_but_event_rounded(self):
        data = ledger(TAP=[0, 0, 1, 0, 0], BREAK=[1, 0, 0, 0, 0])
        data.update(achievement="97.6666%（S）", events=[event("TAP", 1)])
        self.assertEqual(enrich(data)["events"][0]["loss"], 3.3333)
        with self.assertRaisesRegex(ValueError, "达成率"):
            enrich(dict(data, achievement="97.6667%"))

    def test_manual_loss(self):
        data = ledger(TAP=[0, 0, 1, 0, 0], BREAK=[1, 0, 0, 0, 0])
        data["events"] = [event("TAP", 1, loss=3.3334)]
        out = enrich(data)["events"][0]
        self.assertEqual(out["loss"], 3.3334)
        self.assertIn("权重", out["loss_source"])
        data["events"][0]["loss"] = 3.4
        with self.assertRaisesRegex(ValueError, "手填"):
            enrich(data)

    def test_break_perfect_only_when_uniform(self):
        data = ledger(TAP=[0, 1, 0, 0, 0], BREAK=[0, 2, 0, 0, 0])
        data["events"] = [event("BREAK", break_p=1, loss=None)]
        for shown, expected in [
            ("100.7500%", 0.125),
            ("100.5000%", 0.25),
            ("100.6250%", None),
            ("", None),
            ("100.5%", None),
            ("100.7500%（待确认）", None),
        ]:
            with self.subTest(shown=shown):
                out = enrich(dict(data, achievement=shown))
                self.assertEqual(out["events"][0]["loss"], expected)
                self.assertLessEqual(len(out["score_note"]), 110)
                if expected:
                    self.assertIn("奖励", out["events"][0]["loss_source"])
        with self.assertRaisesRegex(ValueError, "达成率"):
            enrich(dict(data, achievement="100.6000%"))

    def test_break_perfect_and_great_can_offset(self):
        # With total weight 800, two GREAT steps cost as much as a lower P tier.
        data = ledger(TAP=[790, 0, 0, 0, 0], BREAK=[0, 1, 1, 0, 0])
        data.update(achievement="100.3250%", events=[event("BREAK", break_p=1)])
        self.assertIsNone(enrich(data)["events"][0]["loss"])
        data["events"] = [event("BREAK", great=1, break_p=1)]
        data["achievement"] = "100.4500%"
        self.assertIsNone(enrich(data)["events"][0].get("loss"))

    def test_break_great_discrete_grades(self):
        data = ledger(BREAK=[0, 0, 1, 0, 0])
        for value in ("80.4000%", "60.4000%", "50.4000%"):
            self.assertIn("相符", enrich(dict(data, achievement=value))["score_note"])
        with self.assertRaisesRegex(ValueError, "达成率"):
            enrich(dict(data, achievement="70.4000%"))

    def test_break_good_and_miss_include_base_and_bonus(self):
        data = ledger(BREAK=[0, 0, 0, 1, 1])
        data["achievement"] = "20.1500%"
        self.assertIn("80.8500", enrich(data)["score_note"])

    def test_no_break(self):
        data = ledger(TAP=[0, 1, 0, 0, 0])
        self.assertIn(
            "无绝赞", enrich(dict(data, achievement="100.0000%"))["score_note"]
        )

    def test_reject_malformed_table(self):
        for invalid in ([], [0, True, 0, 0, 0], [1, -1, 0, 0, 0], [0, 10**18, 0, 0, 0]):
            with self.assertRaisesRegex(ValueError, "TAP"):
                enrich(ledger(TAP=invalid))
        with self.assertRaisesRegex(ValueError, "五行"):
            enrich({"breakdown": {"TAP": [1, 0, 0, 0, 0]}})

    def test_reject_conflicting_counts(self):
        data = ledger(BREAK=[0, 1, 1, 0, 0])
        with self.assertRaisesRegex(ValueError, "明细合计"):
            enrich(dict(data, totals={"great": 0}))
        for events in (
            [event("TAP", 1)],
            [{"great": 2}],
            [event("TAP", break_p=1)],
            [event("BREAK", break_p=1), event("BREAK", break_p=1)],
        ):
            with self.assertRaisesRegex(ValueError, "第 .* 组"):
                enrich(dict(data, events=events))


if __name__ == "__main__":
    unittest.main()
