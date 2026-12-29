# New 2026-12-28 (2.0.0): local symmetry and palette acceptance for Wes-style frames.
"""Measure how close a frame is to the Wes Anderson look. Local only, no network.

Two objective checks, reported as numbers so a person can decide:
  * symmetry  : horizontal mirror agreement of the frame, 0-1 (flat frontal,
                centred composition scores high; oblique or off-axis shots score low)
  * palette   : share of pixels within a Lab distance of each target colour,
                and whether every target colour is actually present

Images are read directly. Videos are sampled at evenly spaced points through
FFmpeg (or imageio-ffmpeg) and each sampled frame is measured.

Usage:
  python3 -B scripts/shotcheck.py check --image frame.png \
      --palette "#E8A9AE,#F2E3C6,#5B4032" --symmetry-min 0.90
  python3 -B scripts/shotcheck.py check --video seg01.mp4 --frames 3
  python3 -B scripts/shotcheck.py check --image card.png --mode top --json-out qc/card.json
"""
import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

import media

SIDE = 64
MAX_PIXELS = 40_000_000
DELTA_E = 22.0          # just-noticeable-to-clearly-related colour distance in Lab
MIN_COVERAGE = 0.03     # a target colour below 3% of pixels is treated as absent


def _srgb_to_lab(r, g, b):
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    rl, gl, bl = lin(r), lin(g), lin(b)
    x = (0.4124 * rl + 0.3576 * gl + 0.1805 * bl) / 0.95047
    y = 0.2126 * rl + 0.7152 * gl + 0.0722 * bl
    z = (0.0193 * rl + 0.1192 * gl + 0.9505 * bl) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def _hex(value):
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        raise ValueError("色值须为 #RRGGBB 形式。")
    try:
        return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
    except ValueError:
        raise ValueError("色值须为 #RRGGBB 形式。") from None


def _open(path):
    from PIL import Image
    p = Path(path)
    if not p.is_file() or p.is_symlink():
        raise ValueError("画面文件须为真实存在的本地图片。")
    if p.stat().st_size > 60 * 1024**2:
        raise ValueError("图片超过 60MB，请先缩小后再检测。")
    try:
        with Image.open(p) as im:
            if im.width * im.height > MAX_PIXELS:
                raise ValueError("图片像素超过 4000 万，请先缩小后再检测。")
            return im.convert("RGB")
    except ValueError:
        raise
    except Exception:
        raise ValueError("无法读取该图片，请确认是完整的 PNG/JPEG/WebP。") from None


def _pixels(image):
    getter = getattr(image, "get_flattened_data", None) or image.getdata
    return list(getter())


