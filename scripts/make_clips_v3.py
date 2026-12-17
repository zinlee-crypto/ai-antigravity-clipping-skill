#!/usr/bin/env python3
"""JOYBOY v3 style renderer (ffmpeg/ASS/Pillow implementation).

Usage:
  make_clips_v3.py clips.json --transcript work/transcript.json --out out/
  make_clips_v3.py clips.json --transcript work/transcript.json --out out/ --dry-run

Layout (1080x1920):
  - Top black HOOK bar (3-5 words, persistent), small campaign pill +
    handle directly under it.
  - Foreground: tight crop that excludes the source livestream overlay
    strip (bottom ~20% of the source), zooming OUT over the first 5s
    (scale eval=frame, smoothstep) around a clamped focus point.
  - Background: the same video, blurred + darkened (replaces black bar).
  - Captions: ONE word at a time, screen centre, spring-pop scale via ASS
    \\t transforms, white / neon-yellow, thick black stroke.
  - Audio: original dialogue loudnorm'd; synthesised licence-free phonk
    bed underneath, quieter opening, deep sidechain ducking under speech.

Honest stack note: this is NOT Remotion/MediaPipe. There is no live face
tracker (static clamped focus + zoom-out), no scene detection, and the
phonk is synthesised sample-by-sample in Python (stdlib only). Captions
come from the supplied word-timed transcript.
"""
import argparse, json, math, os, random, struct, subprocess, sys, wave

W, H = 1080, 1920
FG_Y, FG_H = 0, 1512              # sample: video 0..1512, black below
OVERLAY_FRAC = 0.20               # source bottom strip to exclude
ZOOM_START, ZOOM_SECS = 1.30, 5.0
NEON_YELLOW = "&H0000F5FF"        # ASS BGR: FF F5 00
EMPHASIS = {"creepy", "armpits", "following", "running", "standing",
            "santa", "freecash", "never", "stop", "froze", "burning"}

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-3000:], file=sys.stderr)
        raise SystemExit(f"command failed: {' '.join(cmd[:4])} ...")
    return r

def probe(path):
    out = run(["ffprobe", "-v", "quiet", "-print_format", "json",
               "-show_streams", path]).stdout
    d = json.loads(out)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    num, den = v.get("avg_frame_rate", "30/1").split("/")
    fps = float(num) / float(den) if float(den) else 30.0
    return int(v["width"]), int(v["height"]), fps

def ass_time(t):
    t = max(t, 0.0)
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"

def build_ass(clip, words, path):
    """One-word centre captions with spring-pop scale."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,DejaVu Sans,132,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,8,0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    cw = [w for w in words
          if w["end"] > clip["start"] and w["start"] < clip["end"]]
    events = []
    for i, w in enumerate(cw):
        txt = w["word"].strip().strip(".,!?").upper()
        if not txt:
            continue
        txt = txt.replace("\\", "").replace("{", "").replace("}", "")
        start = max(w["start"] - clip["start"], 0.0)
        nxt = cw[i + 1]["start"] - clip["start"] if i + 1 < len(cw) \
            else w["end"] - clip["start"]
        # hold the word until the next one, but hide during long pauses
        end = min(nxt, w["end"] - clip["start"] + 0.45)
        end = max(end, start + 0.12)
        # sample: mostly white, emphasis yellow, occasional green/red
        if txt.lower() in EMPHASIS:
            colour = NEON_YELLOW
        elif i % 11 == 10:
            colour = "&H000000FF"      # red (ASS BGR)
        elif i % 7 == 6:
            colour = "&H0000FF00"      # green
        else:
            colour = "&H00FFFFFF"
        pop = (r"{\an5\pos(540,1080)\fscx55\fscy55"
               r"\t(0,110,\fscx118\fscy118)\t(110,230,\fscx100\fscy100)"
               r"\c" + colour + r"}")
        events.append(
            f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Word,,0,0,0,,"
            f"{pop}{txt}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")

def _font(size):
    from PIL import ImageFont
    for cand in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(cand):
            return ImageFont.truetype(cand, size)
    return ImageFont.load_default()

def build_hook_bar(path, hook):
    """Full-width black top bar with the 3-5 word hook, caps, centred."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (W, 200), (0, 0, 0, 255))
    d = ImageDraw.Draw(img)
    text = hook.upper()
    size = 76
    while size > 40 and d.textlength(text, font=_font(size)) > W - 90:
        size -= 4
    d.text((W / 2, 100), text, font=_font(size),
           fill=(255, 255, 255, 255), anchor="mm")
    img.save(path)
    return path

