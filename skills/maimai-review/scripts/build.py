"""Render a reviewed event ledger and its source into a silent offline player and A4 report."""

import argparse
import base64
import json
import math
import shutil
import sys
import tempfile
from fractions import Fraction
from io import BytesIO
from pathlib import Path

import av
from contacts import input_collision, input_note, input_points
from evidence import audit, check_views, dual, joined, nearest, proofs, views
from frames import Movie, clock, cropped_size
from mechanics import check_mechanics, resolve_cues
from routes import paths, route_note
from scoring import enrich
from tail import tail_note

ASSETS = Path(__file__).resolve().parent.parent / "assets"
KEYS = ("great", "good", "miss")
NAMES = ("粉", "绿", "MISS")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def numeric(n):
    return type(n) in (int, float) and math.isfinite(n)


def line(d, name, required=False):
    v = d.get(name, "")
    require(isinstance(v, str) and (not required or v.strip()), f"{name} 需要文字")
    return v.strip()


def check_counts(d):
    require(isinstance(d, dict), "totals 必须是对象")
    for k in KEYS:
        if d.get(k) is not None:
            require(type(d[k]) is int and d[k] >= 0, k + " 必须是非负整数或 null")


def reconcile(data, rows, include_break_p=True):
    totals = data.get("totals", {})
    check_counts(totals)
    notes = []
    compare = any(totals.get(k) is not None for k in KEYS)
    warnings = []
    for k, n in zip(KEYS, NAMES):
        goal = totals.get(k)
        known = sum(r.get(k) or 0 for r in rows)
        complete = all(r.get(k) is not None for r in rows)
        v = (
            ("≥" if not complete and known else "") + str(known)
            if complete or known
            else "?"
        )
        label = n + " " + v
        if compare:
            label += "/" + (str(goal) if goal is not None else "?")
        notes.append(label)
        if goal is not None and known > goal:
            warnings.append("超出结算")
        elif goal is not None and complete and known != goal:
            warnings.append("数量未对齐")
        elif goal is None or not complete:
            warnings.append("未完全核实")
    bp = (
        data.get("breakdown", {}).get("BREAK", [0, 0])[1]
        if data.get("breakdown")
        else None
    )
    count = sum(r.get("break_p") or 0 for r in rows)
    if not include_break_p:
        bp, count = None, 0
    if not compare:
        text = (
            "片段内已定位　" + "　".join(notes) + "。"
            if rows
            else "尚未定位到可列出的片段。"
        )
        if count:
            text += f"另计绝赞小 P {count} 颗。"
        return text + "缺少整局计数，仅统计已复核的片段。"
    if bp is not None and bp != count:
        warnings.append("绝赞小 P 数量未对齐")
    suffix = "、".join(dict.fromkeys(warnings)) if warnings else "数量相符"
    if any(r["confidence"] != "画面可见" for r in rows):
        suffix += "，含推断或待核实项"
    if not rows:
        suffix = "未定位到可列出的片段，" + suffix
    text = "已定位 / 结算　" + "　".join(notes) + "。" + suffix + "。"
    if bp or count:
        text += f" 另计绝赞小 P {count}/{bp if bp is not None else '?'}。"
    return text


def optional_p(row):
    """Only a standalone BREAK PERFECT may disappear. Never drop a GREAT, GOOD or MISS."""
    return bool(row.get("break_p")) and not any(row.get(k) for k in KEYS)


def paper_view(out, show):
    rows = out["events"]
    if show or not out.get("has_break_p"):
        return {**out, "expanded": show and out.get("has_break_p", False)}
    return {
        **out,
        **out["basic"],
        "expanded": False,
        "events": [row for row in rows if not row.get("optional_p")],
    }


