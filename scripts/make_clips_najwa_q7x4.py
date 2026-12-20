#!/usr/bin/env python3
"""BLUEPRINT HUMAN-STYLE Jokowi v4 renderer (turunan JOYBOY v3) (ffmpeg/ASS/Pillow implementation).

Usage:
  make_clips_v4.py clips.json --transcript work/transcript.json --out out/
  make_clips_v4.py clips.json --transcript work/transcript.json --out out/ --dry-run

Layout (1080x1920):
  - Hook 2-4 lines top (last line neon green) + tree sticker, hard-off
    at 5.5s; campaign pill top-centre persistent; handle in black bar.
  - Foreground crop excludes source overlay strip (bottom ~20%),
    zoom-out 1.15->1.0 over 2s, punch-in to 1.15 at punch_t, pad black
    below y=1512. Outro: 1s peak replay at 0.5x (2s), dark fade-out.
  - Captions: ONE word at a time at chest height (y=1240), spring-pop
    ASS, white thick stroke. No captions during outro replay.
  - Audio: dialogue loudnorm; synthesised licence-free phonk at
    CONSTANT level (no ducking/automation), fade-out last 1s,
    mix loudnorm -14 LUFS TP -1.

Multi-pass (A main / B outro / C audio / D concat+mux): single
filtergraph crashed malloc on GitHub Actions ffmpeg (ubuntu 22.04+24.04).
Hook hard-offs at 5.5s (overlay enable, no alpha fade); outro replay has
no captions (visual only).

Honest stack note: this is NOT Remotion/MediaPipe. There is no live face
tracker (static clamped focus + zoom-out), no scene detection, and the
phonk is synthesised sample-by-sample in Python (stdlib only). Captions
come from the supplied word-timed transcript.
"""
import argparse, json, math, os, random, struct, subprocess, sys, wave

W, H = 1080, 1920
FG_Y, FG_H = 0, 1512              # sample: video 0..1512, black below
OVERLAY_FRAC = 0.20               # source bottom strip to exclude
ZOOM_START, ZOOM_SECS = 1.15, 2.0
PUNCH_ZOOM = 1.15
HOOK_OFF_T = 5.5  # hook hard-off via overlay enable (no alpha fade)
OUTRO_DUR = 2.0  # concat, no xfade: xfade in complex graph crashes old ffmpeg (ubuntu-22.04 malloc corruption)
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
Style: Word,DejaVu Sans,120,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,3,5,40,40,0,1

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
        colour = "&H00FFFFFF"  # v4: putih saja, soft shadow dari style
        pop = (r"{\an5\pos(540,1240)\fscx55\fscy55"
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

def build_hook_overlay(path, hook_lines):
    """Transparent full-canvas hook: 2-4 lines uppercase top area,
    last line neon green, small Pillow Christmas-tree sticker beside it.
    Dark translucent panel behind text for contrast, above face area."""
    from PIL import Image, ImageDraw
    lines = [str(x).upper() for x in (hook_lines or [])][:4]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if not lines:
        img.save(path); return path
    d = ImageDraw.Draw(img)
    size = 84
    while size > 44 and max(d.textlength(x, font=_font(size)) for x in lines) > W - 200:
        size -= 4
    lh = int(size * 1.12)
    top = 150
    panel_h = lh * len(lines) + 36
    d.rounded_rectangle([36, top - 18, W - 36, top - 18 + panel_h],
                        radius=28, fill=(0, 0, 0, 150))
    for i, line in enumerate(lines):
        fill = (57, 255, 20, 255) if i == len(lines) - 1 else (255, 255, 255, 255)
        d.text((W / 2, top + lh * i + lh / 2), line, font=_font(size),
               fill=fill, anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0, 220))
    # small Christmas tree sticker, top-right of panel
    cx, cy = W - 92, top + 6
    for half, ty in [(30, 0), (23, 26), (16, 52)]:
        d.polygon([(cx - half, cy + ty + 34), (cx + half, cy + ty + 34), (cx, cy + ty)],
                  fill=(34, 197, 94, 255), outline=(0, 0, 0, 255))
    d.rectangle([cx - 5, cy + 86, cx + 5, cy + 102], fill=(146, 64, 14, 255))
    d.ellipse([cx - 7, cy - 12, cx + 7, cy + 2], fill=(250, 204, 21, 255))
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

