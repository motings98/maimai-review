"""对照一条滑轨的末段和另一颗 TAP。只复核记录，不从判定反推触点或计分。"""

import math
import re

from routes import paths

OVERRUN = "收尾过冲"
SHORT = "防蹭留尾"
UNKNOWN = "待核实"
TIMES = {"track_at": "轨道末段", "motion_at": "收尾动作", "tap_at": "邻键判定"}


def check_tail(r, start, end):
    tc = r.get("tail_check")
    if tc is None:
        return
    if not isinstance(tc, dict) or tc.get("case") not in (OVERRUN, SHORT, UNKNOWN):
        raise ValueError("tail_check.case 填收尾过冲、防蹭留尾或待核实")
    if tc.get("track_state") not in (
        None,
        "消尽",
        "末段未消",
        "后来补完",
        "前段停滞",
        UNKNOWN,
    ):
        raise ValueError("track_state 填消尽、末段未消、后来补完、前段停滞或待核实")
    for name in ("slide_result", "tap_result"):
        grade = tc.get(name)
        if grade is not None and (
            not isinstance(grade, str) or not 1 <= len(grade.strip()) <= 24
        ):
            raise ValueError(f"tail_check.{name} 用简短的判定文字或 null")
    for name in TIMES:
        t = tc.get(name)
        if t is not None and (
            type(t) not in (int, float) or not math.isfinite(t) or not start <= t < end
        ):
            raise ValueError(f"tail_check.{name} 须为回放窗口内的原片秒数或 null")


def tail_points(r):
    tc = r.get("tail_check") or {}
    return sorted((tc[k], k) for k in TIMES if tc.get(k) is not None)


def tail_cues(r):
    return [[t, TIMES[k]] for t, k in tail_points(r)]


def endings(r):
    return [lane[-1] for lane in paths(r["slide"])] if r.get("slide") else []


def _grade(text):
    # 只接受单一明确的判定。不能把“早晚未知”中的“早”算作 FAST。
    grade = re.sub(r"\s+", "", text or "").upper()
    grade = grade.translate(
        str.maketrans({"早": "FAST", "晚": "LATE", "绿": "GOOD", "粉": "GREAT"})
    )
    if re.fullmatch(
        r"CP|CRITICALPERFECT|MISS|(?:FAST|LATE)?(?:GOOD|GREAT|PERFECT)", grade
    ):
        return grade
    return ""


def tail_warnings(r):
    tc = r.get("tail_check")
    if not tc:
        claim = (r.get("title") or "") + " " + (r.get("cause") or "")
        if (
            re.search(r"收尾过冲|[划滑]过头|防蹭.{0,10}留尾", claim)
            and re.search(
                r"TAP|邻键|单点|蹭绿", claim + (r.get("pattern") or ""), re.IGNORECASE
            )
            and not re.search("排除|并非|不是|未发现", claim)
        ):
            return ["涉及星星收尾与邻键，请用 tail_check 记录两个判定和关键帧"]
        return []
    case = tc["case"]
    if case == UNKNOWN:
        return ["收尾原因未定，请分别核对轨道、手势和邻键"]
    issue = []
    zone = r.get("check_zone") or ""
    ends = endings(r)
    if len(ends) > 1:
        issue.append("扇形须分三路核对末段，不能按单轨归因")
    elif not ends or not zone.startswith("A"):
        issue.append("请核对轨道终点及邻键对应的 A 区")
    elif zone == ends[0]:
        issue.append("对照区与终点相同，先查同位撞尾和再次输入")
    elif (int(zone[1]) - int(ends[0][1])) % 8 not in (1, 7):
        issue.append("对照区与终点不相邻，请复核扫过的区域及先后手")
    hands = (r.get("hands") or "").strip()
    if (
        not (r.get("pattern") or "").strip()
        or not hands
        or re.search(
            "待核实|不明|看不清|未拍到|看不到|未见手|不可见|被挡住|完全遮挡|无法辨认",
            hands,
        )
    ):
        issue.append("请补核邻键到线顺序和连续手势")
    track, motion, tap = tc.get("track_at"), tc.get("motion_at"), tc.get("tap_at")
    if None in (track, motion, tap):
        issue.append("收尾时刻不全，请查轨道末段、收尾动作和邻键判定")
    if track is not None and motion is not None:
        if track == motion:
            issue.append("末段与动作同帧，先后不明")
        elif case == OVERRUN and motion < track:
            issue.append("先扫入后消轨，请查途中蹭键或画面延迟")
        elif case == SHORT and motion > track:
            issue.append("请查收手后仍残留的末段，排除正常推进")
    slide, hit = _grade(tc.get("slide_result")), _grade(tc.get("tap_result"))
    if not slide or not hit:
        issue.append("请分别核对 SLIDE 尾判和邻键 TAP 判定")
    if case == OVERRUN:
        if tc.get("track_state") != "消尽" or "MISS" in slide:
            issue.append("未确认已完成末段，请查途中蹭键或漏区")
        if motion is not None and tap is not None:
            if tap < motion:
                issue.append("邻键先出判，请查另一只手或外键输入")
            elif tap == motion:
                issue.append("扫入与邻键判定同帧，无法排除另一只手或外键输入")
        if hit not in ("FASTGOOD", "FASTGREAT"):
            issue.append("邻键缺少早判掉分证据，不能据此认定蹭早")
        if r.get("note_type") not in ("TAP", "BREAK"):
            issue.append("请核对过冲影响的是否为下一颗 TAP")
    else:
        if tc.get("track_state") != "末段未消":
            issue.append("未确认末段持续未消，请排除已补完或前段停滞")
        if motion is not None and tap is not None and tap <= motion:
            issue.append("邻键已在收手前或同帧出判，请复核改线起点和避让目标")
        if slide == "MISS":
            issue.append("尾判为 MISS，请往前核对是否还漏了其他判定段")
        elif slide not in ("GOOD", "LATEGOOD"):
            issue.append("尾判不支持未完成的留尾，请查是否及时补到或另有掉判")
        if r.get("note_type") not in ("SLIDE", "BREAK"):
            issue.append("请核对留尾影响的是否为 SLIDE 本体")
    affected = hit if case == OVERRUN else slide
    for grade, count in (("GOOD", "good"), ("GREAT", "great")):
        if affected.endswith(grade) and r.get(count) == 0:
            issue.append("目标音符判定与本组计数不符，请查掉分归属")
    return issue


def tail_note(r):
    tc = r.get("tail_check")
    if not tc:
        return ""
    case = tc["case"]
    if case != UNKNOWN:
        case += "（待核实）" if r.get("confidence") == UNKNOWN else "（推断）"
    end = "、".join(endings(r)) or "位置未定"
    zone = r.get("check_zone")
    target = f"{zone} 对应的 TAP" if zone and zone.startswith("A") else "邻键 TAP"
    return (
        f"{case}　终点 {end}，{tc.get('track_state') or UNKNOWN}。"
        f"SLIDE {tc.get('slide_result') or UNKNOWN}，{target} {tc.get('tap_result') or UNKNOWN}。"
    )