def validate(data, m):
    require(isinstance(data, dict), "顶层需为对象")
    size = cropped_size(m.size, data.get("crop"))
    require(min(size) >= 32, "检查裁切尺寸")
    require(isinstance(data.get("events"), list), "events 必须是数组")
    require(all(isinstance(r, dict) for r in data["events"]), "每组需为对象")
    check_counts(data.get("totals", {}))
    check_views(data, m.size)
    rows = sorted(data["events"], key=lambda e: e["a"])
    require(
        isinstance(data.get("practice", []), list)
        and all(isinstance(s, str) for s in data.get("practice", [])),
        "practice 需为字符串数组",
    )
    shift = data.get("hand_offset") or 0
    for k in ("before", "after"):
        pad = data.get(k, 0.7)
        require(numeric(pad) and 0.1 <= pad <= 4, k + " 应为 0.1 至 4 秒")
    prev = -1
    seen_types = set()
    for j, r in enumerate(rows, 1):
        tag = f"第 {j} 组"
        check_counts(r)
        for k in ("title", "judge", "why", "how", "confidence"):
            line(r, k, True)
        require(
            r["confidence"] in ("画面可见", "推断", "待核实"), tag + " 检查 confidence"
        )
        for name in ("hands", "cause", "loss_source", "note_type"):
            if r.get(name) is not None:
                line(r, name)
        if r.get("break_p") is not None:
            require(
                type(r["break_p"]) is int and r["break_p"] >= 0,
                tag + " break_p 需要非负整数",
            )
        if r.get("break_p"):
            require(
                r.get("note_type") in (None, "BREAK"),
                tag + " 只有 BREAK 普通 PERFECT 计绝赞小 P",
            )
        a, b = r["a"], r["b"]
        require(
            numeric(a) and numeric(b) and 0 <= a < b < m.duration and b - a <= 12,
            tag + " 需要两个递增的秒数，间隔最多 12 秒",
        )
        require(
            0 <= a + shift < b + shift < m.duration, tag + " 手元对齐后关键帧超出片源"
        )
        if a != prev:
            seen_types.clear()
        require(
            optional_p(r) not in seen_types,
            tag + " A 时间相同的同类判定请合并，避免重复统计",
        )
        seen_types.add(optional_p(r))
        prev = a
        try:
            check_mechanics(
                r,
                max(0, -shift, a - data.get("before", 0.7)),
                min(m.duration, m.duration - shift, b + data.get("after", 0.7)),
            )
        except ValueError as exc:
            raise ValueError(f"{tag} {exc}") from exc
        if r.get("loss") is not None:
            require(
                numeric(r["loss"]) and 0 <= r["loss"] <= 101,
                tag + " 掉分应为正值、0 或 null",
            )
        for k in ("mark_a", "mark_b", "hand_mark_a", "hand_mark_b"):
            point = r.get(k)
            if point is not None:
                require(
                    isinstance(point, list)
                    and len(point) == 3
                    and all(numeric(q) for q in point)
                    and 0 <= point[0] <= 1
                    and 0 <= point[1] <= 1
                    and 0 < point[2] <= 0.5,
                    tag + " " + k + " 应为 [相对横坐标,相对纵坐标,相对短边半径]",
                )
    if data.get("result_time") is not None:
        require(
            numeric(data["result_time"]) and 0 <= data["result_time"] < m.duration,
            "结算时间越界",
        )
        cropped_size(m.size, data.get("result_crop", data.get("crop")))
    return rows


def uri(payload, mime):
    return "data:" + mime + ";base64," + base64.b64encode(payload).decode("ascii")


def jpeg(im):
    b = BytesIO()
    im.save(b, "JPEG", quality=93, subsampling=0)
    return uri(b.getvalue(), "image/jpeg")