def _crop_geom(clip, sw, sh):
    focus_x = float(clip.get("focus_x", 0.55))
    focus_y = float(clip.get("focus_y", 0.40))
    usable_h = int(sh * (1 - OVERLAY_FRAC))
    crop_h = usable_h - usable_h % 2
    crop_w = int(crop_h * W / FG_H); crop_w -= crop_w % 2
    cx = min(max(focus_x * sw, crop_w / 2), sw - crop_w / 2)
    cy = min(max(focus_y * sh, crop_h / 2), crop_h / 2 + (usable_h - crop_h))
    x0 = int(min(max(cx - crop_w / 2, 0), sw - crop_w))
    y0 = int(min(max(cy - crop_h / 2, 0), usable_h - crop_h))
    return crop_w, crop_h, x0, y0

def _esc(q):
    return q.replace(chr(92), chr(92)*2).replace(":", chr(92)+":").replace(chr(39), chr(92)+chr(39))

def _zoom_expr(clip, dur):
    main_dur = dur - OUTRO_DUR
    punch_t = float(clip.get("punch_t", dur - 3.5))
    punch_t = min(max(punch_t, 2.0), max(main_dur - 0.5, 2.0))
    p = f"min(t/{ZOOM_SECS},1)"
    ease = f"({p}*{p}*(3-2*{p}))"
    zout = f"({ZOOM_START}-{ZOOM_START-1:.2f}*{ease})"
    pp = f"min(max((t-{punch_t:.2f})/0.3,0),1)"
    return f"({zout}+{PUNCH_ZOOM-1:.2f}*{pp}*{pp}*(3-2*{pp}))"

def main_filter(clip, sw, sh, ass_path, hook_png, pill_png, bottom_png, dur):
    """Pass A graph (small, v3-like): crop+eval-zoom, pad, movie overlays
    bottom/pill/hook (hook hard-off at 5.5s via enable, no alpha fade),
    ASS captions. Single input 0, no audio."""
    crop_w, crop_h, x0, y0 = _crop_geom(clip, sw, sh)
    z = _zoom_expr(clip, dur)
    vf = (
        f"color=black:s={W}x{H}:r=30[bg];[0:v]crop={crop_w}:{crop_h}:{x0}:{y0},"
        f"scale=w='trunc({W}*{z}/2)*2':h='trunc({FG_H}*{z}/2)*2':eval=frame,"
        f"crop={W}:{FG_H}[fg];[bg][fg]overlay=0:0:shortest=1,setsar=1,format=yuv420p[base];"
        f"movie='{_esc(bottom_png)}'[bottom];"
        f"[base][bottom]overlay=0:0[b1];"
        f"movie='{_esc(pill_png)}'[pill];"
        f"[b1][pill]overlay=(W-w)/2:48[b2];"
        f"movie='{_esc(hook_png)}'[hook];"
        f"[b2][hook]overlay=0:0:enable='lt(t,5.5)'[b3]"
    )
    if ass_path:
        vf += f";[b3]ass='{_esc(ass_path)}'[vout]"
    else:
        vf += ";[b3]null[vout]"
    return vf