def build_pill(path, campaign="Freecash Christmas Express",
               handle="@mozardclips"):
    """Sample pill: tree + campaign only, top-centre, persistent.
    Handle lives in the bottom black bar (build_bottom), not here."""
    from PIL import Image, ImageDraw
    font = _font(36)
    text = campaign
    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    tw = ImageDraw.Draw(tmp).textlength(text, font=font)
    w, h = int(tw) + 120, 76
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2,
                        fill=(16, 16, 16, 225))
    cx = 46
    for half, top in [(22, 12), (17, 26), (12, 40)]:
        d.polygon([(cx - half, top + 19), (cx + half, top + 19), (cx, top)],
                  fill=(34, 197, 94, 255))
    d.rectangle([cx - 3, 60, cx + 3, 70], fill=(146, 64, 14, 255))
    d.text((82, h / 2), text, font=font, fill=(255, 255, 255, 255),
           anchor="lm")
    img.save(path)
    return path

def build_bottom(path, handle="@mozardclips"):
    """Sample bottom: video fades to black at y~1512, handle centred
    in the black bar (sample handle bbox y 1763-1800)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(1440, FG_H):
        a = int(255 * (y - 1440) / (FG_H - 1440))
        d.line([(0, y), (W, y)], fill=(0, 0, 0, a))
    d.rectangle([0, FG_H, W, H], fill=(0, 0, 0, 255))
    d.text((W / 2, 1780), handle, font=_font(44),
           fill=(255, 255, 255, 255), anchor="mm")
    img.save(path)
    return path

def synth_phonk(path, dur, bpm=142):
    """Licence-free phonk bed, synthesised from scratch (no samples).

    Half-time kick + 808 bass (F minor), offbeat hats, snare, cowbell
    pattern and a detuned dark bell line. Written as 44.1kHz mono WAV;
    level/ducking is applied later in the ffmpeg graph.
    """
    sr = 44100
    n = int(dur * sr)
    buf = [0.0] * n
    beat = 60.0 / bpm
    rnd = random.Random(7)

    def add(start, samples, gain):
        i0 = int(start * sr)
        for j, s in enumerate(samples):
            k = i0 + j
            if 0 <= k < n:
                buf[k] += s * gain

    def kick():
        m = int(0.28 * sr)
        return [math.sin(2 * math.pi * (42 + 90 * math.exp(-t * 30)) * t)
                * math.exp(-t * 14) for t in (i / sr for i in range(m))]

    def bass(freq, length):
        m = int(length * sr)
        return [math.sin(2 * math.pi * freq * t) * math.exp(-t * 3.2)
                + 0.25 * math.sin(4 * math.pi * freq * t) * math.exp(-t * 6)
                for t in (i / sr for i in range(m))]

    def hat(open_=False):
        m = int((0.16 if open_ else 0.045) * sr)
        out, prev = [], 0.0
        for i in range(m):
            x = rnd.uniform(-1, 1)
            out.append((x - prev) * math.exp(-(i / sr) * (28 if open_ else 90)))
            prev = x
        return out

    def snare():
        m = int(0.16 * sr)
        return [(rnd.uniform(-1, 1) * 0.7
                 + 0.5 * math.sin(2 * math.pi * 190 * t))
                * math.exp(-t * 26) for t in (i / sr for i in range(m))]

    def cowbell(freq=587.0):
        m = int(0.22 * sr)
        return [(math.sin(2 * math.pi * freq * t)
                 + 0.6 * math.sin(2 * math.pi * freq * 1.48 * t))
                * math.exp(-t * 18) for t in (i / sr for i in range(m))]

    def bell(freq):
        m = int(0.5 * sr)
        return [(math.sin(2 * math.pi * freq * t)
                 + 0.4 * math.sin(2 * math.pi * freq * 2.76 * t)
                 + 0.15 * math.sin(2 * math.pi * freq * 5.4 * t))
                * math.exp(-t * 7) for t in (i / sr for i in range(m))]

    # F minor: F Ab C Eb. 808 roots per bar, bell line above.
    roots = [43.65, 43.65, 51.91, 38.89]          # F1 F1 Ab1 Eb1
    line = [349.23, 0, 415.30, 0, 523.25, 0, 415.30, 311.13,
            349.23, 0, 311.13, 0, 261.63, 0, 311.13, 0]
    bar = 0
    t = 0.0
    while t < dur:
        root = roots[bar % len(roots)]
        for b in range(4):                          # half-time kick 1 & 3.5
            if b in (0, 2):
                add(t + b * beat, kick(), 0.95)
                add(t + b * beat, bass(root, beat * 1.8), 0.8)
            if b == 3:
                add(t + (b + 0.5) * beat, kick(), 0.7)
                add(t + (b + 0.5) * beat, bass(root * 1.5, beat), 0.55)
            if b in (1, 3):
                add(t + b * beat, snare(), 0.5)
            for eighth in range(2):
                tt = t + (b + eighth * 0.5) * beat
                add(tt, hat(open_=(b == 3 and eighth == 1)), 0.20)
                if eighth == 1:
                    add(tt, cowbell(), 0.16)
        for step in range(16):
            f = line[(bar * 16 + step) % len(line)]
            if f:
                add(t + step * beat / 4, bell(f), 0.20)
        t += 4 * beat
        bar += 1

    peak = max(1e-6, max(abs(x) for x in buf))
    scale = 0.82 / peak
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(b"".join(
            struct.pack("<h", int(max(-1, min(1, x * scale)) * 32767))
            for x in buf))
    return path

def video_filter(clip, sw, sh, ass_path, hook_png, pill_png, bottom_png):
    focus_x = float(clip.get("focus_x", 0.55))
    focus_y = float(clip.get("focus_y", 0.40))
    usable_h = int(sh * (1 - OVERLAY_FRAC))          # overlay cropped out
    crop_h = usable_h - usable_h % 2
    crop_w = int(crop_h * W / FG_H); crop_w -= crop_w % 2
    cx = min(max(focus_x * sw, crop_w / 2), sw - crop_w / 2)
    cy = min(max(focus_y * sh, crop_h / 2), crop_h / 2 + (usable_h - crop_h))
    x0 = int(min(max(cx - crop_w / 2, 0), sw - crop_w))
    y0 = int(min(max(cy - crop_h / 2, 0), usable_h - crop_h))
    # zoom-out: foreground scaled 1.16x -> 1.0x over 5s (smoothstep),
    # centre-cropped to the fixed FG window => headroom opens up.
    p = f"min(t/{ZOOM_SECS},1)"
    ease = f"({p}*{p}*(3-2*{p}))"
    z = f"({ZOOM_START}-{ZOOM_START - 1:.2f}*{ease})"
    # sample layout: full-width video 0..1512 on a black canvas,
    # fade to black + handle bar below; NO blurred background,
    # NO top hook bar (hook stays metadata/title only).
    vf = (
        f"color=black:s={W}x{H}:r=30[bg2];"
        f"[0:v]crop={crop_w}:{crop_h}:{x0}:{y0},"
        f"scale=w='trunc({W}*{z}/2)*2':h='trunc({FG_H}*{z}/2)*2':eval=frame,"
        f"crop={W}:{FG_H}[fg2];"
        f"[bg2][fg2]overlay=0:{FG_Y}:shortest=1[base]"
    )
    def esc(p):
        return p.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    vf += (f";movie='{esc(bottom_png)}'[bottom];"
           f"[base][bottom]overlay=0:0[b1];"
           f"movie='{esc(pill_png)}'[pill];"
           f"[b1][pill]overlay=(W-w)/2:48[b2]")
    if ass_path:
        vf += f";[b2]ass='{esc(ass_path)}'[vout]"
    else:
        vf += ";[b2]null[vout]"
    return vf

def audio_filter(dur):
    """Dialogue (input 0) loudnorm'd; phonk (input 1) ducked under it.

    Both sidechaincompress inputs are forced to an explicit format
    (48 kHz, fltp, stereo layout) first: the phonk WAV is mono and
    loudnorm upsamples dialogue to 192 kHz, so without this the
    sidechain input has no channel layout and format negotiation
    fails ("No channel layout for input 1", Actions run #1).
    """
    fmt = ("aresample=48000:out_channel_layout=stereo,"
           "aformat=sample_fmts=fltp:channel_layouts=stereo")
    return (
        "[0:a]highpass=f=80,loudnorm=I=-15:TP=-1.5:LRA=11,"
        f"{fmt},asplit=2[dlg][side];"
        # quieter opening (first 2s at 35%), then full bed level
        "[1:a]volume='if(lt(t,2),0.16,0.46)':eval=frame,"
        f"lowpass=f=9000,{fmt}[mus];"
        "[mus][side]sidechaincompress=threshold=0.015:ratio=14:"
        "attack=4:release=280:makeup=1[ducked];"
        "[dlg][ducked]amix=inputs=2:duration=first:dropout_transition=0,"
        "loudnorm=I=-14:TP=-1:LRA=11,aresample=48000,"
        f"afade=t=in:st=0:d=0.01,afade=t=out:st={max(dur - 0.05, 0):.2f}:d=0.05[aout]"
    )

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clips")
    ap.add_argument("--transcript", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default=None)
    ap.add_argument("--dry-run", action="store_true",
                    help="print filter graphs + write ASS/PNG/phonk, no render")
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
    sw, sh, fps = probe(video)
    manifest = {"source": os.path.basename(video), "style": "joyboy-v3-ffmpeg",
                "clips": []}
    previews = []

    for clip in spec["clips"]:
        cid = str(clip["id"])
        if a.only and cid != a.only:
            continue
        dur = float(clip["end"]) - float(clip["start"])
        warnings = []
        if dur < 14 or dur > 20:
            warnings.append(f"clip is {dur:.1f}s - v3 requires 14-20 seconds")
        hook = clip.get("hook", "")
        if not 3 <= len(hook.split()) <= 5:
            warnings.append(f"hook '{hook}' is not 3-5 words")
        ass_path = os.path.abspath(os.path.join(a.out, f".clip-{cid}.ass"))
        build_ass(clip, words, ass_path)
        hook_png = os.path.abspath(build_hook_bar(
            os.path.join(a.out, f".hook-{cid}.png"), hook))
        pill_png = os.path.abspath(build_pill(
            os.path.join(a.out, f".pill-{cid}.png"),
            style.get("campaign", "Freecash Christmas Express"),
            style.get("handle", "@mozardclips")))
        bottom_png = os.path.abspath(build_bottom(
            os.path.join(a.out, f".bottom-{cid}.png"),
            style.get("handle", "@mozardclips")))
        phonk = os.path.abspath(synth_phonk(
            os.path.join(a.out, f".phonk-{cid}.wav"), dur + 0.5))
        vf = video_filter(clip, sw, sh, ass_path, hook_png, pill_png, bottom_png)
        af = audio_filter(dur)
        if a.dry_run:
            print(f"clip {cid} dur={dur:.1f}s warnings={warnings}")
            print("VF:", vf)
            print("AF:", af)
            continue
        out_file = os.path.join(a.out, f"clip-{cid}.mp4")
        run(["ffmpeg", "-y", "-ss", str(clip["start"]), "-i", video,
             "-i", phonk,
             "-filter_complex", vf + ";" + af,
             "-map", "[vout]", "-map", "[aout]", "-t", str(dur),
             "-c:v", "libx264", "-profile:v", "high", "-preset", "medium",
             "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps),
             "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart",
             out_file])
        # QA frames for visual check (0/1/3/5/10s + near end)
        for qt in [0, 1, 3, 5, 10, max(dur - 0.6, 0)]:
            fp = os.path.join(a.out, f"qa-{cid}-{qt:g}s.jpg")
            run(["ffmpeg", "-y", "-ss", str(qt), "-i", out_file,
                 "-frames:v", "1", "-vf", "scale=270:480", fp])
            previews.append(fp)
        manifest["clips"].append({
            "id": cid, "file": os.path.basename(out_file),
            "duration_s": round(dur, 1),
            "size_bytes": os.path.getsize(out_file), "hook": hook,
            "title": clip.get("title", ""), "caption": clip.get("caption", ""),
            "warnings": warnings})
        print(f"rendered {cid}: {out_file} ({dur:.1f}s) warnings={warnings}")

    if previews:
        from PIL import Image
        imgs = [Image.open(p) for p in previews if os.path.exists(p)]
        sheet = Image.new("RGB", (270 * len(imgs), 480), "black")
        for j, im in enumerate(imgs):
            sheet.paste(im.resize((270, 480)), (270 * j, 0))
        sheet.save(os.path.join(a.out, "contact-sheet.jpg"), quality=88)
        print("contact sheet:", os.path.join(a.out, "contact-sheet.jpg"))
    if not a.dry_run:
        with open(os.path.join(a.out, "manifest.json"), "w",
                  encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=1)
        print("manifest:", os.path.join(a.out, "manifest.json"))

if __name__ == "__main__":
    main()
