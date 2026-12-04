#!/usr/bin/env python3
"""Download a video from a link the user gives (YouTube and other sites
yt-dlp supports), plus ONE subtitle track when the site has one.

Usage:
  fetch.py "https://www.youtube.com/watch?v=..." --project projects/<name>/
  fetch.py "https://..." --project projects/<name>/ --sub-lang id,en

Writes into the project folder:
  source.mp4            the video (best mp4 up to 1080p, merged with ffmpeg)
  work/captions.<lang>.vtt   manual or auto subtitles, when available
  work/video-info.json  title, duration, uploader, webpage_url

The video is downloaded FIRST and on its own. Subtitles are a separate,
best-effort step afterwards: if the site refuses them (for example a 429),
the download still succeeds and the agent transcribes the audio instead.
Only one subtitle language is fetched - the first requested language that
exists, manual subtitles before auto captions - so the site is not asked
for a pile of auto-translated variants.

yt-dlp is required: scripts/setup.sh installs it into the skill venv.
Only download videos the user has the right to clip - the agent asks first.
"""
import argparse, json, os, shutil, subprocess, sys

def find_ytdlp():
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        return None

def pick_subtitle(info, wanted):
    """Return (language, is_auto) for the best single subtitle track, or None."""
    manual = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}
    for lang in wanted:
        for table, is_auto in ((manual, False), (auto, True)):
            if lang in table:
                return lang, is_auto
            if lang + "-orig" in table:
                return lang + "-orig", is_auto
            starts = sorted(k for k in table if k.startswith(lang + "-"))
            if starts:
                return starts[0], is_auto
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--project", required=True, help="project folder, e.g. projects/<name>/")
    ap.add_argument("--sub-lang", default="id,en", help="subtitle languages in order of preference, comma separated")
    ap.add_argument("--max-height", type=int, default=1080)
    a = ap.parse_args()

    ytdlp = find_ytdlp()
    if not ytdlp:
        print("yt-dlp is MISSING. Install it with bash scripts/setup.sh (or: python3 -m pip install yt-dlp)", file=sys.stderr)
        sys.exit(2)

    work = os.path.join(a.project, "work")
    os.makedirs(work, exist_ok=True)
    out_tmpl = os.path.join(a.project, "source.%(ext)s")

    # info first, so the agent can report title and duration before downloading
    r = subprocess.run(ytdlp + ["-j", "--no-playlist", a.url], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-1500:], file=sys.stderr)
        sys.exit(1)
    info = json.loads(r.stdout)
    keep = {k: info.get(k) for k in ("title", "duration", "uploader", "webpage_url")}
    with open(os.path.join(work, "video-info.json"), "w", encoding="utf-8") as f:
        json.dump(keep, f, ensure_ascii=False, indent=1)
    print(f"Title: {keep['title']}")
    if keep["duration"]:
        m, s = divmod(int(keep["duration"]), 60)
        print(f"Duration: {m}:{s:02d} ({keep['duration']} seconds)")

    # step 1: the video itself, no subtitles in this call
    fmt = (f"bestvideo[height<={a.max_height}][ext=mp4]+bestaudio[ext=m4a]/"
           f"best[height<={a.max_height}][ext=mp4]/best")
    r = subprocess.run(ytdlp + ["-f", fmt, "--merge-output-format", "mp4",
                                "-o", out_tmpl, "--no-playlist", a.url])
    if r.returncode != 0:
        sys.exit(r.returncode)
    video = os.path.join(a.project, "source.mp4")
    if not os.path.exists(video):
        for name in os.listdir(a.project):
            if name.startswith("source."):
                src = os.path.join(a.project, name)
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-c", "copy", video])
                if src != video and os.path.exists(video):
                    os.remove(src)
                break
    print("Video:", video)

    # step 2 (best effort): one subtitle track
    wanted = [x.strip() for x in a.sub_lang.split(",") if x.strip()]
    pick = pick_subtitle(info, wanted)
    if not pick:
        print("Subtitles: none available for", a.sub_lang, "- transcribe the audio instead (transcribe.py)")
        return
    lang, is_auto = pick
    flag = "--write-auto-subs" if is_auto else "--write-subs"
    r = subprocess.run(ytdlp + ["--skip-download", "--write-subs", flag,
                                "--sub-langs", lang, "--sub-format", "vtt",
                                "-o", out_tmpl, "--no-playlist", a.url])
    moved = []
    for name in os.listdir(a.project):
        if name.startswith("source.") and name.endswith(".vtt"):
            dest = "captions" + name[len("source"):]
            shutil.move(os.path.join(a.project, name), os.path.join(work, dest))
            moved.append(dest)
    if r.returncode == 0 and moved:
        print("Subtitles:", ", ".join(moved))
    else:
        print("Subtitles: the site refused them this time - transcribe the audio instead (transcribe.py)")

if __name__ == "__main__":
    main()