def outro_filter(clip, sw, sh, pill_png, bottom_png):
    """Pass B graph: 1s source slowed 0.5x = 2s replay, constant punch
    zoom, bottom+pill overlays, dark fade-out last 0.6s. No captions
    (visual replay only). Single input 0, no audio."""
    crop_w, crop_h, x0, y0 = _crop_geom(clip, sw, sh)
    vf = (
        f"[0:v]setpts=2.0*(PTS-STARTPTS),fps=30,"
        f"crop={crop_w}:{crop_h}:{x0}:{y0},"
        f"scale={int(W*PUNCH_ZOOM)//2*2}:{int(FG_H*PUNCH_ZOOM)//2*2},"
        f"crop={W}:{FG_H},pad={W}:{H}:0:0:black,setsar=1,format=yuv420p[base];"
        f"movie='{_esc(bottom_png)}'[bottom];"
        f"[base][bottom]overlay=0:0[b1];"
        f"movie='{_esc(pill_png)}'[pill];"
        f"[b1][pill]overlay=(W-w)/2:48[b2];"
        f"[b2]fade=t=out:st={OUTRO_DUR-0.6:.2f}:d=0.6[vout]"
    )
    return vf

def audio_filter(dur):
    """Pass C: dialogue loudnorm; phonk CONSTANT level (no ducking, no
    volume automation), fade-out last 1s; mix loudnorm -14 LUFS TP -1.
    Inputs: 0=dialogue source, 1=phonk wav."""
    fmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    return (
        "[0:a]highpass=f=80,loudnorm=I=-15:TP=-1.5:LRA=11,"
        f"{fmt}[dlg];"
        "[1:a]volume=0.22,lowpass=f=9000,"
        f"afade=t=out:st={max(dur-1.0,0):.3f}:d=1.0,{fmt}[mus];"
        "[dlg][mus]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        "loudnorm=I=-14:TP=-1:LRA=11,aresample=48000[aout]"
    )

