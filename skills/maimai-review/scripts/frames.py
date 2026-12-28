"""Contact sheets, HUD medians and frame-accurate windows for local game footage."""

import argparse
import math
import sys
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps


def clock(t):
    v = round(1000 * t)
    return f"{v // 60000:02d}:{v // 1000 % 60:02d}.{v % 1000:03d}"


def cropped_size(size, box):
    if box is None:
        return size
    if (
        not isinstance(box, (tuple, list))
        or len(box) != 4
        or not all(type(q) is int for q in box)
    ):
        raise ValueError("裁切框需 4 个整数 x y w h")
    x, y, w, h = box
    if x < 0 or y < 0 or min(w, h) <= 0 or x + w > size[0] or y + h > size[1]:
        raise ValueError(f"裁切框 {box} 超出正向画面 {size}")
    return w, h


class Movie:
    """Index by presentation time relative to the start of the first video track."""

    def __init__(self, path, rotation=None):
        self.src = av.open(str(Path(path).resolve(strict=True)))
        self.v = v = self.src.streams.video[0]
        v.codec_context.thread_type = "AUTO"
        first = next(self.src.decode(v))
        if first.pts is None:
            raise ValueError("首帧无时间戳，先转成带时间戳的本地视频")
        self.t0 = first.pts * v.time_base
        self.angle = (
            round(-getattr(first, "rotation", 0)) % 360
            if rotation is None
            else rotation
        )
        if self.angle not in [0, 90, 180, 270]:
            raise ValueError("rotation 为顺时针 0、90、180、270 度之一")
        self.size = (
            (first.height, first.width)
            if self.angle in (90, 270)
            else (first.width, first.height)
        )
        self.fps = float(v.average_rate or v.guessed_rate or 30)
        self.duration = float(
            v.duration * v.time_base
            if v.duration
            else (self.src.duration or 0) / av.time_base
        )
        if self.duration <= 0:
            raise ValueError("无法读取时长，请先修复视频容器")
        print(
            f"{self.size[0]}x{self.size[1]}  clockwise={self.angle}  duration={self.duration:.3f}s  average={self.fps:.4f} fps"
        )

    def close(self):
        self.src.close()

    def read(self, start, end, box=None, hz=0, max_side=None):
        w, h = cropped_size(self.size, box)
        if not (0 <= start < end <= self.duration + 0.02 and 0 <= hz <= 240):
            raise ValueError(f"检查时间段 {start}–{end} 和采样频率 {hz}")
        pts = int((self.t0 + max(0, start - 0.15)) / self.v.time_base)
        self.src.seek(pts, stream=self.v, backward=True, any_frame=False)
        due, prev = start, -1.0
        for frame in self.src.decode(self.v):
            if frame.pts is None:
                continue
            t = float(frame.pts * frame.time_base - self.t0)
            if t >= end:
                break
            if t + 1e-7 < due or t <= prev:
                continue
            prev = t
            if hz:
                due += (1 + max(0, math.floor((t - due) * hz))) / hz
            # Rotate lazily after cropping. Only a small patch is needed for most HUD scans.
            im = frame.to_image()
            if box:
                x, y = box[:2]
                rw, rh = im.size
                xy = {
                    0: (x, y, x + w, y + h),
                    90: (y, rh - x - w, y + h, rh - x),
                    180: (rw - x - w, rh - y - h, rw - x, rh - y),
                    270: (rw - y - h, x, rw - y, x + w),
                }[self.angle]
                im = im.crop(xy)
            if self.angle:
                im = im.transpose(
                    getattr(Image.Transpose, f"ROTATE_{360 - self.angle}")
                )
            if max_side and max(im.size) > max_side:
                im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            yield t, im


def collect(m, a, b, opts):
    if opts.changes is not None:
        if not opts.crop or opts.hud or not 0 < opts.changes <= 255:
            raise ValueError(
                "--changes 需要固定数字裁框和 0 到 255 间的阈值，不可与 --hud 混用"
            )
        prev = None
        for t, im in m.read(a, b, opts.crop, 0):
            pixels = np.asarray(im.convert("L"), dtype=np.int16)
            if prev is None or np.mean(np.abs(pixels - prev)) >= opts.changes:
                yield t, im
            prev = pixels
        return
    if not opts.hud:
        yield from m.read(a, b, opts.crop, opts.hz, opts.width * 2)
        return
    if not opts.crop:
        raise ValueError("--hud 必须配合 --crop 指向固定数字区域")
    # Fixed time bins, not frame counts. The timestamp is only a search hint.
    buf, bucket = [], -1
    for t, im in m.read(a, b, opts.crop, opts.hz or 18, opts.width):
        i = math.floor((t - a) / opts.hud)
        if buf and i != bucket:
            yield median(buf)
            buf = []
        bucket = i
        buf.append((t, im))
    if buf:
        yield median(buf)


