"""TAP 的外键和同号 A 区。所有时间均为录像观察帧，不能还原电气信号。"""

import math
import re

BOUNDARY = "边界复核"
TIMING = "内外时差"
DIRECTIONS = {"外蹭内": ("outer_at", "inner_at"), "内蹭外": ("inner_at", "outer_at")}
OBSERVED = ("outer_at", "inner_at", "first_at")


def check_input(r, start, end):
    c = r.get("input_check")
    if c is None:
        return
    if not isinstance(c, dict) or c.get("case") not in (*DIRECTIONS, TIMING, BOUNDARY):
        raise ValueError("input_check.case 填外蹭内、内蹭外、内外时差或边界复核")
    for name in ("key", "first_key", "outer_key", "inner_key"):
        n = c.get(name)
        if name != "key" and n is None:
            continue
        if type(n) is not int or not 1 <= n <= 8:
            raise ValueError(f"input_check.{name} 用玩家视角 1 至 8 的整数")
    for name in ("outer", "inner", "comparison"):
        s = c.get(name)
        if name == "comparison" and s is None:
            continue
        if not isinstance(s, str) or not 1 <= len(s.strip()) <= 80:
            raise ValueError(f"input_check.{name} 用 1 至 80 字说明观察或遮挡")
    for name in OBSERVED:
        t = c.get(name)
        if t is not None and (
            type(t) not in (int, float) or not math.isfinite(t) or not start <= t < end
        ):
            raise ValueError(f"input_check.{name} 须为回放窗口内的原片秒数或 null")
    if c.get("window") not in (None, "已入窗", "未入窗", "不明"):
        raise ValueError("input_check.window 填已入窗、未入窗或不明")
    if c.get("cross") not in (None, "新跨入", "持续覆盖", "不明"):
        raise ValueError("input_check.cross 填新跨入、持续覆盖或不明")


def input_points(r):
    c = r.get("input_check") or {}
    points = [(c[k], k) for k in OBSERVED if c.get(k) is not None]
    if points:
        points.append((r["b"], "target"))
    return sorted(points)


def input_cues(r):
    c = r.get("input_check")
    if not c:
        return []
    prefix = "观察" if c["case"] == BOUNDARY else ""
    labels = {
        "outer_at": f"{prefix}{c.get('outer_key') or c['key']} 号外键",
        "inner_at": f"{prefix}内屏 A{c.get('inner_key') or c['key']}",
        "first_at": "前一颗出判",
        "target": "目标出判",
    }
    return [[t, labels[k]] for t, k in input_points(r)]


def inferred(r):
    return bool(r.get("input_check")) and r["input_check"]["case"] != BOUNDARY


def input_note(r):
    c = r.get("input_check")
    if not c:
        return ""
    case = c["case"]
    if inferred(r):
        case += "（待核实）" if r.get("confidence") == "待核实" else "（推断）"
    parts = [
        f"{c.get('outer_key') or c['key']} 号外键 · {c['outer']}",
        f"A{c.get('inner_key') or c['key']} · {c['inner']}",
    ]
    if c["case"] in DIRECTIONS:
        parts.append(
            f"另一侧 · {c.get('cross') or '不明'}，后继 · {c.get('window') or '不明'}"
        )
    if c.get("comparison"):
        parts.append(c["comparison"])
    return case + "　" + "。".join(p.strip().rstrip("。") for p in parts) + "。"


def unsupported_input_claim(description):
    for s in re.split(r"[。！？；\n]", description):
        if re.search(
            r"(?:内屏|外键|内外|触屏).{0,12}(?:固定|一定|必然|恒定|统一).{0,8}(?:帧|毫秒|ms)|(?:同帧|同时).{0,6}(?:必然|必定|一定|肯定).{0,6}(?:两下|两次|双吃)",
            s,
            re.IGNORECASE,
        ) and not re.search(
            "无法|不能|不代表|不要|没有依据|不应|不一定|未证实|不必然", s
        ):
            return True
    return False