def symmetry_score(image, mode="full"):
    """1 minus the mean absolute difference between the frame and its left-right mirror."""
    w, h = image.size
    gray = image.convert("L")
    if mode == "top":
        gray = gray.crop((0, 0, w, max(1, h // 2)))
    small = gray.resize((SIDE, SIDE), resample=3)  # BICUBIC
    px = _pixels(small)
    total = 0
    for row in range(SIDE):
        base = row * SIDE
        for col in range(SIDE // 2):
            total += abs(px[base + col] - px[base + SIDE - 1 - col])
    pairs = (SIDE // 2) * SIDE
    return round(max(0.0, 1.0 - total / (pairs * 255.0)), 4)


def palette_report(image, targets):
    """Coverage of each target colour (Lab distance <= DELTA_E) on a downsampled frame."""
    w, h = image.size
    scale = max(1, int(max(w, h) / 256))
    small = image.resize((max(1, w // scale), max(1, h // scale)), resample=0)  # NEAREST keeps colour exact
    pixels = _pixels(small)
    labs = [_srgb_to_lab(*t) for t in targets]
    counts = [0] * len(labs)
    for r, g, b in pixels:
        lab = _srgb_to_lab(r, g, b)
        for i, target in enumerate(labs):
            d = math.sqrt(sum((a - c) ** 2 for a, c in zip(lab, target)))
            if d <= DELTA_E:
                counts[i] += 1
                break
    n = len(pixels)
    result = []
    for target, count in zip(targets, counts):
        hexv = "#%02X%02X%02X" % target
        result.append({"color": hexv, "coverage": round(count / n, 4)})
    return result


def _dominant(image, k=5):
    small = image.resize((96, 96), resample=0)
    quant = small.quantize(colors=16, method=2)  # MEDIANCUT
    pal = quant.getpalette() or []
    counts = sorted(quant.getcolors() or [], reverse=True)
    out = []
    for count, idx in counts[:k]:
        rgb = tuple(pal[idx * 3: idx * 3 + 3]) if len(pal) >= idx * 3 + 3 else (0, 0, 0)
        out.append({"color": "#%02X%02X%02X" % rgb, "share": round(count / (96 * 96), 3)})
    return out


def check_image(path, targets=None, symmetry_min=0.90, min_coverage=MIN_COVERAGE, mode="full", label=None):
    image = _open(path)
    sym = symmetry_score(image, mode)
    report = {"source": label or str(path), "width": image.width, "height": image.height,
              "symmetry": sym, "symmetry_mode": mode, "symmetry_min": symmetry_min,
              "symmetry_ok": sym >= symmetry_min,
              "dominant": _dominant(image)}
    passed = report["symmetry_ok"]
    if targets:
        pal = palette_report(image, targets)
        report["palette"] = pal
        report["palette_min_coverage"] = min_coverage
        report["palette_missing"] = [p["color"] for p in pal if p["coverage"] < min_coverage]
        report["palette_ok"] = not report["palette_missing"]
        passed = passed and report["palette_ok"]
    report["pass"] = bool(passed)
    return report


def _video_frames(path, count):
    p = Path(path)
    if not p.is_file() or p.is_symlink():
        raise ValueError("视频须为真实存在的本地文件。")
    if not 1 <= count <= 12:
        raise ValueError("抽帧数须为 1–12 的整数。")
    info = media.probe(p)
    tmp = tempfile.TemporaryDirectory(prefix="shotcheck-")
    frames = []
    for i in range(count):
        at = info["duration"] * (i + 0.5) / count
        out = Path(tmp.name) / f"f{i:02d}.png"
        media.run(["-hide_banner", "-nostdin", "-n", "-ss", f"{at:.3f}", "-i", str(p),
                   "-frames:v", "1", "-update", "1", str(out)], cwd=tmp.name)
        frames.append((round(at, 3), out))
    return info, tmp, frames


def check_video(path, targets=None, count=3, symmetry_min=0.90, min_coverage=MIN_COVERAGE, mode="full"):
    info, tmp, frames = _video_frames(path, count)
    try:
        rows = []
        for at, out in frames:
            r = check_image(out, targets, symmetry_min, min_coverage, mode, label=f"{Path(path).name}@{at}s")
            r["at"] = at
            rows.append(r)
    finally:
        tmp.cleanup()
    summary = {"source": str(path), "duration": round(info["duration"], 3), "frames": rows,
               "average_symmetry": round(sum(r["symmetry"] for r in rows) / len(rows), 4)}
    if targets:
        summary["average_coverage"] = {
            "#%02X%02X%02X" % t: round(sum(next(p["coverage"] for p in r["palette"] if p["color"] == "#%02X%02X%02X" % t)
                                          for r in rows) / len(rows), 4) for t in targets}
    summary["pass"] = all(r["pass"] for r in rows)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    sub = commands.add_parser("check", help="检测单张画面或视频抽样帧的对称度与色板")
    src = sub.add_mutually_exclusive_group(required=True)
    src.add_argument("--image", help="本地图片路径")
    src.add_argument("--video", help="本地视频路径（按 --frames 抽帧）")
    sub.add_argument("--palette", default="", help="目标色，逗号分隔的 #RRGGBB；省略则只测对称度")
    sub.add_argument("--symmetry-min", type=float, default=0.90, help="对称度通过线，0–1，默认 0.90")
    sub.add_argument("--palette-min", type=float, default=MIN_COVERAGE, help="每个目标色最低占比，默认 0.03")
    sub.add_argument("--mode", choices=("full", "top"), default="full", help="full 整帧；top 只比上半幅（规避地面陈列）")
    sub.add_argument("--frames", type=int, default=3, help="视频抽帧数 1–12，默认 3")
    sub.add_argument("--json-out", help="把结果另存为新 JSON 文件")
    args = parser.parse_args()
    if not 0 <= args.symmetry_min <= 1:
        raise ValueError("--symmetry-min 须在 0–1 之间。")
    if not 0 < args.palette_min <= 1:
        raise ValueError("--palette-min 须在 0–1 之间。")
    targets = [_hex(c.strip()) for c in args.palette.split(",") if c.strip()]
    if args.video:
        result = check_video(args.video, targets, args.frames, args.symmetry_min, args.palette_min, args.mode)
    else:
        result = check_image(args.image, targets, args.symmetry_min, args.palette_min, args.mode)
    if args.json_out:
        out = Path(args.json_out)
        if out.exists() or out.is_symlink():
            raise ValueError("结果文件已存在，为保留原记录不覆盖；请换新文件名。")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        result["json_out"] = str(out)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