def median(buf):
    arr = np.median(np.stack([np.asarray(im) for t, im in buf]), axis=0).astype("uint8")
    im = ImageOps.autocontrast(Image.fromarray(arr).convert("L"), cutoff=1)
    return buf[len(buf) // 2][0], im.convert("RGB")


def run(args):
    m = Movie(args.video, args.rotation)
    try:
        a, b = args.start, (m.duration if args.end is None else args.end)
        hz = args.hz
        if not (
            0 <= args.hud <= 3
            and 80 <= args.width <= 2048
            and 1 <= args.cols <= 12
            and 1 <= args.rows <= 16
        ):
            raise ValueError("检查参数范围，详见 --help")
        if args.changes is None and not args.hud and hz == 0 and b - a > 15:
            raise ValueError("原生帧率逐帧图请分成不超过 15 秒的窗口")
        out = args.out
        out.mkdir(parents=True, exist_ok=True)
        if next(out.glob("sheet-*.jpg"), None) or (out / "index.tsv").exists():
            raise ValueError("目录内已有截图，请换一个空目录")
        font = ImageFont.load_default(size=16)
        cols, rows = args.cols, args.rows
        count = 0
        with (out / "index.tsv").open("w", encoding="utf-8") as log:
            log.write("page\trow\tcolumn\tseconds\tlabel\n")
            for t, im in collect(m, a, b, args):
                k = count % (cols * rows)
                row, col = divmod(k, cols)
                if k == 0:
                    w = args.width
                    h = min(1600, max(26, int(im.height * w / im.width)))
                    if (w + 4) * cols * (h + 31) * rows > 42_000_000:
                        raise ValueError("图太大，请降低 --width、--cols 或 --rows")
                    sheet = Image.new(
                        "RGB", ((w + 4) * cols, (h + 31) * rows), "#101f32"
                    )
                    dr = ImageDraw.Draw(sheet)
                    page = count // (cols * rows) + 1
                x, y = col * (w + 4), row * (h + 31)
                tile = ImageOps.contain(im, (w, h), Image.Resampling.LANCZOS)
                sheet.paste(tile, (x + (w - tile.width) // 2, y))
                dr.text((x + 4, y + h + 3), clock(t), font=font, fill="#b2f5e6")
                count += 1
                log.write(f"{page}\t{row + 1}\t{col + 1}\t{t:.6f}\t{clock(t)}\n")
                if k == cols * rows - 1:
                    sheet.save(out / f"sheet-{page:03}.jpg", quality=94, subsampling=0)
            if count and k < cols * rows - 1:
                sheet.crop((0, 0, sheet.width, (row + 1) * (h + 31))).save(
                    out / f"sheet-{page:03}.jpg", quality=94, subsampling=0
                )
        if not count:
            raise ValueError("这段没有解码到画面")
        print(
            f"{count} {'median windows' if args.hud else 'frames'} in {page} sheets. See index.tsv."
        )
    finally:
        m.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--start", default=0.0, type=float)
    p.add_argument("--end", type=float)
    p.add_argument(
        "--rotation",
        type=int,
        choices=[0, 90, 180, 270],
        help="override total clockwise display rotation",
    )
    p.add_argument(
        "--crop",
        nargs=4,
        type=int,
        metavar=("X", "Y", "W", "H"),
        help="pixels after rotation",
    )
    p.add_argument(
        "--hz",
        type=float,
        default=1,
        help="0 for every frame, or 0.01 to 240 samples per second",
    )
    p.add_argument(
        "--hud",
        type=float,
        default=0,
        help="time bin size in seconds for a median HUD sheet. Use --hz 18 or faster",
    )
    p.add_argument(
        "--changes",
        type=float,
        help="emit first frame and changes in the cropped HUD above a mean absolute gray difference, e.g. 3",
    )
    p.add_argument("--cols", type=int, default=4)
    p.add_argument("--rows", type=int, default=4)
    p.add_argument("--width", type=int, default=300)
    args = p.parse_args()
    if args.hud and args.hz < 4 / args.hud:
        p.error("中值图每窗至少采四帧，建议 --hud 0.5 --hz 18")
    try:
        run(args)
    except (
        ValueError,
        FileNotFoundError,
        IndexError,
        StopIteration,
        av.error.FFmpegError,
    ) as exc:
        sys.exit(f"无法取帧 / {exc or '未找到视频流'}")


if __name__ == "__main__":
    main()
