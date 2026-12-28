"""按常规舞萌 DX 结算表核对达成率。所有损失均为百分点。"""

import argparse
import json
import re
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

# https://maimai.sega.jp/news/2019-08-07/
# https://gamerch.com/maimai/533719
WEIGHTS = {"TAP": 1, "TOUCH": 1, "HOLD": 2, "SLIDE": 3}
KEYS = ("great", "good", "miss")
STEP = Fraction(1, 10000)


def ordinary(kind, counts, weight):
    great, good, miss = counts
    return Fraction(WEIGHTS[kind] * (20 * great + 50 * good + 100 * miss), weight)


def break_range(row, weight, regular, shown):
    """返回绝赞损失上下界，以及全体 P 均为同档时的奖励值。"""
    _, perfect, great, good, miss = row
    count = sum(row)
    if not count:
        if shown is not None and not shown <= 100 - regular < shown + STEP:
            raise ValueError("达成率与结算明细不符，请核对无绝赞谱面的计分口径")
        return Fraction(0), Fraction(0), None

    # 先算最小缺口。P 奖励为 75 或 50，GREAT 为 40，GOOD 为 30，MISS 为 0。
    base = Fraction(100 * (great + 3 * good + 5 * miss), weight)
    bonus = Fraction(25 * perfect + 60 * great + 70 * good + 100 * miss, 100 * count)
    best = base + bonus
    p_step = Fraction(1, 4 * count)
    g_step = Fraction(50, weight)
    if shown is None:
        return best, best + perfect * p_step + 3 * great * g_step, None

    # 结算向下截四位。额外损失必须在 (limit - STEP, limit]。
    limit = 101 - regular - best - shown
    first = max(0, (limit - STEP - 3 * great * g_step) // p_step + 1)
    last = min(perfect, limit // p_step)
    matches = []
    awards = {0: 75, perfect: 50} if perfect else {}
    possible = set()
    for low_p in range(first, last + 1):
        extra = low_p * p_step
        # 一颗 GREAT 的基础分是 2000/1500/1250，可再损失 0/2/3 个单位。
        # 多颗相加可取 0 到 3*great 中除 1 之外的所有整数。
        lo = max(0, (limit - STEP - extra) // g_step + 1)
        hi = min(3 * great, (limit - extra) // g_step)
        if lo == 1:
            lo = 2
        if hi == 1:
            hi = 0
        if lo <= hi:
            possible.add(awards.get(low_p))
            matches.extend((best + extra + lo * g_step, best + extra + hi * g_step))
    if not matches:
        raise ValueError("达成率与结算明细不符，请核对五行判定数和显示值")
    award = possible.pop() if len(possible) == 1 else None
    return min(matches), max(matches), award


def score_note(table, weight, achievement):
    regular = sum(ordinary(k, table[k][2:], weight) for k in WEIGHTS)
    # 不把带问号、候选范围或其他指标的文字当成已确认的结算值。
    display = (achievement or "").strip()
    match = re.fullmatch(
        r"(\d{1,3}\.\d{4})\s*[%％]?(?:\s*[（(·]?\s*[SABCD]{1,3}[+＋]?\s*[）)]?)?",
        display if len(display) <= 64 else "",
    )
    shown = Fraction(match[1]) if match else None
    row = table["BREAK"]
    low, high, award = break_range(row, weight, regular, shown)
    text = f"普通音符损失 {float(regular):.4f} 个百分点。"
    if sum(row):
        label = "绝赞奖励" if not any(row[2:]) else "绝赞基础分与奖励合计"
        gap = f"{float(low):.4f}"
        if low != high:
            gap += f"～{float(high):.4f}（细分不明）"
        text += f"{label}损失 {gap} 个百分点。"
    else:
        text += "无绝赞，按 100% 上限计算。"
    if match:
        text += f"按四位截断与结算 {match[1]}% 相符。"
    else:
        text += "未识别到明确的四位达成率，未核对显示值。"
    return text, award


def set_loss(event, expected, source, index):
    loss = event.get("loss")
    if loss is None:
        event["loss"] = float(round(expected, 4))
    elif abs(Fraction(str(loss)) - expected) > STEP:
        raise ValueError(
            f"第 {index} 组手填掉分与 {event['note_type']} 计算值 {float(expected):.4f} 不符"
        )
    if not event.get("loss_source"):
        event["loss_source"] = source


def enrich(data):
    """不写回原始记录。未提供结算表时保留原有工作流。"""
    if not isinstance(data, dict):
        raise ValueError("记录顶层需为对象")  # noqa: TRY004
    table = data.get("breakdown")
    if table is None:
        return data
    if not isinstance(table, dict) or set(table) != set(WEIGHTS) | {"BREAK"}:
        raise ValueError("breakdown 需完整填写 TAP、HOLD、SLIDE、TOUCH、BREAK 五行")
    for kind, row in table.items():
        if (
            not isinstance(row, list)
            or len(row) != 5
            or any(type(n) is not int or not 0 <= n <= 99999 for n in row)
        ):
            raise ValueError(
                f"{kind} 需按 CP/P/GREAT/GOOD/MISS 填写五个 0～99999 的整数"
            )
    weight = sum(sum(table[k]) * w for k, w in WEIGHTS.items()) + 5 * sum(
        table["BREAK"]
    )
    if not weight:
        raise ValueError("结算明细没有音符")

    result = deepcopy(data)
    totals = result.setdefault("totals", {})
    if not isinstance(totals, dict):
        raise ValueError("totals 需为对象")  # noqa: TRY004
    for col, key in enumerate(KEYS, 2):
        count = sum(row[col] for row in table.values())
        if totals.get(key) is not None and (
            type(totals[key]) is not int or totals[key] != count
        ):
            raise ValueError(f"结算 {key} 与明细合计 {count} 不符")
        totals[key] = count

    achievement = result.get("achievement")
    if achievement is not None and not isinstance(achievement, str):
        raise ValueError("achievement 需为结算显示文字")
    result["score_note"], award = score_note(table, weight, achievement)
    fill_events(result.get("events", []), table, weight, totals, award)
    return result


def fill_events(events, table, weight, totals, award):
    if not isinstance(events, list) or not all(isinstance(e, dict) for e in events):
        raise ValueError("events 需为对象数组")
    remaining = {k: row[2:] for k, row in table.items()}
    available = totals.copy()
    remaining_p = table["BREAK"][1]
    for i, event in enumerate(events, 1):
        kind = event.get("note_type")
        if kind is not None and (not isinstance(kind, str) or kind not in table):
            raise ValueError(f"第 {i} 组 note_type 无效，类型不明时请留空")
        break_p = event.get("break_p")
        if break_p is not None:
            if type(break_p) is not int or break_p < 0 or (break_p and kind != "BREAK"):
                raise ValueError(f"第 {i} 组 break_p 需为非负整数，正数仅适用于 BREAK")
            remaining_p -= break_p
            if remaining_p < 0:
                raise ValueError(f"第 {i} 组累计 break_p 超出结算 BREAK PERFECT 数")
        counts = [event.get(k) for k in KEYS]
        for col, (key, n) in enumerate(zip(KEYS, counts)):
            if n is None:
                continue
            if type(n) is not int or n < 0:
                raise ValueError(f"第 {i} 组 {key} 需为非负整数或 null")
            available[key] -= n
            if kind:
                remaining[kind][col] -= n
            if available[key] < 0 or (kind and remaining[kind][col] < 0):
                raise ValueError(
                    f"第 {i} 组累计 {kind or ''} {key} 超出结算，请核对重复计数"
                )
        loss = event.get("loss")
        if loss is not None and (
            type(loss) not in (float, int) or not 0 <= loss <= 101
        ):
            raise ValueError(f"第 {i} 组 loss 需为 0 至 101 之间的数或 null")
        if kind in WEIGHTS and None not in counts:
            source = f"{kind} 权重 {WEIGHTS[kind]}，全谱权重 {weight}"
            set_loss(event, ordinary(kind, counts, weight), source, i)
        elif break_p and counts == [0, 0, 0]:
            if award is None:
                event.setdefault("loss", None)
                continue
            total = sum(table["BREAK"])
            source = f"结算推得绝赞 P 均获 {award}% 奖励，全谱 {total} 颗绝赞"
            set_loss(event, Fraction((100 - award) * break_p, 100 * total), source, i)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    args = parser.parse_args()
    try:
        ledger = enrich(json.loads(args.ledger.read_text(encoding="utf-8-sig")))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if ledger.get("breakdown") is None:
        print("未提供结算明细，未计算掉分。")
    else:
        print(ledger["score_note"])
        print("　".join(f"{k.upper()} {ledger['totals'][k]}" for k in KEYS))
        for index, event in enumerate(ledger.get("events", []), 1):
            value = event.get("loss")
            label = "待核实" if value is None else f"{value:.4f} 个百分点"
            print(f"第 {index} 组　{label}")
