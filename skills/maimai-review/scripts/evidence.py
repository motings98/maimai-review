"""Compose the same two camera panels for review sheets, video and paused frames."""

import math
import re
from bisect import bisect_left
from pathlib import Path

from contacts import (
    inferred,
    input_collision,
    input_cues,
    input_points,
    unsupported_input_claim,
)
from frames import clock, cropped_size
from mechanics import mechanics_warnings
from PIL import Image, ImageDraw, ImageFont, ImageOps
from tail import tail_cues, tail_points


def dual(data):
    return data.get("hand_crop") is not None


def check_views(data, size):
    if any(k in obj for obj in (data, *data["events"]) for k in ("crop_a", "crop_b")):
        raise ValueError(
            "旧版私有 crop_a/b 会导致切换视角。请改用 hand_crop（手元）和 crop（谱面），重新检查圈心。"
        )
    offset = data.get("hand_offset")
    if offset is not None and (
        type(offset) not in (int, float) or not math.isfinite(offset) or abs(offset) > 5
    ):
        raise ValueError("hand_offset 需为 ±5 秒内的数字，未知用 null")
    if not dual(data):
        if offset is not None or any(
            r.get("hand_mark_a") or r.get("hand_mark_b") for r in data["events"]
        ):
            raise ValueError("手元偏移或手元圈注需要 hand_crop")
        return ""
    hand = data["hand_crop"]
    if (
        min(cropped_size(size, hand)) < 32
        or not data.get("crop")
        or data["crop"] == hand
    ):
        raise ValueError("双画面请分别设置有效的手元 hand_crop 和游戏 crop")
    if offset is None:
        msg = data.get("sync_evidence")
        return "双画面按原片同帧展示。" + (
            msg.strip()
            if isinstance(msg, str) and msg.strip()
            else "两路延迟未校准，不能据此判定手的早晚。"
        )
    note = data.get("sync_evidence")
    if not isinstance(note, str) or not note.strip():
        raise ValueError(
            "手元对齐请写明 sync_evidence（至少两处共同标志），未校准则 hand_offset 用 null"
        )
    return f"手元取帧时间 = 游戏时间 {offset:+.3f} 秒。" + note.strip()


def nearest(times, t):
    i = bisect_left(times, t)
    return (
        min(max(0, i - 1), len(times) - 1)
        if i == len(times) or (i and t - times[i - 1] <= times[i] - t)
        else i
    )


def mark(im, point):
    if point:
        im = im.copy()
        d = ImageDraw.Draw(im)
        x, y, r = point
        x *= im.width
        y *= im.height
        r *= min(im.size)
        for color, width in (("#12273b", 0.016), ("#64ffea", 0.009)):
            w = max(2, round(width * min(im.size)))
            u = r + w / 2
            d.ellipse((x - u, y - u, x + u, y + u), outline=color, width=w)
    return im


