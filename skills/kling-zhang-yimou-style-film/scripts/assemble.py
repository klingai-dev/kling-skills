# New 2026-12-27: local film assembly on one timeline with an optional user-supplied audio bed.
# Modified 2026-12-28 (kling-zhang-yimou-style-film 2.0.0): film-shot wording and optional black fade-in / fade-out.
# Modified 2026-12-28 (2.1.0): preset sizes, beat-cut check, cover frame, LRC subtitle timing.
"""Local film assembly: contiguous shots on one timeline with an optional audio bed.

No paid generation. Reads a timeline plan JSON, validates every clip, normalizes and
concatenates shots (hard cuts), optionally fades in from / out to black, muxes the
user's licensed ambience/BGM/TTS mix, writes an SRT sidecar and optionally burns
subtitles. Never overwrites an existing file.
Optional: --lrc subtitle timing file, --preset output size, beat-cut check from bpm/beats,
--cover-at to export a cover image (optional --cover-title overlay).
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

import lyrics
import media
import presets

AUDIO_TOLERANCE = 0.25
BEAT_TOLERANCE = 0.25
FONT_CANDIDATES = (
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
)


def _num(value, name, low=0.0, high=24 * 3600.0):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"时间线字段 {name} 须为数字。")
    if not low <= float(value) <= high:
        raise ValueError(f"时间线字段 {name} 超出范围。")
    return float(value)


def srt_time(seconds):
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def load_plan(path, lrc=None, preset=None):
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError("时间线计划须为真实存在的本地 JSON 文件。")
    try:
        plan = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError:
        raise ValueError("时间线计划不是有效 JSON。") from None
    if not isinstance(plan, dict):
        raise ValueError("时间线计划须为 JSON 对象。")
    base = p.resolve().parent
    width, height, fps = plan.get("width"), plan.get("height"), plan.get("fps", 30)
    if preset:
        size = presets.get(preset)
        width, height, fps = size["width"], size["height"], size["fps"]
    if (isinstance(width, bool) or not isinstance(width, int)
            or isinstance(height, bool) or not isinstance(height, int)):
        raise ValueError("width/height 须为整数像素。")
    if width % 2 or height % 2 or not 240 <= width <= 3840 or not 240 <= height <= 3840:
        raise ValueError("输出宽高须为 240–3840 的偶数。")
    if isinstance(fps, bool) or fps not in (24, 25, 30, 50, 60):
        raise ValueError("fps 仅支持 24/25/30/50/60。")
    raw_segments = plan.get("segments")
    if not isinstance(raw_segments, list) or not raw_segments:
        raise ValueError("时间线至少需要一个镜头。")
    segments = []
    for i, seg in enumerate(raw_segments, 1):
        if not isinstance(seg, dict) or not isinstance(seg.get("clip"), str) or not seg["clip"].strip():
            raise ValueError(f"第 {i} 镜缺少 clip 文件路径。")
        clip = Path(seg["clip"])
        if not clip.is_absolute():
            clip = base / clip
        segments.append({"clip": clip,
                         "at": _num(seg.get("at"), f"segments[{i}].at"),
                         "duration": _num(seg.get("duration"), f"segments[{i}].duration", 0.2, 3600)})
    segments.sort(key=lambda s: s["at"])
    if abs(segments[0]["at"]) > 0.01:
        raise ValueError("第 1 镜必须从 0 秒开始，时间线不留空白。")
    for prev, nxt in zip(segments, segments[1:]):
        end = prev["at"] + prev["duration"]
        if abs(nxt["at"] - end) > 0.05:
            kind = "重叠" if nxt["at"] < end else "留有空隙"
            raise ValueError(f"时间线在 {end:.2f}s 与 {nxt['at']:.2f}s 之间{kind}；镜头必须首尾相接、不重叠。")
    total = segments[-1]["at"] + segments[-1]["duration"]

    audio = None
    if plan.get("audio") is not None:
        raw = plan["audio"]
        if not isinstance(raw, dict) or not isinstance(raw.get("file"), str) or not raw["file"].strip():
            raise ValueError("audio 须为包含 file 的对象。")
        afile = Path(raw["file"])
        if not afile.is_absolute():
            afile = base / afile
        audio = {"file": afile, "start": _num(raw.get("start", 0), "audio.start")}

    fade = {"in": 0.0, "out": 0.0}
    if plan.get("fade") is not None:
        raw = plan["fade"]
        if not isinstance(raw, dict) or set(raw) - {"in", "out"}:
            raise ValueError("fade 须为仅含 in/out 秒数的对象。")
        fade = {"in": _num(raw.get("in", 0), "fade.in", 0, 3), "out": _num(raw.get("out", 0), "fade.out", 0, 3)}
        if fade["in"] + fade["out"] > total:
            raise ValueError("淡入与淡出时长之和超过时间线总长。")

    subtitles = []
    for i, sub in enumerate(plan.get("subtitles") or [], 1):
        if not isinstance(sub, dict) or not isinstance(sub.get("text"), str) or not sub["text"].strip():
            raise ValueError(f"第 {i} 条字幕缺少 text。")
        text = sub["text"].strip()
        if len(text) > 200 or any(ord(c) < 32 and c not in "\n" for c in text):
            raise ValueError(f"第 {i} 条字幕过长或含异常字符。")
        start = _num(sub.get("start"), f"subtitles[{i}].start")
        end = _num(sub.get("end"), f"subtitles[{i}].end")
        if end - start < 0.2:
            raise ValueError(f"第 {i} 条字幕时长须不少于 0.2 秒。")
        if start < -0.001 or end > total + 0.05:
            raise ValueError(f"第 {i} 条字幕超出时间线范围 0–{total:.2f}s。")
        subtitles.append({"start": start, "end": end, "text": text})
    subtitles.sort(key=lambda s: s["start"])
    for prev, nxt in zip(subtitles, subtitles[1:]):
        if nxt["start"] < prev["end"] - 0.01:
            raise ValueError("字幕时间重叠，请逐句调整起止时间。")
    if lrc:
        if subtitles:
            raise ValueError("时间线 JSON 已包含 subtitles，与 --lrc 二选一。")
        parsed = lyrics.load(lrc)
        subtitles = lyrics.to_subtitles(parsed["lines"], total)
    beats, beat_info = _beats(plan, total, segments)
    return {"width": width, "height": height, "fps": fps, "segments": segments,
            "audio": audio, "subtitles": subtitles, "total": total, "fade": fade,
            "beat_check": beat_info}


def _beats(plan, total, segments):
    """Optional beat grid: every cut point (segment start after the first, and the end)
    must sit within beat_tolerance of the nearest beat."""
    raw_beats = plan.get("beats")
    bpm = plan.get("bpm")
    if raw_beats is None and bpm is None:
        return [], None
    tolerance = _num(plan.get("beat_tolerance", BEAT_TOLERANCE), "beat_tolerance", 0.01, 2.0)
    if raw_beats is not None:
        if not isinstance(raw_beats, list) or not raw_beats or len(raw_beats) > 20000:
            raise ValueError("beats 须为非空数字列表。")
        beats = sorted(_num(b, "beats[]", 0, total + 0.05) for b in raw_beats)
    else:
        bpm_value = _num(bpm, "bpm", 40, 240)
        step = 60.0 / bpm_value
        beats = [round(k * step, 4) for k in range(int(total / step) + 2) if k * step <= total + 0.05]
    cuts = [seg["at"] for seg in segments[1:]] + [total]
    worst = 0.0
    for cut in cuts:
        nearest = min(beats, key=lambda b: abs(b - cut))
        diff = abs(nearest - cut)
        if diff > tolerance:
            raise ValueError(
                f"切点 {cut:.2f}s 离最近节拍 {nearest:.2f}s 偏差 {diff:.2f}s，超过允许的 ±{tolerance:.2f}s；"
                "请调整镜头切点，或在时间线中放宽 beat_tolerance。")
        worst = max(worst, diff)
    return beats, {"beats": len(beats), "cuts": len(cuts), "tolerance": tolerance,
                   "max_offset": round(worst, 3)}



def srt_text(subtitles):
    blocks = []
    for i, sub in enumerate(subtitles, 1):
        blocks.append(f"{i}\n{srt_time(sub['start'])} --> {srt_time(sub['end'])}\n{sub['text']}\n")
    return "\n".join(blocks)


def font_name():
    if sys.platform == "darwin":
        return "PingFang SC"
    if sys.platform.startswith("win"):
        return "Microsoft YaHei"
    return "Noto Sans CJK SC"


def _font(size):
    from PIL import ImageFont
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue
    raise ValueError("未找到可用的中文字体，无法在封面上叠加标题；请去掉 --cover-title。")


def _make_cover(raw_png, result_png, width, title):
    if not title:
        os.replace(raw_png, result_png)
        return
    from PIL import Image, ImageDraw
    with Image.open(raw_png) as im:
        image = im.convert("RGB")
    draw = ImageDraw.Draw(image)
    font = _font(max(28, int(width * 0.075)))
    while True:
        box = draw.textbbox((0, 0), title, font=font, stroke_width=3)
        if box[2] - box[0] <= width * 0.9 or font.size <= 16:
            break
        font = _font(font.size - 4)
    tw, th = box[2] - box[0], box[3] - box[1]
    draw.text(((width - tw) / 2 - box[0], image.height * 0.84 - th / 2 - box[1]), title,
              font=font, fill=(255, 255, 255), stroke_width=3, stroke_fill=(20, 20, 40))
    image.save(result_png, format="PNG")


def build(plan_path, output, srt_path=None, burn=False, lrc=None, preset=None,
          cover_at=None, cover_path=None, cover_title=None):
    plan = load_plan(plan_path, lrc=lrc, preset=preset)
    total = plan["total"]
    width, height, fps = plan["width"], plan["height"], plan["fps"]
    target = Path(output).absolute()
    if target.suffix.lower() != ".mp4":
        raise ValueError("输出须为 .mp4 文件。")
    if target.exists() or target.is_symlink():
        raise ValueError("输出文件已存在，为保留原片不覆盖；请换新文件名。")
    subs = plan["subtitles"]
    sidecar = None
    if subs and not burn:
        sidecar = Path(srt_path).absolute() if srt_path else target.with_suffix(".srt")
        if sidecar.exists() or sidecar.is_symlink():
            raise ValueError("字幕文件已存在，为保留原文件不覆盖；请换新文件名。")
    elif subs and burn and srt_path:
        sidecar = Path(srt_path).absolute()
        if sidecar.exists() or sidecar.is_symlink():
            raise ValueError("字幕文件已存在，为保留原文件不覆盖；请换新文件名。")
    cover = None
    if cover_at is not None:
        cover = Path(cover_path).absolute() if cover_path else target.with_name(target.stem + "-cover.png")
        if cover.suffix.lower() != ".png":
            raise ValueError("封面图须为 .png 文件。")
        cover_sec = _num(cover_at, "cover-at", 0, total)
        if cover_sec >= total - 0.05:
            raise ValueError(f"cover-at 须小于成片时长 {total:.2f}s。")
        if cover.exists() or cover.is_symlink() or cover.resolve() in (target, sidecar):
            raise ValueError("封面文件已存在或与输出冲突，为保留原文件不覆盖；请换新文件名。")
        if cover_title is not None:
            if not isinstance(cover_title, str) or not 1 <= len(cover_title.strip()) <= 40 or any(
                    ord(c) < 32 for c in cover_title):
                raise ValueError("封面标题须为 1–40 字的单行文本。")
            cover_title = cover_title.strip()
            try:
                import PIL  # noqa: F401
            except ImportError:
                raise ValueError("封面叠加标题需要预置 Pillow（见 requirements.txt）；可去掉 --cover-title。") from None
            _font(28)
        cover.parent.mkdir(parents=True, exist_ok=True)

    for i, seg in enumerate(plan["segments"], 1):
        info = media.probe(seg["clip"])
        if info["duration"] + 0.08 < seg["duration"]:
            raise ValueError(
                f"第 {i} 镜视频实测 {info['duration']:.2f}s，短于时间线要求的 {seg['duration']:.2f}s；"
                "请补足或调整分镜，不自动慢放或补帧。")
    audio = plan["audio"]
    if audio:
        info = media.audio_info(audio["file"])
        available = info["duration"] - audio["start"]
        if available <= 0:
            raise ValueError("音频起始偏移超过音频时长。")
        if abs(available - total) > AUDIO_TOLERANCE:
            raise ValueError(
                f"时间线总长 {total:.2f}s 与可用音轨时长 {available:.2f}s 相差 {available - total:+.2f}s；"
                "请补齐或裁齐镜头，不自动拉伸、补静音或截断用户音轨。")

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".film-edit-", dir=target.parent) as tmp:
        root = Path(tmp)
        for i, seg in enumerate(plan["segments"]):
            vf = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                  f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps},setsar=1")
            media.run(["-hide_banner", "-nostdin", "-n", "-i", str(seg["clip"]), "-t", f"{seg['duration']:.3f}",
                       "-map", "0:v:0", "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast",
                       "-crf", "18", "-pix_fmt", "yuv420p", str(root / f"piece{i:04d}.mp4")], cwd=root)
        listing = root / "segments.txt"
        listing.write_text("".join(f"file 'piece{i:04d}.mp4'\n" for i in range(len(plan["segments"]))),
                           encoding="utf-8")
        media.run(["-hide_banner", "-nostdin", "-n", "-f", "concat", "-safe", "1", "-i", str(listing),
                   "-c", "copy", str(root / "concat.mp4")], cwd=root)
        fin, fout = plan["fade"]["in"], plan["fade"]["out"]
        if fin or fout:
            vfade = []
            if fin:
                vfade.append(f"fade=t=in:st=0:d={fin:.3f}")
            if fout:
                vfade.append(f"fade=t=out:st={total - fout:.3f}:d={fout:.3f}")
            media.run(["-hide_banner", "-nostdin", "-n", "-i", str(root / "concat.mp4"), "-vf", ",".join(vfade),
                       "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                       str(root / "silent.mp4")], cwd=root)
        else:
            os.replace(root / "concat.mp4", root / "silent.mp4")
        song = None
        if audio:
            afade = []
            if fin:
                afade.append(f"afade=t=in:st=0:d={fin:.3f}")
            if fout:
                afade.append(f"afade=t=out:st={total - fout:.3f}:d={fout:.3f}")
            media.run(["-hide_banner", "-nostdin", "-n", "-i", str(audio["file"]), "-ss", f"{audio['start']:.3f}",
                       "-t", f"{total:.3f}", "-vn"] + (["-af", ",".join(afade)] if afade else [])
                      + ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(root / "song.m4a")], cwd=root)
            song = root / "song.m4a"
        final = root / "final.mp4"
        if subs:
            (root / "subs.srt").write_text(srt_text(subs), encoding="utf-8")
        if burn:
            style = f"FontName={font_name()},FontSize=16,Outline=2,Shadow=0,Alignment=2,MarginV=36"
            args = ["-hide_banner", "-nostdin", "-n", "-i", str(root / "silent.mp4")]
            if song:
                args += ["-i", str(song)]
            args += ["-vf", f"subtitles=subs.srt:force_style='{style}'", "-map", "0:v:0"]
            if song:
                args += ["-map", "1:a:0", "-c:a", "copy"]
            args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                     "-t", f"{total:.3f}", "-movflags", "+faststart", str(final)]
            try:
                media.run(args, cwd=root)
            except ValueError:
                raise ValueError("字幕烧录失败（需要带 libass 的 FFmpeg）；未输出文件，可去掉 --burn-subtitles 改用外挂 SRT。") from None
        elif song:
            media.run(["-hide_banner", "-nostdin", "-n", "-i", str(root / "silent.mp4"), "-i", str(song),
                       "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "copy", "-t", f"{total:.3f}",
                       "-movflags", "+faststart", str(final)], cwd=root)
        else:
            os.replace(root / "silent.mp4", final)
        measured = media.probe(final)
        if (abs(measured["duration"] - total) > 0.4 or (measured["width"], measured["height"]) != (width, height)
                or abs(measured["fps"] - fps) > 0.05 or measured["has_audio"] != bool(song)):
            raise ValueError("装配实测规格或时长与时间线不符，未交付。")
        cover_tmp = None
        if cover is not None:
            raw = root / "cover-raw.png"
            media.run(["-hide_banner", "-nostdin", "-n", "-ss", f"{cover_sec:.3f}", "-i", str(final),
                       "-frames:v", "1", "-update", "1", str(raw)], cwd=root)
            cover_tmp = root / "cover.png"
            try:
                _make_cover(raw, cover_tmp, width, cover_title)
            except ImportError:
                raise ValueError("封面叠加大标题需要预置 Pillow（见 requirements.txt）；可去掉 --cover-title。") from None
        os.link(final, target)
        if cover_tmp is not None:
            try:
                os.link(cover_tmp, cover)
            except OSError:
                # A cover may be requested on another disk; write it without overwriting.
                with cover.open("xb") as out:
                    out.write(cover_tmp.read_bytes())
    if sidecar is not None:
        with sidecar.open("x", encoding="utf-8") as f:
            f.write(srt_text(subs))
    result = {"status": "assembled", "file": str(target), "duration_seconds": round(measured["duration"], 3),
              "width": measured["width"], "height": measured["height"], "fps": measured["fps"],
              "has_audio": measured["has_audio"], "segments": len(plan["segments"]), "fade": plan["fade"],
              "subtitles": len(subs), "subtitle_mode": ("burned" if burn else "sidecar" if subs else "none"),
              "srt": str(sidecar) if sidecar else None, "file_sha256": measured["file_sha256"]}
    if cover is not None:
        result["cover"] = str(cover)
        result["cover_at"] = round(cover_sec, 3)
    if plan.get("beat_check"):
        result["beat_check"] = plan["beat_check"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    sub = commands.add_parser("build", help="按时间线直切拼接镜头、可选黑场淡入淡出、叠加用户音轨并输出新 MP4")
    sub.add_argument("--plan", required=True, help="时间线计划 JSON")
    sub.add_argument("--output", required=True, help="新 MP4 路径（不得已存在）")
    sub.add_argument("--srt", help="字幕 SRT 输出路径；默认与 MP4 同名（本风格默认无字幕）")
    sub.add_argument("--burn-subtitles", action="store_true", help="把字幕烧录进画面（需要 libass）")
    sub.add_argument("--lrc", help="用户自备的 .lrc 台词/字幕时间轴文件；自动转字幕（时间线 JSON 不得再写 subtitles）")
    sub.add_argument("--preset", choices=presets.names(), help="输出规格：cinema 1920x1080@24、widescreen 2160x1080@24、vertical 1080x1920、douyin/kuaishou/shipinhao 1080x1920、xiaohongshu 1080x1440、bilibili 1920x1080")
    sub.add_argument("--cover-at", type=float, help="从成片指定秒数抽一帧作封面 PNG")
    sub.add_argument("--cover", help="封面 PNG 输出路径；默认与 MP4 同名的 -cover.png")
    sub.add_argument("--cover-title", help="叠加在封面下部的标题（需 Pillow）")
    args = parser.parse_args()
    if args.action == "build":
        result = build(args.plan, args.output, args.srt, args.burn_subtitles, lrc=args.lrc, preset=args.preset,
                       cover_at=args.cover_at, cover_path=args.cover, cover_title=args.cover_title)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except FileExistsError:
        sys.exit("目标文件已存在，为保留原片不覆盖。")
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(str(exc))
