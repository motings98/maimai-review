"""舞萌 DX 滑轨判定段参考和记录检查。这里不从视频猜测传感器状态。"""

import argparse
import math
import re

from contacts import check_input, input_cues, input_warnings
from routes import route_note
from tail import check_tail, tail_cues, tail_warnings


def check_mechanics(r, start, end):
    route_note(r)
    check_tail(r, start, end)
    check_input(r, start, end)
    for k in ("pattern", "player_note"):
        if r.get(k) is not None and not isinstance(r[k], str):
            raise ValueError(f"{k} 要用文字记录")
    cues = r.get("checkpoints", [])
    if not isinstance(cues, list) or len(cues) > 6:
        raise ValueError("checkpoints 要用数组，最多 6 个时刻")
    prev = -1
    for cue in cues:
        if not isinstance(cue, list) or len(cue) != 2:
            raise ValueError("每个检查点要写 [原片秒数, 短标签]")
        t, label = cue
        if (
            type(t) not in (int, float)
            or not math.isfinite(t)
            or not (start <= t < end and t > prev)
        ):
            raise ValueError(
                "检查点须递增并落在回放窗口内。请核对 before、after 和机位偏移"
            )
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 24:
            raise ValueError("检查点标签用 1 到 24 个字")
        prev = t


def resolve_cues(r, times, fps):
    def frame(t):
        i = min(range(len(times)), key=lambda k: abs(times[k] - t))
        if abs(times[i] - t) > max(0.022, 0.8 / fps):
            raise ValueError("检查点缺帧，请使用 index.tsv 的实际秒数")
        return i

    labels = {}
    for t, label in r.get("checkpoints", []):
        i = frame(t)
        if i in labels:
            raise ValueError("检查点落在同一帧，请使用 index.tsv 的实际秒数")
        labels[i] = [label.strip()]
    for t, label in tail_cues(r) + input_cues(r):
        group = labels.setdefault(frame(t), [])
        if label not in group:
            group.append(label)
    return [[i, " · ".join(group)] for i, group in sorted(labels.items())]


def mechanics_warnings(r):
    """Conservative reminders for review, never an automatic diagnosis."""
    evidence = r.get("pattern") or ""
    observations = " ".join(
        (r.get(k) or "") for k in ("title", "why", "hands", "cause", "judge")
    )
    text = observations + " " + (r.get("how") or "")
    issue = tail_warnings(r) + input_warnings(r)
    claims = re.sub(
        r"(?:非|不是|并非|不按|不要当|不能当|排除|不能据此判断|不能判定为)(?:作|成)?(?:双押|同押|同拍|EACH)",
        "",
        text,
        flags=re.IGNORECASE,
    )
    if re.search("双押|同押|同拍|EACH", claims, re.IGNORECASE):
        if not re.search(
            "同径|半径|等径|同圈|同一圈|同步扩张|重合|同期|谱面文件|谱面时刻|同时到线|同一时刻到线",
            evidence,
        ):
            issue.append("双押缺少到线前的同圈证据，请查音符半径、EACH 样式或谱面时刻")
        elif re.search(
            "半径不同|不同半径|不重合|不同圈|先后到线|分开到线|错开到线", evidence
        ):
            issue.append("双押与谱面先后顺序矛盾，请区分谱面时序与出字时序")
    if re.search("蹭|误触|串键|撞尾", observations) and not (
        r.get("player_note")
        or (r.get("hands") and (r.get("check_zone") or r.get("input_check")))
        or (
            r.get("hands")
            and re.search(r"[ABDE][1-8]|[1-8] 号|外键|内屏", text + " " + evidence)
        )
    ):
        issue.append("请注明误触的输入位置、被触发的音符及手部证据")
    claim = re.sub(
        r"(?:没有证据|无法确认|不能确认|不能断定|不能说明|不代表|不能证明|不能据此认定)[^。，、]{0,14}(?:跳区|漏区)",
        "",
        text,
    )
    if re.search("跳区|漏区", claim) and not re.search(
        "推进|消失|消除|残留|停滞|留尾|停住|未消|尾判",
        evidence + " " + (r.get("why") or ""),
    ):
        issue.append("跳区或漏区缺少轨道推进证据，请对照消除前沿和尾判")
    if (
        (r.get("good") or r.get("great"))
        and re.search("星头|滑条|交叉|滑轨|轨道", text)
        and not (evidence or r.get("slide"))
    ):
        issue.append(
            "滑动附近的掉判应先复原路径，检查是否蹭到邻区、同位再触或星头与轨道混淆"
        )
    return issue


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("line", help="滑轨记号，如 3-6、1V75、1w5")
    parser.add_argument("zone", nargs="?", help="想对照的触区，如 A4")
    args = parser.parse_args()
    try:
        print(route_note({"slide": args.line, "check_zone": args.zone}))
    except ValueError as exc:
        parser.error(str(exc))