def rms_per_second(path):
    """Decode to 16kHz mono PCM, RMS dBFS per whole second + dropout flag."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1",
                        "-ar", "16000", "-f", "s16le", "-"],
                       capture_output=True)
    raw = r.stdout
    sr = 16000
    secs = []
    for i in range(0, len(raw) - sr * 2 + 1, sr * 2):
        chunk = raw[i:i + sr * 2]
        vals = struct.unpack(f"<{len(chunk)//2}h", chunk)
        ms = sum(v * v for v in vals) / max(len(vals), 1)
        secs.append(round(10 * math.log10(ms / 32768**2), 1) if ms > 0 else -99.0)
    mid = secs[1:-1] if len(secs) > 2 else secs
    med = sorted(mid)[len(mid) // 2] if mid else -99.0
    dropout = [i for i, v in enumerate(secs)
               if 0 < i < len(secs) - 1 and v < med - 12]
    return {"rms_db_per_sec": secs, "median_db": med,
            "dropout_seconds": dropout}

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
    manifest = {"source": os.path.basename(video), "style": "blueprint-jokowi-v4-ffmpeg",
                "clips": []}
    previews = []

    for clip in spec["clips"]:
        cid = str(clip["id"])
        if a.only and cid != a.only:
            continue
        dur = float(clip["end"]) - float(clip["start"])
        warnings = []
        if dur < 15 or dur > 22:
            warnings.append(f"clip is {dur:.1f}s - v4 blueprint requires 15-22 seconds")
        hook = clip.get("hook", "")
        hook_lines = clip.get("hook_lines") or ([hook] if hook else [])
        if not 2 <= len(hook_lines) <= 4:
            warnings.append(f"hook_lines has {len(hook_lines)} lines - blueprint requires 2-4")
        ass_path = os.path.abspath(os.path.join(a.out, f".clip-{cid}.ass"))
        build_ass(clip, words, ass_path)
        hook_png = os.path.abspath(build_hook_overlay(
            os.path.join(a.out, f".hook-{cid}.png"), hook_lines))
        pill_png = os.path.abspath(build_pill(
            os.path.join(a.out, f".pill-{cid}.png"),
            style.get("campaign", "Freecash Christmas Express"),
            style.get("handle", "@mozardclips")))
        bottom_png = os.path.abspath(build_bottom(
            os.path.join(a.out, f".bottom-{cid}.png"),
            style.get("handle", "@mozardclips")))
        phonk = os.path.abspath(synth_phonk(
            os.path.join(a.out, f".phonk-{cid}.wav"), dur + 0.5))
        main_dur = dur - OUTRO_DUR
        vf_a = main_filter(clip, sw, sh, ass_path, hook_png, pill_png, bottom_png, dur)
        vf_b = outro_filter(clip, sw, sh, pill_png, bottom_png)
        af = audio_filter(dur)
        if a.dry_run:
            print(f"clip {cid} dur={dur:.1f}s warnings={warnings}")
            print("PASS A VF:", vf_a)
            print("PASS B VF:", vf_b)
            print("PASS C AF:", af)
            continue
        out_file = os.path.join(a.out, f"clip-{cid}.mp4")
        part_a = os.path.abspath(os.path.join(a.out, f".partA-{cid}.mp4"))
        part_b = os.path.abspath(os.path.join(a.out, f".partB-{cid}.mp4"))
        audio_wav = os.path.abspath(os.path.join(a.out, f".audio-{cid}.wav"))
        concat_list = os.path.abspath(os.path.join(a.out, f".concat-{cid}.txt"))
        venc = ["-c:v", "libx264", "-profile:v", "high", "-preset", "medium",
                "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-an"]
        # Pass A: main (dur-2), no audio
        run(["ffmpeg", "-y", "-ss", str(clip["start"]), "-i", video,
             "-filter_complex", vf_a, "-map", "[vout]", "-t", f"{main_dur:.3f}"]
            + venc + [part_a])
        # Pass B: outro replay 2s (1s source at 0.5x), no audio/captions
        replay_ss = max(float(clip["end"]) - 3.5, float(clip["start"]))
        run(["ffmpeg", "-y", "-ss", str(replay_ss), "-t", "1.0", "-i", video,
             "-filter_complex", vf_b, "-map", "[vout]", "-t", f"{OUTRO_DUR:.3f}"]
            + venc + [part_b])
        # Pass C: full-duration audio wav
        run(["ffmpeg", "-y", "-ss", str(clip["start"]), "-t", str(dur), "-i", video,
             "-t", str(dur), "-i", phonk,
             "-filter_complex", af, "-map", "[aout]", "-t", str(dur),
             "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", audio_wav])
        # Pass D: concat demuxer (A/B identical encode params -> copy) + mux
        with open(concat_list, "w", encoding="utf-8") as f:
            f.write(f"file '{part_a}'\nfile '{part_b}'\n")
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
             "-i", audio_wav, "-map", "0:v", "-map", "1:a", "-t", str(dur),
             "-c:v", "copy", "-c:a", "aac", "-ar", "48000",
             "-movflags", "+faststart", out_file])
        # QA frames for visual check (0/1/3/5/10s + near end)
        for qt in [0, 0.5, 1, 2, 3, 5, max(dur - 0.3, 0)]:
            fp = os.path.join(a.out, f"qa-{cid}-{qt:g}s.jpg")
            run(["ffmpeg", "-y", "-ss", str(qt), "-i", out_file,
                 "-frames:v", "1", "-vf", "scale=270:480", fp])
            previews.append(fp)
        manifest["clips"].append({
            "id": cid, "file": os.path.basename(out_file),
            "duration_s": round(dur, 1),
            "size_bytes": os.path.getsize(out_file), "hook": hook,
            "hook_lines": hook_lines,
            "punch_t": clip.get("punch_t", round(dur - 3.5, 2)),
            "audio_qa": rms_per_second(out_file),
            "title": clip.get("title", ""), "caption": clip.get("caption", ""),
            "warnings": warnings,
            "notes": "multi-pass A/B/C/D; hook hard-off 5.5s; outro replay no captions"})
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