def joined(game, hand, side, point=None, hand_point=None):
    game = mark(game, point)
    if hand is None:
        return game
    tile = Image.new("RGB", (side * 2, side), "#0b1828")
    for k, im in enumerate((mark(hand, hand_point), game)):
        panel = ImageOps.contain(im, (side, side), Image.Resampling.LANCZOS)
        tile.paste(
            panel, (k * side + (side - panel.width) // 2, (side - panel.height) // 2)
        )
    return tile


def views(m, d, start, end, limit):
    """Yield game PTS, composite-ready images and the actual hand PTS. No client-side clock drift."""
    side = (limit // 3) * 2 if dual(d) else limit
    parts = 2 if dual(d) else 1
    times = []
    games = []
    for t, im in m.read(start, end, d.get("crop"), max_side=side):
        if (len(times) + 1) * (
            side**2 if dual(d) else im.width * im.height
        ) * parts > 185_000_000:
            raise ValueError("取帧窗口太大，请缩短时间段或减小 --size")
        times.append(t)
        games.append(im)
    if len(times) < 2:
        raise ValueError("片段缺少可比较的连续帧")
    if not dual(d):
        for i, t in enumerate(times):
            yield t, games[i], None, None, side
            games[i] = None
        return
    shift = d.get("hand_offset") or 0
    # Never repeat an unrelated frame across an edit, start, end or decoding gap.
    if times[0] + shift < -0.00001 or times[-1] + shift >= m.duration:
        raise ValueError("手元对齐超出片源，缩短 before/after 或修正 hand_offset")
    tol = max(0.022, 1.1 / m.fps)
    it = m.read(
        max(0, times[0] + shift - tol),
        min(m.duration, times[-1] + shift + tol),
        d["hand_crop"],
        max_side=side,
    )
    current = next(it, None)
    following = next(it, None)
    for i, t in enumerate(times):
        target = t + shift
        while following and abs(following[0] - target) < abs(current[0] - target):
            current, following = following, next(it, None)
        if not current or abs(current[0] - target) > tol:
            raise ValueError(f"{clock(t)} 附近缺少可对齐的手元帧")
        yield t, games[i], current[1], current[0], side
        games[i] = None


def audit(data, rows, indices=None):
    notes = []
    indexed = (
        list(enumerate(rows, 1))
        if indices is None
        else list(zip(indices, rows, strict=True))
    )

    def flag(matches, msg):
        ids = [str(i) for i, r in indexed if matches(r)]
        if ids:
            notes.append("第 " + "、".join(ids) + " 组" + msg)

    flag(
        lambda r: (r.get("miss") or 0) > 0 and r["b"] - r["a"] < 0.10,
        "的 A、B 不足 0.10 秒，请往前核对到线时刻。",
    )
    flag(
        lambda r: (
            sum(r.get(k) or 0 for k in ("great", "good", "miss")) > 1
            and r["b"] - r["a"] < 0.1
        ),
        "的多次判定集中在短窗口，检查是否漏掉首颗或重复计数。",
    )
    flag(
        lambda r: (
            r.get("loss") is not None and not (r.get("loss_source") or "").strip()
        ),
        "未提供掉分依据，数值不展示。",
    )

    if dual(data) and not any((r.get("hands") or "").strip() for r in rows) and rows:
        notes.append("未记录可复查的手元动作，仅依据谱面判定。")

    for i, r in indexed:
        problems = mechanics_warnings(r)
        if r.get("tail_check") and dual(data) and data.get("hand_offset") is None:
            problems.append("手元与谱面延迟未校准，收尾动作先后待核实")
        if inferred(r) and dual(data) and data.get("hand_offset") is None:
            problems.append("两路延迟未校准，内外动作与判定的对应关系待核实")
        if problems:
            r["confidence"] = "待核实"
            notes.append(f"第 {i} 组" + "。".join(problems) + "。")

    # A camera cannot measure switch pressure. Flag common overclaims, not negated observations.
    pressure = re.compile(
        r"没[有]?压满|未压满|触键偏浅|按压力度不足|没打实|力度不够|按得不够重|用力拍|掌根压满"
    )
    qualifier = re.compile(r"无法|不能|看不出|不确定|未能|难以|不要|不建议|不必")

    def flagged(sentence):
        return pressure.search(sentence) and not qualifier.search(sentence)

    def sentences(text):
        return re.split(r"(?<=[。！？；\n])", text or "")

    def observations(r):
        yield r, ("title", "why", "hands", "cause", "how")
        if r.get("input_check"):
            yield r["input_check"], ("inner", "outer", "comparison")

    flag(
        lambda r: any(
            flagged(s)
            for obj, fields in observations(r)
            for k in fields
            for s in sentences(obj.get(k))
        ),
        "含无法通过画面确认的力度描述，相关说法已隐藏并标记待核实。",
    )
    for r in rows:
        # Basic and expanded reports can refer to the same original observations.
        if r.get("input_check"):
            r["input_check"] = r["input_check"].copy()
        for obj, fields in observations(r):
            for field in fields:
                parts = sentences(obj.get(field))
                kept = [
                    s
                    for s in parts
                    if not flagged(s) and not unsupported_input_claim(s)
                ]
                if len(kept) < len(parts):
                    r["confidence"] = "待核实"
                    fallback = (
                        "输入待核实"
                        if field == "title"
                        else (
                            "画面无法确认按压力度，请复查到线前后的动作。"
                            if any(flagged(s) for s in parts)
                            else "请对照内外动作与独立出判。"
                        )
                    )
                    obj[field] = "".join(kept).strip() or fallback
        if not (r.get("loss_source") or "").strip():
            r["loss"] = None
        if (r.get("cause") or r.get("tail_check") or inferred(r)) and r[
            "confidence"
        ] == "画面可见":
            r["confidence"] = "推断"
    return notes


def proofs(m, d, rows, folder):
    """Four context frames plus chronological strips for tail and TAP observations."""
    font = ImageFont.load_default(size=17)
    for j, r in enumerate(rows, 1):
        a, b = r["a"], r["b"]
        shift = d.get("hand_offset") or 0
        cues = r.get("checkpoints", []) + tail_cues(r) + input_cues(r)
        pre = min((t for t, _ in cues if t < a), default=a - 0.28)
        post = max((t for t, _ in cues if t > b), default=b + 0.18)
        start = max(0, -shift, pre - 0.05)
        end = min(m.duration, m.duration - shift, post + 0.07)
        tail = tail_points(r)
        contacts = input_points(r)
        points = tail + contacts
        targets = [max(start, pre), a, b, min(end, post)] + [t for t, _ in points]
        picks = [None] * len(targets)
        for t, g, h, ht, side in views(m, d, start, end, 540):
            for k, ts in enumerate(targets):
                if picks[k] is None or abs(t - ts) < abs(picks[k][0] - ts):
                    picks[k] = (t, g, h, ht, side)
        if picks[1][0] >= picks[2][0]:
            raise ValueError(f"第 {j} 组 A/B 指向同帧")
        w = 720 if dual(d) else 450
        sheet = Image.new("RGB", (w * 2, 806), "#10263b")
        strips = [
            Image.new("RGB", (w, 403 * len(part)), "#10263b") if part else None
            for part in (tail, contacts)
        ]
        for k, (t, g, h, ht, side) in enumerate(picks):
            if k < 4:
                canvas = sheet
                key = ("pre", "a", "b", "post")[k]
                x, y = (k % 2) * w, (k // 2) * 403
            else:
                part = int(k - 4 >= len(tail))
                canvas = strips[part]
                key = points[k - 4][1].removesuffix("_at")
                x, y = 0, (k - 4 - part * len(tail)) * 403
            tile = (
                joined(g, h, side, r.get("mark_" + key), r.get("hand_mark_" + key))
                if k < 4
                else joined(g, h, side)
            )
            tile = ImageOps.contain(tile, (w - 4, 360), Image.Resampling.LANCZOS)
            dr = ImageDraw.Draw(canvas)
            canvas.paste(
                tile, (x + (w - tile.width) // 2, y + (360 - tile.height) // 2)
            )
            tag = (
                f"{key.upper()}  "
                + (f"HAND {clock(ht)}    GAME " if ht is not None else "")
                + clock(t)
            )
            dr.text((x + 9, y + 368), tag, font=font, fill="#89f5df")
        sheet.save(Path(folder) / f"{j:03}.jpg", quality=95, subsampling=0)
        strip, contact_strip = strips
        if strip is not None:
            observed = {
                key: pick[0]
                for (_, key), pick in zip(tail, picks[4 : 4 + len(tail)], strict=True)
            }
            if (
                "motion_at" in observed
                and list(observed.values()).count(observed["motion_at"]) > 1
            ):
                r["confidence"] = "待核实"
                print(f"复核提示 第 {j} 组收尾动作与对照时刻落在同一原帧，先后不明。")
            strip.save(Path(folder) / f"{j:03}-tail.jpg", quality=95, subsampling=0)
        if contact_strip is not None:
            observed = {
                key: ht if key in ("inner_at", "outer_at") and ht is not None else t
                for (_, key), (t, _, _, ht, _) in zip(
                    contacts, picks[4 + len(tail) :], strict=True
                )
            }
            if input_collision(r, observed):
                r["confidence"] = "待核实"
                print(f"复核提示 第 {j} 组内外动作或前后出判落在同一原帧，先后不明。")
            contact_strip.save(
                Path(folder) / f"{j:03}-input.jpg", quality=95, subsampling=0
            )
