#!/usr/bin/env python3
"""Render vertical shorts from a clips.json edit list.

Usage:
  make_clips.py clips.json --transcript work/transcript.json --out out/
  make_clips.py clips.json --transcript work/transcript.json --out out/ --preview
  make_clips.py clips.json --out out/ --only 02

Captions are built from the transcript's word timings into an ASS file and
burned with ffmpeg's ass filter (libass). Without a transcript, only the
hook line is drawn. See references/output-specs.md for the clips.json format.
"""
import argparse, json, os, re, subprocess, sys

W, H = 1080, 1920
TRAILING_WORDS = {"the", "a", "an", "of", "to"}

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2000:], file=sys.stderr)
        raise SystemExit(f"command failed: {' '.join(cmd[:4])} ...")
    return r

def probe(path):
    out = run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", path]).stdout
    d = json.loads(out)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    num, den = v.get("avg_frame_rate", "30/1").split("/")
    fps = float(num) / float(den) if float(den) else 30.0
    return int(v["width"]), int(v["height"]), fps

def ass_time(t):
    t = max(t, 0.0)
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"

def build_ass(clip, words, style, path):
    accent = style.get("accent", "#FFD43B").lstrip("#")
    accent_ass = f"&H00{accent[4:6]}{accent[2:4]}{accent[0:2]}"  # AABBGGRR from #RRGGBB
    per_line = int(style.get("words_per_line", 3))
    upper = bool(style.get("uppercase", False))
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,88,&H00FFFFFF,{accent_ass},&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,8,0,2,50,50,300,1
Style: Hook,DejaVu Sans,76,&H0000E5FF,&H0000E5FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,9,0,8,50,50,215,1
Style: WM,DejaVu Sans,46,&H00FFFFFF,&H00FFFFFF,&H80141414,&H80141414,-1,0,0,0,100,100,0,0,3,16,0,8,60,60,80,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    dur = clip["end"] - clip["start"]
    # word groups inside this clip
    cw = [w for w in words if w["end"] > clip["start"] and w["start"] < clip["end"]]
    groups, cur = [], []
    for w in cw:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            prev = cur[-1]["word"].strip()
            if len(cur) >= per_line or gap > 0.35 or prev.endswith((".", "!", "?", ",")):
                groups.append(cur); cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    # never end a group on an article/preposition when more words follow:
    # move that ONE word to the next group (checking once, not in a loop,
    # so the group before it does not get stripped word by word)
    fixed = []
    for i, g in enumerate(groups):
        if len(g) > 1 and i + 1 < len(groups) and g[-1]["word"].strip(".,!?").lower() in TRAILING_WORDS:
            groups[i + 1].insert(0, g.pop())
        fixed.append(g)
    for g in fixed:
        parts = []
        for w in g:
            txt = w["word"].strip()
            if upper:
                txt = txt.upper()
            txt = txt.replace("\\", "").replace("{", "").replace("}", "")
            parts.append(txt)
        # karaoke: white bold group, the word being spoken turns yellow,
        # synced word by word from the transcript timings.
        for i, w in enumerate(g):
            start = max(w["start"] - clip["start"], 0.0)
            nxt = g[i + 1]["start"] if i + 1 < len(g) else w["end"]
            end = max(nxt - clip["start"], start + 0.05)
            line = " ".join(
                ("{\\c&H0000E5FF&}" + t + "{\\c&H00FFFFFF&}") if j == i else t
                for j, t in enumerate(parts))
            events.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Cap,,0,0,0,,{line}")
    # watermark pill is drawn as a PNG and overlaid in video_filter;
    # ASS text cannot render the tree emoji on the runner (tofu box).
    if style.get("hook", True) and clip.get("hook"):
        hook = clip["hook"].upper().replace("{", "").replace("}", "")
        events.append(f"Dialogue: 1,{ass_time(0)},{ass_time(min(3.0, dur))},Hook,,0,0,0,,{hook}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")

