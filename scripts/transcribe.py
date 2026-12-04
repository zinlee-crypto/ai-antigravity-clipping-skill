#!/usr/bin/env python3
"""Transcribe a video into work/transcript.txt + work/transcript.json.

Routes (auto tries in this order):
  --from captions.srt/.vtt   existing captions, free and instant
                             (word timings are estimated inside each segment)
  --engine local             faster-whisper on this machine, free and private
  --engine groq              GROQ_API_KEY, whisper-large-v3-turbo via api.groq.com
  --engine openai            OPENAI_API_KEY, whisper-1 via api.openai.com

Only the Python standard library is used outside the local route, so this
script works on a bare machine. Word timings drive the burned-in captions,
so a route with real word timings (local / groq / openai) beats --from.
"""
import argparse, json, os, re, subprocess, sys

def fmt(t):
    m, s = divmod(float(t), 60)
    return f"{int(m):02d}:{s:04.1f}"

def write_outputs(out_dir, segments, words, offset=0.0):
    if offset:
        for s in segments:
            s["start"] += offset; s["end"] += offset
        for w in words:
            w["start"] += offset; w["end"] += offset
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "transcript.txt"), "w", encoding="utf-8") as f:
        for seg in segments:
            f.write(f"[{fmt(seg['start'])}-{fmt(seg['end'])}] {seg['text'].strip()}\n")
    with open(os.path.join(out_dir, "transcript.json"), "w", encoding="utf-8") as f:
        json.dump({"segments": segments, "words": words}, f, ensure_ascii=False, indent=1)
    print(f"Wrote {out_dir}/transcript.txt ({len(segments)} segments) and transcript.json ({len(words)} words)")

# ---------- route: existing captions ----------
def parse_captions(path):
    raw = open(path, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
    def ts(v):
        v = v.replace(",", ".")
        p = [float(x) for x in v.split(":")]
        return p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else p[0] * 60 + p[1]
    blocks = re.split(r"\n\n+", raw)
    segments, words = [], []
    for b in blocks:
        m = re.search(r"(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3})\s*-->\s*(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3})", b)
        if not m:
            continue
        start, end = ts(m.group(1)), ts(m.group(2))
        text = " ".join(l.strip() for l in b[m.end():].splitlines() if l.strip() and not l.strip().isdigit())
        text = re.sub(r"<[^>]+>", "", text).strip()
        if not text:
            continue
        segments.append({"start": start, "end": end, "text": text})
        ws = text.split()
        step = (end - start) / max(len(ws), 1)
        for i, w in enumerate(ws):
            words.append({"start": start + i * step, "end": start + (i + 1) * step, "word": w})
    return segments, words

# ---------- route: local faster-whisper ----------
def route_local(video, model):
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device="cpu", compute_type="int8")
    segs, _info = m.transcribe(video, word_timestamps=True, vad_filter=True)
    segments, words = [], []
    for s in segs:
        segments.append({"start": s.start, "end": s.end, "text": s.text.strip()})
        for w in (s.words or []):
            words.append({"start": w.start, "end": w.end, "word": w.word.strip()})
    return segments, words

# ---------- routes: Groq / OpenAI via curl ----------
def route_api(video, provider):
    if provider == "groq":
        key, url, model = os.environ.get("GROQ_API_KEY"), "https://api.groq.com/openai/v1/audio/transcriptions", "whisper-large-v3-turbo"
    else:
        key, url, model = os.environ.get("OPENAI_API_KEY"), "https://api.openai.com/v1/audio/transcriptions", "whisper-1"
    if not key:
        raise RuntimeError(f"{provider.upper()}_API_KEY is not set")
    size_mb = os.path.getsize(video) / 1e6
    if size_mb > 25:
        print(f"WARNING: file is {size_mb:.0f} MB; the {provider} API accepts about 25 MB. Extract audio first or use --engine local.", file=sys.stderr)
    cmd = ["curl", "-s", url, "-H", f"Authorization: Bearer {key}",
           "-F", f"file=@{video}", "-F", f"model={model}",
           "-F", "response_format=verbose_json",
           "-F", "timestamp_granularities[]=word", "-F", "timestamp_granularities[]=segment"]
    out = subprocess.run(cmd, capture_output=True, text=True)
    data = json.loads(out.stdout)
    if "segments" not in data:
        raise RuntimeError(f"{provider} API error: {str(data)[:300]}")
    segments = [{"start": s["start"], "end": s["end"], "text": s["text"].strip()} for s in data["segments"]]
    words = [{"start": w["start"], "end": w["end"], "word": w["word"].strip()} for w in data.get("words", [])]
    return segments, words

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--out", required=True, help="output folder, e.g. projects/<name>/work/")
    ap.add_argument("--engine", default="auto", choices=["auto", "local", "groq", "openai"])
    ap.add_argument("--model", default="small", help="faster-whisper model for the local route")
    ap.add_argument("--from", dest="captions", default=None, help="existing .srt or .vtt file")
    ap.add_argument("--offset", type=float, default=0.0,
                    help="shift all timings by this many seconds - use when the input is a segment cut from a longer video (offset = the segment's start in the source)")
    a = ap.parse_args()

    if a.captions:
        segments, words = parse_captions(a.captions)
        write_outputs(a.out, segments, words, a.offset)
        return

    errors = []
    order = ["local", "groq", "openai"] if a.engine == "auto" else [a.engine]
    for engine in order:
        try:
            if engine == "local":
                try:
                    import faster_whisper  # noqa: F401
                except ImportError:
                    errors.append("local: faster-whisper not installed (INSTALL_WHISPER=1 bash scripts/setup.sh)")
                    continue
                segments, words = route_local(a.video, a.model)
            else:
                segments, words = route_api(a.video, engine)
            write_outputs(a.out, segments, words, a.offset)
            return
        except Exception as e:  # keep trying the next route in auto mode
            errors.append(f"{engine}: {e}")
            if a.engine != "auto":
                break
    print("Transcription failed on every route:", file=sys.stderr)
    for e in errors:
        print(" -", e, file=sys.stderr)
    print("Fix one route: install faster-whisper, set GROQ_API_KEY / OPENAI_API_KEY, or pass --from captions.srt", file=sys.stderr)
    sys.exit(1)

if __name__ == "__main__":
    main()