def encode(images, fps):
    b = BytesIO()
    # Encode RGB frames only. Never copy source audio, paths or container metadata.
    with av.open(b, "w", format="mp4") as out:
        s = out.add_stream("libx264", rate=fps)
        codec = s.codec_context
        codec.width = images[0].width // 2 * 2
        codec.height = images[0].height // 2 * 2
        codec.pix_fmt = "yuv420p"
        codec.options = {
            "crf": "19",
            "preset": "veryfast",
            "bf": "0",
            "g": str(max(1, fps // 2)),
        }
        for i, im in enumerate(images):
            vf = av.VideoFrame.from_image(im.crop((0, 0, codec.width, codec.height)))
            vf.pts = i
            vf.time_base = Fraction(1, fps)
            for packet in s.encode(vf):
                out.mux(packet)
        for packet in s.encode():
            out.mux(packet)
    return uri(b.getvalue(), "video/mp4")


def compile_review(d, m, rows, limit):
    out = {
        k: line(d, k, k == "song")
        for k in ("song", "difficulty", "achievement", "summary")
    }
    # Audit the original sentences before the full audit redacts unsupported claims.
    ids = [i for i, r in enumerate(rows, 1) if not optional_p(r)]
    common = [rows[i - 1].copy() for i in ids]
    basic_audit = audit(d, common, ids)
    problems = audit(d, rows)
    out.update(
        dual=dual(d),
        sync_note=check_views(d, m.size),
        score_note=d.get("score_note", ""),
        audit=problems,
    )
    for issue in problems:
        print("复核提示", issue, file=sys.stderr)
    out.update(
        practice=d.get("practice", []), check=reconcile(d, rows), result=None, events=[]
    )
    bp_total = (d.get("breakdown") or {}).get("BREAK", [0, 0])[1]
    out["has_break_p"] = bool(bp_total or any(r.get("break_p") for r in rows))
    if out["has_break_p"]:
        score = out["score_note"]
        brief = (
            "整局达成率按完整结算核对，当前只列常规掉分。" if "相符" in score else ""
        )
        out["basic"] = {
            "check": reconcile(d, common, False)
            if common or not rows
            else "当前筛选下没有已定位的粉、绿或 MISS。",
            "score_note": brief,
            "audit": basic_audit,
        }
        out["score_note"] = (
            "绝赞小 P 指 BREAK 拿到 PERFECT，未达 CRITICAL PERFECT。基础分拿满，奖励分有损失。"
            + score
        )
        out["break_practice"] = line(d, "break_practice")
    if d.get("result_time") is not None:
        t = d["result_time"]
        item = min(
            m.read(
                max(0, t - 0.17),
                min(m.duration, t + 0.17),
                d.get("result_crop", d.get("crop")),
                max_side=900,
            ),
            key=lambda p: abs(p[0] - t),
            default=None,
        )
        require(item is not None and abs(item[0] - t) < 0.12, "无法定位结算帧")
        out["result"] = jpeg(item[1])
    print(out["check"], flush=True)
    for j, r in enumerate(rows, 1):
        a, b = r["a"], r["b"]
        start = max(0, a - d.get("before", 0.7))
        end = min(m.duration, b + d.get("after", 0.7))
        start = max(start, -(d.get("hand_offset") or 0))
        end = min(end, m.duration - (d.get("hand_offset") or 0))
        times = []
        images = []
        hand_times = []
        key_images = [None, None]
        key_errors = [math.inf, math.inf]
        for t, game, hand, ht, side in views(m, d, start, end, limit):
            images.append(joined(game, hand, side))
            times.append(t)
            if ht is not None:
                hand_times.append(round(ht, 6))
            for i, (key, target) in enumerate((("a", a), ("b", b))):
                if abs(t - target) < key_errors[i]:
                    key_images[i] = (
                        game,
                        hand,
                        side,
                        r.get("mark_" + key),
                        r.get("hand_mark_" + key),
                    )
                    key_errors[i] = abs(t - target)
        ia, ib = nearest(times, a), nearest(times, b)
        require(
            ia < ib
            and max(abs(times[ia] - a), abs(times[ib] - b)) <= max(0.05, 1 / m.fps),
            f"第 {j} 组关键帧缺失或重合，请用 index.tsv 中两个不同的实际时间",
        )
        # Average actual PTS deltas: 16/17 ms alternating timestamps mean 60, not 59 fps.
        fps = max(1, round((len(times) - 1) / (times[-1] - times[0])))
        require(fps <= 240, "源时间间隔异常")
        if any(abs(t - times[0] - i / fps) > 0.06 for i, t in enumerate(times)):
            print(
                f"第 {j} 组为可变帧率，回放速度近似，时间取原片 PTS。", file=sys.stderr
            )
        tc = r.get("tail_check") or {}
        motion = tc.get("motion_at")
        if motion is not None and any(
            t is not None
            and t != motion
            and nearest(times, t) == nearest(times, motion)
            for t in (tc.get("track_at"), tc.get("tap_at"))
        ):
            r["confidence"] = "待核实"
            warning = f"第 {j} 组收尾动作与对照时刻落在同一原帧，先后不明。"
            problems.append(warning)
            if j in ids:
                basic_audit.append(warning)
            print("复核提示", warning, file=sys.stderr)
        observed = {}
        for t, key in input_points(r):
            source = (
                hand_times if hand_times and key in ("inner_at", "outer_at") else times
            )
            observed[key] = source[nearest(times, t)]
        if input_collision(r, observed):
            r["confidence"] = "待核实"
            warning = f"第 {j} 组内外动作或前后出判落在同一原帧，先后不明。"
            problems.append(warning)
            if j in ids:
                basic_audit.append(warning)
            print("复核提示", warning, file=sys.stderr)
        row = {
            k: r.get(k)
            for k in (
                "title",
                "judge",
                "why",
                "how",
                "confidence",
                "loss",
                "loss_source",
                "hands",
                "pattern",
                "player_note",
                "cause",
                "note_type",
                "break_p",
                *KEYS,
            )
        }
        row.update(
            id=j,
            optional_p=optional_p(r),
            route=route_note(r),
            tail_note=tail_note(r),
            input_note=input_note(r),
            lanes=paths(r["slide"]) if r.get("slide") else [],
            check_zone=r.get("check_zone"),
            checkpoints=resolve_cues(r, times, m.fps),
            a=ia,
            b=ib,
            times=[round(t, 6) for t in times],
            fps=fps,
            hand_times=hand_times,
            images=[jpeg(joined(*item)) for item in key_images],
            clip=encode(images, fps),
        )
        out["events"].append(row)
        print(
            f"{j:02}  {clock(times[ia])} → {clock(times[ib])}  {len(times)} frames @ {fps}",
            flush=True,
        )
        del times, images, key_images
    return out


def write_page(out, data, template):
    s = (ASSETS / template).read_text(encoding="utf-8")
    require(s.count("__REVIEW_JSON__") == 1, "模板缺失数据位置")
    raw = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    raw = raw.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    out.write_text(s.replace("__REVIEW_JSON__", raw), encoding="utf-8")


def print_pdf(source, dest):
    from playwright.sync_api import Error as BrowserError
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        err = None
        for option in ({"channel": "chrome"}, {"channel": "msedge"}, {}):
            try:
                br = p.chromium.launch(headless=True, **option)
                break
            except BrowserError as exc:
                err = exc
        else:
            raise RuntimeError("需要 Chrome、Edge 或 Playwright Chromium") from err
        try:
            pg = br.new_page()
            pg.emulate_media(media="print")
            pg.goto(source.resolve().as_uri())
            pg.evaluate("document.fonts.ready")
            pg.wait_for_function(
                'document.querySelector(".sheet") && [...document.images].every(i=>i.complete && i.naturalWidth>0)',
                timeout=12000,
            )
            if pg.evaluate("document.documentElement.dataset.overflow") != "0":
                raise RuntimeError("有页面溢出，请精简超长文字再打印")
            pg.pdf(path=str(dest), print_background=True, prefer_css_page_size=True)
        except BrowserError as exc:
            raise RuntimeError(str(exc)) from exc
        finally:
            br.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video", type=Path)
    ap.add_argument("ledger", type=Path)
    ap.add_argument("out", type=Path, help="a new output directory")
    ap.add_argument(
        "--size",
        type=int,
        default=900,
        help="maximum single-view size, 320..1440; each dual panel is two thirds of this",
    )
    ap.add_argument(
        "--no-pdf",
        action="store_true",
        help="keep printable report.html for manual printing",
    )
    ap.add_argument(
        "--proof-only",
        action="store_true",
        help="save A/B evidence sheets before writing a report",
    )
    ap.add_argument(
        "--show-break-p",
        action="store_true",
        help="在主报告和回放初始视图中展示绝赞小 P",
    )
    ap.add_argument(
        "--with-break-p-pdf",
        action="store_true",
        help="另存包含绝赞小 P 的完整报告，保留默认视图",
    )
    args = ap.parse_args()
    require(320 <= args.size <= 1440, "--size 需在 320 至 1440 之间")
    require(not args.out.exists(), "输出目录已经存在，请换一个新目录")
    data = json.loads(args.ledger.read_text(encoding="utf-8-sig"))
    require(isinstance(data, dict), "需要 JSON 对象")
    data.pop("score_note", None)
    require(
        isinstance(data.get("events"), list)
        and all(isinstance(r, dict) for r in data["events"]),
        "events 必须为对象数组",
    )
    data = enrich(data)
    m = Movie(args.video, data.get("rotation"))
    try:
        if args.proof_only:
            for r in data.get("events", []):
                for k in ("title", "judge", "why", "how"):
                    r.setdefault(k, "待核实")
                r.setdefault("confidence", "待核实")
        rows = validate(data, m)
        if args.proof_only:
            require(rows, "没有待复核的事件，先填写 a、b 时间")
            args.out.mkdir(parents=True)
            proofs(m, data, rows, args.out)
            print("逐组核对证据图，图中为原片时间。", args.out)
            for issue in audit(data, rows):
                print("复核提示", issue)
            return
        result = compile_review(data, m, rows, args.size)
    finally:
        m.close()
    args.out.parent.mkdir(exist_ok=True, parents=True)
    fallback = False
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        tmp = Path(temp)
        result["show_break_p"] = args.show_break_p
        write_page(tmp / "replay.html", result, "replay.html")
        for r in result["events"]:
            del r["clip"]
        versions = [("report", args.show_break_p)]
        if args.with_break_p_pdf and result["has_break_p"] and not args.show_break_p:
            versions.append(("report-with-break-p", True))
        for base, show in versions:
            paper = tmp / (base + ".html")
            visible = paper_view(result, show)
            if visible.get("expanded") and visible.get("break_practice"):
                visible["practice"] = [*visible["practice"], visible["break_practice"]]
            write_page(paper, visible, "report.html")
            if not args.no_pdf:
                dest = tmp / (base + ".pdf")
                try:
                    print_pdf(paper, dest)
                    paper.unlink()
                except (ImportError, RuntimeError, OSError) as exc:
                    dest.unlink(missing_ok=True)
                    print(
                        "未导出 PDF，保留可打印的网页和离线回放。", exc, file=sys.stderr
                    )
                    fallback = True
        args.out.mkdir()
        for p in tmp.iterdir():
            shutil.move(str(p), str(args.out / p.name))
    print(args.out)
    if fallback:
        sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        OSError,
        StopIteration,
        av.error.FFmpegError,
    ) as exc:
        sys.exit(f"无法生成复盘 / {exc or '未找到视频流'}")
