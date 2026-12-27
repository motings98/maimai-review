"""Render a reviewed event ledger and its source into a silent offline player and A4 report."""

import argparse
import base64
import json
import math
import shutil
import statistics
import sys
import tempfile
from fractions import Fraction
from io import BytesIO
from itertools import pairwise
from pathlib import Path

import av
from frames import Movie, clock, cropped_size
from PIL import ImageDraw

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


def reconcile(data, rows):
    totals = data.get("totals", {})
    check_counts(totals)
    notes = []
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
        notes.append(n + " " + v + "/" + (str(goal) if goal is not None else "?"))
        if goal is not None and known > goal:
            warnings.append("超出结算")
        elif goal is not None and complete and known != goal:
            warnings.append("数量未对齐")
        elif goal is None or not complete:
            warnings.append("未完全核实")
    suffix = "、".join(dict.fromkeys(warnings)) if warnings else "数量相符"
    if any(r["confidence"] != "画面可见" for r in rows):
        suffix += "，含推断或待核实项"
    if not rows:
        suffix = "未定位到可列出的片段，" + suffix
    return "已定位 / 结算　" + "　".join(notes) + "。" + suffix + "。"


def validate(data, m):
    require(isinstance(data, dict), "顶层需为对象")
    size = cropped_size(m.size, data.get("crop"))
    require(min(size) >= 32, "检查裁切尺寸")
    require(isinstance(data.get("events"), list), "events 必须是数组")
    rows = sorted(data["events"], key=lambda e: e["a"])
    require(
        isinstance(data.get("practice", []), list)
        and all(isinstance(s, str) for s in data.get("practice", [])),
        "practice 需为字符串数组",
    )
    prev = -1
    for j, r in enumerate(rows, 1):
        tag = f"第 {j} 组"
        check_counts(r)
        for k in ("title", "judge", "why", "how", "confidence"):
            line(r, k, True)
        require(
            r["confidence"] in ("画面可见", "推断", "待核实"), tag + " 检查 confidence"
        )
        a, b = r["a"], r["b"]
        require(
            numeric(a) and numeric(b) and 0 <= a < b < m.duration and b - a <= 12,
            tag + " 需要两个递增的秒数，间隔最多 12 秒",
        )
        require(a > prev, tag + " A 时间相同的判定请合并，避免重复统计")
        prev = a
        if r.get("loss") is not None:
            require(
                numeric(r["loss"]) and 0 <= r["loss"] <= 101,
                tag + " 掉分应为正值、0 或 null",
            )
        for k in ("mark_a", "mark_b"):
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
    for k in ("before", "after"):
        pad = data.get(k, 0.7)
        require(numeric(pad) and 0.1 <= pad <= 4, k + " 应为 0.1 至 4 秒")
    if data.get("result_time") is not None:
        require(
            numeric(data["result_time"]) and 0 <= data["result_time"] < m.duration,
            "结算时间越界",
        )
        cropped_size(m.size, data.get("result_crop", data.get("crop")))
    return rows


def uri(payload, mime):
    return "data:" + mime + ";base64," + base64.b64encode(payload).decode("ascii")


def jpeg(im, point=None):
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
    out.update(
        practice=d.get("practice", []), check=reconcile(d, rows), result=None, events=[]
    )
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
        frames = []
        area = 0
        for pair in m.read(start, end, d.get("crop"), max_side=limit):
            area += pair[1].width * pair[1].height
            require(area <= 240_000_000, "窗口太大，缩短时间段或减小 --size")
            frames.append(pair)
        require(len(frames) >= 2, f"第 {j} 组过短，需两帧以上")
        times, images = zip(*frames)
        ia, ib = [
            min(enumerate(times), key=lambda pair: abs(pair[1] - t))[0] for t in (a, b)
        ]
        require(
            ia < ib
            and max(abs(times[ia] - a), abs(times[ib] - b)) <= max(0.05, 1 / m.fps),
            f"第 {j} 组关键帧缺失或重合，请用 index.tsv 中两个不同的实际时间",
        )
        gaps = [v - u for u, v in pairwise(times)]
        fps = max(1, round(1 / statistics.median(gaps)))
        require(fps <= 240, "源时间间隔异常")
        if abs((times[-1] - times[0]) - (len(times) - 1) / fps) > 0.06:
            print(
                f"第 {j} 组为可变帧率，回放速度近似，时间取原片 PTS。", file=sys.stderr
            )
        row = {
            k: r.get(k)
            for k in ("title", "judge", "why", "how", "confidence", "loss", *KEYS)
        }
        row.update(
            a=ia,
            b=ib,
            times=[round(t, 6) for t in times],
            fps=fps,
            images=[
                jpeg(images[ia], r.get("mark_a")),
                jpeg(images[ib], r.get("mark_b")),
            ],
            clip=encode(images, fps),
        )
        out["events"].append(row)
        print(
            f"{j:02}  {clock(times[ia])} → {clock(times[ib])}  {len(times)} frames @ {fps}",
            flush=True,
        )
        del frames, times, images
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
    ap.add_argument("--size", type=int, default=900, help="long edge, 320..1440")
    ap.add_argument(
        "--no-pdf",
        action="store_true",
        help="keep printable report.html for manual printing",
    )
    args = ap.parse_args()
    require(320 <= args.size <= 1440, "--size 需在 320 至 1440 之间")
    require(not args.out.exists(), "输出目录已经存在，请换一个新目录")
    data = json.loads(args.ledger.read_text(encoding="utf-8-sig"))
    require(isinstance(data, dict), "需要 JSON 对象")
    m = Movie(args.video, data.get("rotation"))
    try:
        rows = validate(data, m)
        result = compile_review(data, m, rows, args.size)
    finally:
        m.close()
    args.out.parent.mkdir(exist_ok=True, parents=True)
    fallback = False
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        tmp = Path(temp)
        write_page(tmp / "replay.html", result, "replay.html")
        for r in result["events"]:
            del r["clip"]
        paper = tmp / "report.html"
        write_page(paper, result, "report.html")
        if not args.no_pdf:
            try:
                print_pdf(paper, tmp / "report.pdf")
                paper.unlink()
            except (ImportError, RuntimeError, OSError) as exc:
                (tmp / "report.pdf").unlink(missing_ok=True)
                print("未导出 PDF，保留可打印的 report.html。", exc, file=sys.stderr)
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
