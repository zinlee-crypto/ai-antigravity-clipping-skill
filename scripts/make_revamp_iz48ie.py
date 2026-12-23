#!/usr/bin/env python3
"""REVAMP stock renderer (8 klip, multi-clip), gaya Nuwa (ffmpeg + ASS + Pillow).

Layout 1080x1920:
  - Panel atas hitam (0..500): pil hijau channel kiri atas, label
    kampanye kanan atas, hook besar 3 baris (baris tengah kuning di
    kotak merah). Hook tidak menutupi wajah (panel terpisah).
  - Video tengah (500..1500) dibingkai garis merah di atas, hijau di
    bawah. Crop membuang strip overlay bawah source (nominal dll).
    Zoom hanya di puncak (punch_t), selain itu statis.
  - Panel hitam bawah (1500..1920) terpisah dari video: subtitle
    karaoke frasa, kata aktif kuning, sisanya putih.
  - Musik: melodi lonceng festive (Jingle Bells, public domain)
    disintesis dari nol, ducking sidechain saat dialog.
Segments: potongan [start,end] digabung (buang jeda) di runner.
Stack asli: ffmpeg + ASS (libass) + Pillow. Bukan Remotion.
"""
import argparse, json, math, os, random, struct, subprocess, sys, wave

W, H = 1080, 1920
TOP_H, VID_Y, VID_H, KAR_Y = 500, 500, 1000, 1500
OVERLAY_FRAC = 0.29          # buang 29% bawah source (strip overlay)
PUNCH_ZOOM = 1.13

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
    return int(v["width"]), int(v["height"])

def ass_time(t):
    t = max(t, 0.0)
    return f"{int(t//3600)}:{int((t%3600)//60):02d}:{t%60:05.2f}"

def build_ass(words, dur, path):
    """Karaoke frasa: maks 4 kata, putus di tanda baca/jeda panjang."""
    phrases, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt["start"] - w["end"]) if nxt else 9
        if len(cur) >= 4 or w["word"].rstrip().endswith((".", "?", "!")) \
                or gap > 0.55 or nxt is None:
            phrases.append(cur); cur = []
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Kara,DejaVu Sans,78,&H0000E5FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,5,30,30,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for pi, ph in enumerate(phrases):
        start = ph[0]["start"]
        next_start = phrases[pi + 1][0]["start"] if pi + 1 < len(phrases) \
            else dur
        end = min(ph[-1]["end"] + 0.25, next_start, dur)
        end = max(end, start + 0.2)
        parts = []
        for j, w in enumerate(ph):
            txt = w["word"].strip().upper().replace("\\", "") \
                .replace("{", "").replace("}", "")
            for bad in ("FUCK", "SHIT"):
                txt = txt.replace(bad, bad[0] + "***")
            # durasi karaoke: sampai kata berikutnya mulai (min 8cs)
            nxt_start = ph[j + 1]["start"] if j + 1 < len(ph) else w["end"]
            cs = max(int(round((nxt_start - w["start"]) * 100)), 8)
            if j == 0 and start > 0:
                cs += 0  # kata pertama langsung aktif saat frasa tampil
            parts.append(f"{{\\k{cs}}}{txt}")
            if len(ph) > 3 and j == 1:
                parts.append("\\N")
        text = " ".join(parts).replace(" \\N ", "\\N")
        events.append(
            f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Kara,,0,0,0,,"
            f"{{\\an5\\pos(540,1710)}}{text}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")

def _font(size):
    from PIL import ImageFont
    for cand in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(cand):
            return ImageFont.truetype(cand, size)
    return ImageFont.load_default()