def build_pill(path, text="Freecash Christmas Express"):
    """Dark rounded pill with a drawn green tree + white bold text."""
    from PIL import Image, ImageDraw, ImageFont
    font = None
    for cand in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(cand):
            font = ImageFont.truetype(cand, 46); break
    if font is None:
        font = ImageFont.load_default()
    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    tw = ImageDraw.Draw(tmp).textlength(text, font=font)
    w, h = int(tw) + 150, 92
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=(20, 20, 20, 215))
    cx = 52
    for i, (half, top) in enumerate([(26, 14), (20, 30), (14, 46)]):
        d.polygon([(cx - half, top + 22), (cx + half, top + 22), (cx, top)], fill=(34, 197, 94, 255))
    d.rectangle([cx - 4, 68, cx + 4, 80], fill=(146, 64, 14, 255))
    d.text((92, h / 2), text, font=font, fill=(255, 255, 255, 255), anchor="lm")
    img.save(path)
    return path


def video_filter(clip, sw, sh, ass_path, pill_path=None):
    mode = clip.get("reframe", "crop")
    focus = float(clip.get("focus_x", 0.5))
    if mode == "fit":
        vf = (f"[0:v]split=2[bg][fg];"
              f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"gblur=sigma=40,eq=brightness=-0.25[bg2];"
              f"[fg]scale={W}:-2[fg2];"
              f"[bg2][fg2]overlay=(W-w)/2:(H-h)/2[base]")
    else:
        ratio = 9 / 16
        if sw / sh > ratio:  # landscape: crop width
            cw = int(sh * ratio); cw -= cw % 2
            ch = sh
            x = int(max(0, min(sw - cw, focus * (sw - cw))))
            y = 0
        else:  # portrait / square: crop height
            cw = sw
            ch = int(sw / ratio); ch -= ch % 2
            if ch > sh:
                ch, cw = sh, int(sh * ratio); cw -= cw % 2
                x = int(max(0, min(sw - cw, focus * (sw - cw)))); y = 0
            else:
                x, y = 0, (sh - ch) // 2
        vf = f"[0:v]crop={cw}:{ch}:{x}:{y},scale={W}:{H}[base]"
    # black bar over the bottom strip so the source livestream overlay
    # (gift goal / city ticker) never shows; captions render above it.
    vf += f";[base]drawbox=x=0:y={H-480}:w={W}:h=480:color=black@0.92:t=fill[bar]"
    if pill_path:
        escp = pill_path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
        vf += f";movie='{escp}'[pill];[bar][pill]overlay=(W-w)/2:64[barp]"
        bar_label = "barp"
    else:
        bar_label = "bar"
    if ass_path:
        esc = ass_path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
        vf += f";[{bar_label}]ass='{esc}'[vout]"
    else:
        vf += f";[{bar_label}]null[vout]"
    return vf

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clips")
    ap.add_argument("--transcript", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--preview", action="store_true", help="only write preview-XX.jpg frames, no renders")
    ap.add_argument("--only", default=None, help="render only this clip id")
    ap.add_argument("--best", action="store_true", help="slower, slightly smaller encode")
    a = ap.parse_args()

    base = os.path.dirname(os.path.abspath(a.clips))
    spec = json.load(open(a.clips, encoding="utf-8"))
    video = spec["video"]
    if not os.path.isabs(video):
        video = os.path.join(base, video)
    style = spec.get("style", {})
    words = []
    if a.transcript and os.path.exists(a.transcript):
        words = json.load(open(a.transcript, encoding="utf-8")).get("words", [])
    os.makedirs(a.out, exist_ok=True)
    pill_path = None
    if style.get("watermark", True):
        pill_path = os.path.abspath(build_pill(os.path.join(a.out, ".pill.png")))
    sw, sh, fps = probe(video)
    manifest = {"source": os.path.basename(video), "clips": []}
    previews = []

    for clip in spec["clips"]:
        cid = str(clip["id"])
        if a.only and cid != a.only:
            continue
        dur = float(clip["end"]) - float(clip["start"])
        ass_path = None
        tmp_ass = os.path.join(a.out, f".clip-{cid}.ass")
        if words or clip.get("hook"):
            build_ass(clip, words, style, tmp_ass)
            ass_path = os.path.abspath(tmp_ass)
        vf = video_filter(clip, sw, sh, ass_path, pill_path)

        if a.preview:
            frames = []
            for j, frac in enumerate([0.05, 0.5, 0.95]):
                fp = os.path.join(a.out, f".prev-{cid}-{j}.jpg")
                run(["ffmpeg", "-y", "-ss", str(clip["start"] + dur * frac), "-i", video,
                     "-filter_complex", vf + ";[vout]scale=360:640[vprev]",
                     "-map", "[vprev]", "-frames:v", "1", fp])
                frames.append(fp)
            from PIL import Image
            imgs = [Image.open(f) for f in frames]
            sheet = Image.new("RGB", (360 * len(imgs), 640), "black")
            for j, im in enumerate(imgs):
                sheet.paste(im, (360 * j, 0))
            pv = os.path.join(a.out, f"preview-{cid}.jpg")
            sheet.save(pv, quality=88)
            previews.append(pv)
            for f in frames:
                os.remove(f)
            print(f"preview {cid}: {pv}")
            continue

        out_file = os.path.join(a.out, f"clip-{cid}.mp4")
        preset = "slow" if a.best else "medium"
        run(["ffmpeg", "-y", "-ss", str(clip["start"]), "-i", video,
             "-filter_complex", vf + f";[0:a]highpass=f=80,loudnorm=I=-14:TP=-1:LRA=11,"
             f"afade=t=in:st=0:d=0.01,afade=t=out:st={max(dur - 0.02, 0):.2f}:d=0.01[aout]",
             "-map", "[vout]", "-map", "[aout]", "-t", str(dur),
             "-c:v", "libx264", "-profile:v", "high", "-preset", preset, "-crf", "18",
             "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-ar", "48000",
             "-movflags", "+faststart", out_file])
        # contact-sheet frame from the rendered clip
        fp = os.path.join(a.out, f".sheet-{cid}.jpg")
        run(["ffmpeg", "-y", "-ss", "1", "-i", out_file, "-frames:v", "1", "-vf", "scale=270:480", fp])
        previews.append(fp)
        warnings = []
        if dur < 14 or dur > 23:
            warnings.append(f"clip is {dur:.1f}s - Freecash style requires 14-23 seconds")
        manifest["clips"].append({
            "id": cid, "file": os.path.basename(out_file), "duration_s": round(dur, 1),
            "size_bytes": os.path.getsize(out_file), "hook": clip.get("hook", ""),
            "title": clip.get("title", ""), "caption": clip.get("caption", ""),
            "warnings": warnings})
        print(f"rendered {cid}: {out_file} ({dur:.1f}s)")

    if previews:
        from PIL import Image
        imgs = [Image.open(p) for p in previews if os.path.exists(p)]
        if imgs:
            w0, h0 = imgs[0].size
            sheet = Image.new("RGB", (w0 * len(imgs), h0), "black")
            for j, im in enumerate(imgs):
                sheet.paste(im.resize((w0, h0)), (w0 * j, 0))
            sheet.save(os.path.join(a.out, "contact-sheet.jpg"), quality=88)
            print("contact sheet:", os.path.join(a.out, "contact-sheet.jpg"))
        for p in previews:
            if os.path.basename(p).startswith(".sheet-"):
                os.remove(p)
    if not a.preview:
        with open(os.path.join(a.out, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=1)
        print("manifest:", os.path.join(a.out, "manifest.json"))

if __name__ == "__main__":
    main()
