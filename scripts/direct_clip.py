#!/usr/bin/env python3
"""Direct cut: the user names the exact time range, the agent cuts only that.

This is for commands like:
  "Potong video dari menit 9:00 - 9:37"
  "Cut from 1:09:00 to 1:09:37, make it vertical with captions"

Usage:
  direct_clip.py source.mp4 --start 9:00 --end 9:37 --out out/
  direct_clip.py source.mp4 --start 540 --end 577 --hook "THE BIG MOMENT" \
      --title "Judul Shorts" --reframe crop --transcript work/transcript.json

Time formats accepted for --start / --end:  9:00   09:00   1:09:00   540   540.5
It writes a one-clip clips.json next to the output and calls make_clips.py,
so the result is the same 1080x1920 captioned file as the auto mode.
Captions need a transcript of the SOURCE video with absolute timings
(fetch.py subtitles -> transcribe.py --from, or transcribe.py on the source).
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))

def parse_time(v):
    v = str(v).strip()
    if ":" in v:
        parts = [float(p) for p in v.split(":")]
        t = 0.0
        for p in parts:
            t = t * 60 + p
        return t
    return float(v)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", help="source video file (already downloaded, see fetch.py)")
    ap.add_argument("--start", required=True, help="start time: 9:00, 1:09:00, or seconds")
    ap.add_argument("--end", required=True, help="end time, same formats")
    ap.add_argument("--out", required=True)
    ap.add_argument("--hook", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--caption", default="")
    ap.add_argument("--reframe", default="crop", choices=["crop", "center", "fit"])
    ap.add_argument("--focus-x", type=float, default=0.5)
    ap.add_argument("--transcript", default=None, help="transcript.json with ABSOLUTE timings")
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args()

    start, end = parse_time(a.start), parse_time(a.end)
    if end <= start:
        print(f"End ({end}) must be after start ({start}).", file=sys.stderr)
        sys.exit(1)
    dur = end - start
    if dur > 180:
        print(f"WARNING: this cut is {dur:.0f} seconds. Shorts / Reels / TikTok clips are normally 3 minutes at most, and this skill is tuned for 25 to 60 seconds.", file=sys.stderr)

    os.makedirs(a.out, exist_ok=True)
    clips_path = os.path.join(a.out, "clips.json")
    spec = {
        "video": os.path.abspath(a.video),
        "style": {"accent": "#FFD43B", "words_per_line": 3, "hook": bool(a.hook)},
        "clips": [{"id": "01", "start": start, "end": end, "hook": a.hook,
                   "title": a.title, "caption": a.caption,
                   "reframe": a.reframe, "focus_x": a.focus_x}],
    }
    with open(clips_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=1)
    print(f"Cutting {a.start} - {a.end} ({dur:.0f} seconds) from {a.video}")

    cmd = [sys.executable, os.path.join(HERE, "make_clips.py"), clips_path, "--out", a.out]
    if a.transcript:
        cmd += ["--transcript", a.transcript]
    if a.preview:
        cmd += ["--preview"]
    r = subprocess.run(cmd)
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