def input_warnings(r):
    c = r.get("input_check") or {}
    issue = []
    description = "。".join(
        [r.get(k) or "" for k in ("title", "cause", "why", "hands", "how")]
        + [c.get(k) or "" for k in ("outer", "inner", "comparison")]
    )
    if unsupported_input_claim(description):
        issue.append("录像无法确认固定内外延迟或同帧必定双触发，已隐藏相关断言")
    if not inferred(r):
        if re.search(
            "外蹭内|内蹭外|内外时差|内外双触发|外键.{0,5}蹭到?(?:内屏|同号)|内屏.{0,5}蹭到?外键",
            (r.get("title") or "") + " " + (r.get("cause") or ""),
        ) and not re.search("无法|不能|排除|并非|未证实|不支持", description):
            issue.append("涉及内外输入归因，请用 input_check 分记两处动作及对照")
        return issue
    if r.get("note_type") not in ("TAP", "BREAK"):
        issue.append("内外输入请核对 TAP 或可击打的星头，排除轨道本体及 TOUCH")
    if (
        not (r.get("pattern") or "").strip()
        or not (r.get("hands") or "").strip()
        or any(
            re.search(
                "不明|看不清|不可见|看不到|被挡|遮挡|未拍到|无法辨认|未入镜|看不见|未见|无法分辨",
                x,
            )
            for x in (c["outer"], c["inner"], r.get("hands") or "")
        )
    ):
        issue.append("请补核谱面顺序、两手和内外接触边界，遮挡时保留其他解释")
    if c.get("outer_at") is None or c.get("inner_at") is None:
        issue.append("缺外键或 A 区观察帧，无法区分两路动作")
    if c["case"] == TIMING:
        for channel in ("outer", "inner"):
            if (
                (c.get(channel + "_key") or c["key"]) == c["key"]
                and (c.get(channel + "_at") or 0) > r["b"]
                and (c.get("outer_key") or c["key"]) != (c.get("inner_key") or c["key"])
            ):
                issue.append("目标动作晚于判定，请核对手元同步或对照位置")
        if not c.get("comparison") or re.search(
            "无对照|没有对照|待核实|不明", c["comparison"]
        ):
            issue.append("内外时差缺同机位、同设置的可比动作及判定，单次早晚不足以归因")
        if c["key"] not in (
            c.get("outer_key") or c["key"],
            c.get("inner_key") or c["key"],
        ):
            issue.append("内外对照未包含目标键")
        return issue
    if re.search(
        "主动交替|分别击打|两手各打|两次独立落手|同号换手", description
    ) and not re.search("排除|未见|没有", description):
        issue.append("请区分两次主动落手和一次手势跨到另一侧")
    if c.get("first_key") != c["key"] or any(
        (c.get(k) or c["key"]) != c["key"] for k in ("outer_key", "inner_key")
    ):
        issue.append("两路动作和前后两颗须同号，另查扫到邻键或不同键同押")
    if c.get("first_at") is None or c["first_at"] >= r["b"]:
        issue.append("缺少同号前一颗独立出判，请排除残影或只有一颗音符")
    if c.get("window") != "已入窗":
        issue.append("第二次动作时未确认下一颗已入窗")
    if c.get("cross") != "新跨入":
        issue.append("未见另一侧新跨入，持续覆盖不能证明再次按下")
    t, u = (c.get(k) for k in DIRECTIONS[c["case"]])
    if t is not None and u is not None:
        if t >= u:
            issue.append("内外动作同帧或顺序相反，不能认定跨界方向")
        if u > r["b"] or (c.get("first_at") is not None and t > c["first_at"]):
            issue.append("动作晚于对应出判，请核对机位同步、主动连点和另一只手")
    judge = (r.get("judge") or "").upper()
    if (
        not re.search(r"FAST|早", judge)
        or re.search(r"LATE|晚|MISS|未知|不明|不确定|疑似|可能|待核实|非早", judge)
        or not any(
            re.search(grade, judge) and (r.get(key) or 0) > 0
            for grade, key in (("GOOD|绿", "good"), ("GREAT|粉", "great"))
        )
    ):
        issue.append("目标缺独立早绿或早粉证据，勿从两处接触推算掉分")
    return issue


def input_collision(r, observed):
    """Compare actual decoded PTS, including a repeated frame on a slower hand feed."""
    c = r.get("input_check") or {}
    if c.get("case") not in DIRECTIONS:
        return False
    return any(
        a in observed and b in observed and observed[a] == observed[b]
        for a, b in (("inner_at", "outer_at"), ("first_at", "target"))
    )
