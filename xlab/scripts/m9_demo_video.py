#!/usr/bin/env python3
"""Turn a recording made by scripts/m9_emu_demo.py into the support page's demo: one video of the camera's screen
and a timeline (which key is down when, where each chapter starts). The page draws the camera around the video
and lights the keys from the timeline.

    python3 scripts/m9_demo_video.py emu_lab/demo/xlab17/zh --name xlab17-demo-zh --out output/web_support/media \
        --langs emu_lab/shots/v17 --langs-page p1

Timing is fixed, not the emulator's: a key is lit LEAD seconds before the screen changes, each screen then stays
for its "hold" (steps.json) or HOLD. --langs appends a last chapter from saved screens: the same page in all nine
interface languages, no keys.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

FPS = 20
LEAD, HOLD, AFTER = 0.30, 0.70, 0.15       # key lit before the change; default stay; key still lit after the change
LANGS = ["en", "de", "fr", "it", "es", "jp", "zh", "zh_s", "ru"]
SCALE = 2                                   # 320x240 -> 640x480, nearest neighbour


def q(t):
    return round(t * FPS) / FPS


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rec", type=Path)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--langs", type=Path, default=None, help="folder of <lang>_<page>.png screens")
    ap.add_argument("--langs-page", default="p1")
    ap.add_argument("--langs-hold", type=float, default=0.9)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    events = json.loads((a.rec / "steps.json").read_text())["events"]
    work = a.out / f".{a.name}"
    work.mkdir(exist_ok=True)

    shots, keys, marks, chapters, t = [], [], [], [], 0.0     # shots: (file, start); t: when the screen before ends
    for i, ev in enumerate(events):
        lead = LEAD if ev["key"] else 0.0
        if not chapters or chapters[-1]["id"] != ev["chapter"]:
            chapters.append({"id": ev["chapter"], "t": q(t)})
        if ev["key"]:
            keys.append({"t": q(t), "d": q(lead + AFTER), "key": ev["key"]})
        elif ev["what"] not in (None, "start"):
            marks.append({"t": q(t), "what": ev["what"]})
        start = q(t + lead)
        im = Image.open(a.rec / ev["file"]).convert("RGB")
        if im.size != (320, 240):
            raise SystemExit(f"{ev['file']}: {im.size}")
        shots.append((a.rec / ev["file"], start))
        t = start + q(ev.get("hold", HOLD))
    if a.langs:
        chapters.append({"id": "languages", "t": q(t)})
        for lang in LANGS:
            src = a.langs / f"{lang}_{a.langs_page}.png"
            im = Image.open(src).convert("RGB")
            if im.size != (320, 240):                        # saved at 2x by the drive script
                im = im.resize((320, 240), Image.NEAREST)
            dst = work / f"lang_{lang}.png"
            im.save(dst)
            marks.append({"t": q(t), "what": f"lang:{lang}"})
            shots.append((dst, q(t)))
            t = q(t + a.langs_hold)
    duration = q(t)

    lines = []
    for n, (path, start) in enumerate(shots):
        end = shots[n + 1][1] if n + 1 < len(shots) else duration
        lines += [f"file '{path.resolve()}'", f"duration {end - start:.3f}"]
    lines.append(f"file '{shots[-1][0].resolve()}'")          # the concat demuxer drops the last duration otherwise
    listing = work / "frames.txt"
    listing.write_text("\n".join(lines) + "\n")

    video, poster = a.out / f"{a.name}.mp4", a.out / f"{a.name}.png"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-vf", f"scale={320 * SCALE}:{240 * SCALE}:flags=neighbor,fps={FPS}", "-t", f"{duration:.3f}",
                    "-c:v", "libx264", "-preset", "veryslow", "-crf", "20", "-pix_fmt", "yuv420p", "-g", str(FPS),
                    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-movflags", "+faststart", "-an", str(video)], check=True)
    # the poster is the first menu page, not the black screen the video starts on
    first = next(p for p, s in shots if Image.open(p).convert("L").getextrema()[1] > 60)
    Image.open(first).convert("RGB").resize((320 * SCALE, 240 * SCALE), Image.NEAREST).save(poster, optimize=True)
    timeline = {"file": video.name, "poster": poster.name, "duration": duration, "width": 320 * SCALE, "height": 240 * SCALE,
                "chapters": chapters, "keys": keys, "marks": marks}
    (a.out / f"{a.name}.json").write_text(json.dumps(timeline, separators=(",", ":")) + "\n")
    print(f"{video}: {duration:.2f} s, {video.stat().st_size} bytes, {len(shots)} screens, {len(keys)} key presses, "
          f"chapters {[c['id'] + '@' + str(c['t']) for c in chapters]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
