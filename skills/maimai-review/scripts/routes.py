"""Simai 单轨记号 → 顺序判定段。每一行独立推进，斜杠表示同一段内的备选区。

路径按公开的 TRG 触区图、玩家资料与 MaiMuriDX 对照整理，来源和局限见
references/mechanics.md。仅还原名义路径，不能据此认定实际触输入。
"""

import re

CENTER = "C1/C2"
TOKEN = re.compile(r"(V[1-8]|pp|qq|[-^<>vpqszw])([1-8])")


def _read(s):
    if not isinstance(s, str) or len(s) > 96 or len(s) < 3 or s[0] not in "12345678":
        raise ValueError("slide 需为单轨记号，如 3-6、2V84、1w5")
    items = []
    i = 1
    while i < len(s):
        m = TOKEN.match(s, i)
        if not m:
            raise ValueError("请去除时值并分别记录多条滑轨，勿猜测形状")
        items.append((int(s[i - 1]), m[1], int(m[2])))
        i = m.end()
    if len(items) > 1 and any(op == "w" for _, op, _ in items):
        raise ValueError("扇形请单独检查三路")
    return items


def _single(start, op, end):
    offset = (end - start) % 8
    span = min(offset, 8 - offset)
    direction = 1 if offset <= 4 else -1

    def key(i):
        return (start - 1 + i) % 8 + 1

    def a(i):
        return f"A{key(i)}"

    def b(i):
        return f"B{key(i)}"

    def ab(i):
        return f"{a(i)}/{b(i)}"

    first, last = a(0), a(offset)
    if op == "-":
        if span == 2:
            return [[first, ab(direction), last]]
        if span == 3:
            return [[first, b(direction), b(2 * direction), last]]
        if span == 4:
            return [[first, b(0), CENTER, b(4), last]]
    elif op == "v" and 0 < span < 4:
        return [[first, b(0), CENTER, b(offset), last]]
    elif op in {"^", "<", ">"}:
        if op == "^":
            if span in (0, 4):
                raise ValueError("整圈或半圆请明确方向，用 < 或 >")
        else:
            top = start in (1, 2, 7, 8)
            direction = 1 if (op == ">") == top else -1
        hops = (offset * direction) % 8 or 8
        return [[a(i * direction) for i in range(hops + 1)]]
    elif op in {"p", "q"}:
        side = 1 if op == "q" else -1
        hops = offset * side % 8
        if hops < 4:
            hops += 8
        return [[first, *[b(i * side) for i in range(1, hops)], last]]
    elif op in {"pp", "qq"}:
        side = 1 if op == "pp" else -1
        dest = offset * side % 8
        seq = [first, b(0), CENTER, b(3 * side), a(2 * side)]
        if dest != 2:
            seq.append(a(side))
        if dest in (0, 1, 2):
            return [seq + ([last] if dest == 0 else [])]
        if dest == 7:
            return [[*seq, ab(0), last]]
        seq.append(b(0))
        if dest in (3, 4):
            seq.extend((CENTER, b(offset)))
        elif dest == 5:
            seq.extend((b(-side) + "/" + CENTER, b(-2 * side) + "/" + b(-3 * side)))
        elif dest == 6:
            seq.append(b(-side))
        return [[*seq, last]]
    elif op in {"s", "z"} and span == 4:
        side = -1 if op == "s" else 1
        return [[first, b(side), b(2 * side), CENTER, b(-2 * side), b(-3 * side), last]]
    elif op.startswith("V"):
        corner = int(op[1])
        if (span and corner == key(-2 * direction)) or (span == 4 and corner == key(2)):
            # Reflection is two chords with one shared turning segment.
            head = _single(start, "-", corner)[0]
            tail = _single(corner, "-", end)[0]
            return [[*head, *tail[1:]]]
    elif op == "w" and span == 4:
        return [
            [first, b(-1), b(-2), a(-3) + f"/D{key(-3)}"],
            [first, b(0), CENTER, b(4) + "/" + last],
            [first, b(1), b(2), a(3) + f"/D{key(4)}"],
        ]
    raise ValueError(f"{start}{op}{end} 的形状和起止位置不符，请回看谱面")


def paths(notation):
    items = _read(notation)
    lanes = _single(*items[0])
    for item in items[1:]:
        lane = _single(*item)[0]
        lanes[0].extend(lane[1:])
    return lanes


def protected(notation):
    """One-based segment indices for a standalone shape. Avoid extrapolating V rules to chains."""
    lanes = paths(notation)
    items = _read(notation)
    if len(lanes) > 1:
        return []
    start, op, end = items[0]
    if len(items) == 1 and op.startswith("V"):
        return [2, 4] if (end - start) % 8 == 4 else [2]
    n = len(lanes[0])
    return [n - 1] if n <= 3 else []


def route_note(r):
    slide = r.get("slide")
    probe = r.get("check_zone")
    if probe is not None and (
        not isinstance(probe, str) or not re.fullmatch(r"(?:[ABDE][1-8]|C[12]?)", probe)
    ):
        raise ValueError("check_zone 应为实际区域，如 A3、B4、C1。未定位时省略")
    if slide is None:
        if probe is not None:
            raise ValueError("check_zone 供路径对照，需同时填写 slide")
        return ""
    lanes = paths(slide)
    seq = " ｜ ".join(" → ".join(row) for row in lanes)
    text = slide + "　" + seq + "。"
    guard = protected(slide)
    if guard:
        text += "第 " + "、".join(map(str, guard)) + " 段不能整段跳过。"
    if len(lanes) > 1:
        text += "三路分别检查。"
    if len(_read(slide)) > 1:
        text += "连锁共用衔接点，按整条队列复查。"
    if probe:
        zone = "C1" if probe == "C" else probe
        direct = any(zone in part.split("/") for row in lanes for part in row)
        text += probe + (
            " 属于该轨道的判定段。" if direct else " 在该轨道的判定段之外。"
        )
    return text