def build_overlay(path, hook_lines, handle, campaign):
    """Panel atas+bawah hitam, pil channel, label kampanye, hook 3 baris,
    garis merah/hijau membingkai video. Tengah transparan (video)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, TOP_H], fill=(8, 8, 10, 255))
    d.rectangle([0, KAR_Y, W, H], fill=(8, 8, 10, 255))
    d.rectangle([0, VID_Y, W, VID_Y + 6], fill=(220, 38, 38, 255))
    d.rectangle([0, KAR_Y - 6, W, KAR_Y], fill=(34, 197, 94, 255))
    # pil hijau channel kiri atas
    f_ch = _font(40)
    tw = d.textlength(handle, font=f_ch)
    d.rounded_rectangle([32, 28, 32 + tw + 48, 28 + 66], radius=33,
                        fill=(22, 163, 74, 255))
    d.text((32 + (tw + 48) / 2, 28 + 33), handle, font=f_ch,
           fill=(255, 255, 255, 255), anchor="mm")
    # label kampanye kanan atas (2 baris kecil)
    words = campaign.upper().split()
    line1 = words[0] if words else ""
    line2 = " ".join(words[1:])
    d.text((W - 36, 34), line1, font=_font(38), fill=(250, 204, 21, 255),
           anchor="ra")
    d.text((W - 36, 80), line2, font=_font(30), fill=(255, 255, 255, 255),
           anchor="ra")
    # hook 3 baris, tengah kuning kotak merah
    lines = [str(x).upper() for x in hook_lines][:3]
    size = 96
    while size > 48 and max(d.textlength(x, font=_font(size))
                            for x in lines) > W - 90:
        size -= 4
    lh = int(size * 1.18)
    top = 140
    for i, line in enumerate(lines):
        cy = top + lh * i + lh / 2
        if i == 1:
            tw2 = d.textlength(line, font=_font(size))
            d.rounded_rectangle([(W - tw2) / 2 - 34, cy - lh / 2 + 4,
                                 (W + tw2) / 2 + 34, cy + lh / 2 - 4],
                                radius=18, fill=(220, 38, 38, 255))
            d.text((W / 2, cy), line, font=_font(size),
                   fill=(250, 204, 21, 255), anchor="mm",
                   stroke_width=2, stroke_fill=(0, 0, 0, 255))
        else:
            d.text((W / 2, cy), line, font=_font(size),
                   fill=(255, 255, 255, 255), anchor="mm",
                   stroke_width=3, stroke_fill=(0, 0, 0, 255))
    img.save(path)
    return path

def synth_festive(path, dur):
    """Lonceng festive public-domain (Jingle Bells chorus) + bass/kick
    lembut, disintesis stdlib. Ducking diterapkan di graph ffmpeg."""
    sr = 44100
    n = int(dur * sr)
    buf = [0.0] * n
    rnd = random.Random(11)
    beat = 0.42
    # nada: semitone dari A4=440. E= -5? pakai frekuensi langsung
    N = {"C": 523.25, "D": 587.33, "E": 659.25, "F": 698.46, "G": 783.99}
    melody = [("E",1),("E",1),("E",2),("E",1),("E",1),("E",2),
              ("E",1),("G",1),("C",1.5),("D",0.5),("E",4),
              ("F",1),("F",1),("F",1.5),("F",0.5),("F",1),("E",1),
              ("E",1),("E",0.5),("E",0.5),("D",1),("D",1),("E",1),
              ("D",2),("G",2)]
    def add(start, samples, gain):
        i0 = int(start * sr)
        for j, s in enumerate(samples):
            k = i0 + j
            if 0 <= k < n:
                buf[k] += s * gain
    def bell(freq, length=0.55):
        m = int(length * sr)
        return [(math.sin(2*math.pi*freq*t)
                 + 0.45*math.sin(2*math.pi*freq*2.76*t)
                 + 0.18*math.sin(2*math.pi*freq*5.4*t))
                * math.exp(-t*6.5) for t in (i/sr for i in range(m))]
    def kick():
        m = int(0.22*sr)
        return [math.sin(2*math.pi*(45+70*math.exp(-t*28))*t)
                * math.exp(-t*15) for t in (i/sr for i in range(m))]
    def bass(freq, length):
        m = int(length*sr)
        return [math.sin(2*math.pi*freq*t)*math.exp(-t*3.0)
                for t in (i/sr for i in range(m))]
    def hat():
        m = int(0.04*sr); out, prev = [], 0.0
        for i in range(m):
            x = rnd.uniform(-1, 1)
            out.append((x-prev)*math.exp(-(i/sr)*95)); prev = x
        return out
    t = 0.05
    for note, beats in melody:
        if t > dur:
            break
        add(t, bell(N[note]), 0.42)
        t += beats * beat
    roots = [130.81, 174.61, 196.00, 130.81]     # C3 F3 G3 C3
    bar = 0; t = 0.05
    while t < dur:
        for b in range(4):
            tt = t + b*beat
            if b in (0, 2):
                add(tt, kick(), 0.55)
                add(tt, bass(roots[bar % 4], beat*1.7), 0.5)
            add(tt + beat/2, hat(), 0.10)
        t += 4*beat; bar += 1
    peak = max(1e-6, max(abs(x) for x in buf))
    scale = 0.80/peak
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(b"".join(
            struct.pack("<h", int(max(-1, min(1, x*scale))*32767))
            for x in buf))
    return path

def _esc(q):
    return q.replace(chr(92), chr(92)*2).replace(":", chr(92)+":") \
            .replace(chr(39), chr(92)+chr(39))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clips")
    ap.add_argument("--transcript", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    base = os.path.dirname(os.path.abspath(a.clips))
    spec = json.load(open(a.clips, encoding="utf-8"))
    style = spec.get("style", {})
    os.makedirs(a.out, exist_ok=True)
    manifest = {"style": "revamp-nuwa-ffmpeg-ass-pillow", "clips": []}
    for clip in spec["clips"]:
        video = clip.get("video") or spec["video"]
        if not os.path.isabs(video):
            video = os.path.normpath(os.path.join(base, video))
        tpath = clip.get("transcript") or a.transcript
        if tpath and not os.path.isabs(tpath):
            tpath = os.path.normpath(os.path.join(base, tpath))
        words = []
        if tpath and os.path.exists(tpath):
            words = json.load(open(tpath, encoding="utf-8")).get("words", [])
        sw, sh = probe(video)
        previews = []
        cid = str(clip["id"])
        segs = clip.get("segments") or [[clip["start"], clip["end"]]]
        dur = sum(float(e) - float(s) for s, e in segs)
        punch_t = float(clip.get("punch_t", 1.4))
        # Pass 0: gabung segmen (buang jeda), intermediate di runner
        inter = os.path.abspath(os.path.join(a.out, f".inter-{cid}.mp4"))
        parts, labels = [], []
        for i, (s, e) in enumerate(segs):
            parts.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS,"
                         f"fps=30[v{i}];[0:a]atrim=start={s}:end={e},"
                         f"asetpts=PTS-STARTPTS[a{i}]")
            labels.append(f"[v{i}][a{i}]")
        fc0 = ";".join(parts) + ";" + "".join(labels) + \
            f"concat=n={len(segs)}:v=1:a=1[vout][aout]"
        run(["ffmpeg", "-y", "-i", video, "-filter_complex", fc0,
             "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264",
             "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
             "-r", "30", "-c:a", "aac", "-ar", "48000", inter])
        # overlay + ass + musik
        overlay = os.path.abspath(build_overlay(
            os.path.join(a.out, f".overlay-{cid}.png"),
            clip.get("hook_lines") or [clip.get("hook", "")],
            style.get("handle", "@mozardclips"),
            style.get("campaign", "Freecash Christmas Express")))
        ass = os.path.abspath(os.path.join(a.out, f".kara-{cid}.ass"))
        build_ass(words, dur, ass)
        music = os.path.abspath(synth_festive(
            os.path.join(a.out, f".music-{cid}.wav"), dur + 0.5))
        # geometri crop: buang strip overlay bawah
        usable_h = int(sh * (1 - OVERLAY_FRAC)); usable_h -= usable_h % 2
        crop_h = usable_h
        crop_w = int(crop_h * W / VID_H); crop_w -= crop_w % 2
        fx = float(clip.get("focus_x", 0.57))
        cx = min(max(fx * sw, crop_w / 2), sw - crop_w / 2)
        x0 = int(min(max(cx - crop_w / 2, 0), sw - crop_w))
        # zoom hanya di puncak: naik 0.25s, tahan, turun
        p_in = f"min(max((t-{punch_t-0.15:.2f})/0.25,0),1)"
        p_out = f"min(max((t-{punch_t+1.1:.2f})/0.4,0),1)"
        z = f"(1+{PUNCH_ZOOM-1:.2f}*({p_in}*(1-{p_out})))"
        vf = (f"color=black:s={W}x{H}:r=30[bg];"
              f"[0:v]crop={crop_w}:{crop_h}:{x0}:0,"
              f"scale=w='trunc({W}*{z}/2)*2':h='trunc({VID_H}*{z}/2)*2'"
              f":eval=frame,crop={W}:{VID_H}[fg];"
              f"[bg][fg]overlay=0:{VID_Y}:shortest=1,setsar=1,"
              f"format=yuv420p[base];"
              f"movie='{_esc(overlay)}'[ov];[base][ov]overlay=0:0[b1];"
              f"[b1]ass='{_esc(ass)}'[vout]")
        fmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
        af = ("[0:a]highpass=f=80,loudnorm=I=-15:TP=-1.5:LRA=11,"
              f"{fmt},asplit=2[dlg][sc];"
              "[1:a]volume=0.34,lowpass=f=10000,"
              f"afade=t=in:st=0:d=0.3,afade=t=out:st={max(dur-0.8,0):.3f}"
              f":d=0.8,{fmt}[mus];"
              "[mus][sc]sidechaincompress=threshold=0.02:ratio=8:"
              "attack=5:release=250[musd];"
              "[dlg][musd]amix=inputs=2:duration=first:"
              "dropout_transition=0:normalize=0,"
              "loudnorm=I=-14:TP=-1:LRA=11,aresample=48000[aout]")
        out_file = os.path.join(a.out, f"clip-{cid}.mp4")
        run(["ffmpeg", "-y", "-i", inter, "-t", f"{dur:.3f}", "-i", music,
             "-filter_complex", vf + ";" + af,
             "-map", "[vout]", "-map", "[aout]", "-t", f"{dur:.3f}",
             "-c:v", "libx264", "-profile:v", "high", "-preset", "medium",
             "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30",
             "-c:a", "aac", "-ar", "48000", "-ac", "2",
             "-movflags", "+faststart", out_file])
        for qt in [0, 0.5, 1, 2, 3, 5, max(dur - 0.3, 0)]:
            fp = os.path.join(a.out, f"qa-{cid}-{qt:g}s.jpg")
            run(["ffmpeg", "-y", "-ss", str(qt), "-i", out_file,
                 "-frames:v", "1", "-vf", "scale=270:480", fp])
            previews.append(fp)
        if previews:
            from PIL import Image
            imgs = [Image.open(q) for q in previews if os.path.exists(q)]
            sheet = Image.new("RGB", (270 * len(imgs), 480), "black")
            for j, im in enumerate(imgs):
                sheet.paste(im.resize((270, 480)), (270 * j, 0))
            sheet.save(os.path.join(a.out, f"contact-sheet-{cid}.jpg"),
                       quality=88)
        for junk in (inter, overlay, ass, music):
            if os.path.exists(junk):
                os.remove(junk)
        manifest["clips"].append({
            "id": cid, "file": os.path.basename(out_file),
            "source": clip.get("video", ""),
            "duration_s": round(dur, 2), "segments": segs,
            "size_bytes": os.path.getsize(out_file),
            "hook_lines": clip.get("hook_lines"),
            "title": clip.get("title", ""), "caption": clip.get("caption", ""),
            "notes": "gaya Nuwa; karaoke frasa panel bawah; musik festive "
                     "sintesis + sidechain ducking; zoom hanya di puncak"})
        print(f"rendered {cid}: {out_file} ({dur:.1f}s)")
    with open(os.path.join(a.out, "manifest.json"), "w",
              encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print("manifest done")

if __name__ == "__main__":
    main()
