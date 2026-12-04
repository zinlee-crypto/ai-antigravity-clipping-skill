---
name: ai-antigravity-clipping-skill
description: Turn a video into vertical short clips like Opus Clip does. The user gives a YouTube link (or another video link, or a local file) and either (A) an exact time range in their command, for example "potong video dari menit 9:00 - 9:37" - then cut exactly that range, no scoring, no picking - or (B) no range, and the agent transcribes the whole video, finds and scores the most clip-worthy moments, and lets the user pick. Either way the result is finished 1080x1920 MP4s with word-timed captions and a hook line, for TikTok, Instagram Reels, YouTube Shorts and Facebook Reels. Use whenever someone gives you a video or a video link and wants clips, shorts, highlights, or a specific part cut out. This skill does NOT create a video from scratch or from a topic - for that use a video-generation skill. It only clips an existing video.
---

# Video Clipping (Opus Clip style)

You turn ONE existing long video into several finished vertical shorts. **You never create footage.**
The pipeline is: transcribe -> score moments -> user picks -> preview the crop -> render -> QA -> deliver.
`SKILL` = the folder this file is in. Projects live in `SKILL/projects/<project-name>/`:

```
projects/<project-name>/
  source.mp4          the user's video (or video.mp4 / any single video file in this folder)
  work/transcript.txt timestamped lines, compact enough to read a whole hour in one go
  work/transcript.json every word with start/end in seconds
  clips.json          the edit list YOU write after scoring (format: references/output-specs.md)
  out/clip-01.mp4 ... finished clips, plus contact-sheet.jpg and manifest.json
```

## 0. First use on a computer
Run `bash SKILL/scripts/setup.sh` until it prints **All set** (checks Python 3.10+, ffmpeg with
libass, ffprobe; installs Pillow and yt-dlp for link downloads; optionally installs
faster-whisper when `INSTALL_WHISPER=1`).
Install anything missing the free, official way, and ask before anything that needs a password.
Then run `bash SKILL/scripts/selftest.sh` - it must print **SELFTEST PASSED**. Open the contact
sheet it names and look at it before continuing.

The skill needs an agent that can run commands on a real computer (Antigravity, Claude Code,
Codex, Cursor, or similar). It cannot render real video inside a browser-only chat.
If the computer is too weak or ffmpeg is missing and cannot be installed, use the GitHub Actions
route in README.md: the same scripts run on a GitHub runner and the clips come back as an artifact.

## 1. Intake: link in, mode from the user's own command
The user normally arrives with **a link and a sentence**, for example:

> "Ini videonya https://www.youtube.com/watch?v=... - potong dari menit 9:00 - 9:37"

Work out which mode they asked for, from their words:

- **Mode A, direct cut**: they named a time range (9:00 - 9:37, 09:00-09:37, 1:09:00-1:09:37,
  detik 540-577, "dari menit 9 sampai 9:37"). Cut **exactly that range**. Do NOT score moments,
  do NOT offer other moments, do NOT ask them to pick. This is the most common mode.
- **Mode B, auto (Opus Clip style)**: they gave a video or link with **no** time range and want
  clips or highlights. Then, and only then, run sections 3 and 4 (transcribe all, score, pick).

Defaults for both modes: platforms TikTok + YouTube Shorts + Instagram Reels (the same 9:16 file
works for all), captions in the language spoken in the video, `reframe: crop` centred, deliver
files only. **Never post anything without a separate, clear yes.**
Ask in ONE message only about what is truly missing: no link and no file, a time range with no
end, or a range longer than 3 minutes (confirm they really want it that long).
One gate before downloading: the video must be one the user has the right to clip (their own
video, or permission). If that is unclear, ask once; if they say no, stop.

### Get the video (both modes)
For a local file, copy or point to it as `projects/<name>/source.mp4`. For a link:

```
SKILL/scripts/py SKILL/scripts/fetch.py "<link>" --project projects/<name>/
```

`fetch.py` uses yt-dlp (installed by setup.sh): it downloads the best MP4 up to 1080p as
`source.mp4`, saves the site's subtitles (manual or auto) into `work/` when they exist, and
prints the title and duration first. Report the title and duration to the user, so a wrong
link is caught before any cutting. If yt-dlp fails (private video, login needed, region lock),
say exactly that and ask for the file instead. Never invent a duration or a title.

## 2. Mode A: direct cut (user named the range)
1. Get the video (above). Convert their range to the script's `--start` / `--end`
   (it accepts `9:00`, `1:09:00` or plain seconds, so you can pass their words almost as-is).
2. Captions: if `fetch.py` saved subtitles, build the transcript from them:
   `SKILL/scripts/py SKILL/scripts/transcribe.py projects/<name>/source.mp4 --out projects/<name>/work/ --from projects/<name>/work/captions.<lang>.vtt`
   (use the subtitle file it actually saved). If there are no subtitles, transcribe the source
   with section 3's command. The transcript timings are absolute, which is what the cutter needs.
   If transcription is impossible, cut without captions and tell the user.
3. Cut it (add `--hook "..."` only when the user gave a title or hook text; never invent one):
   ```
   SKILL/scripts/py SKILL/scripts/direct_clip.py projects/<name>/source.mp4 \
     --start 9:00 --end 9:37 --out projects/<name>/out/ \
     --transcript projects/<name>/work/transcript.json --preview
   ```
   Open the preview, fix the crop (`--reframe fit` for two speakers or a wide shot,
   `--focus-x` to move the window), then run again without `--preview`.
4. QA with section 6, then deliver with section 7. One command in, one finished clip out.

## 3. Transcribe (Mode B, and Mode A when there are no subtitles)
```
SKILL/scripts/py SKILL/scripts/transcribe.py projects/<name>/source.mp4 --out projects/<name>/work/
```
Routes, tried in this order in `--engine auto`: an existing SRT/VTT (`--from captions.srt`, free,
instant) -> local faster-whisper (`--engine local`, free and private, roughly 0.5x to 1x the
video's length on a laptop CPU with `--model small`) -> Groq (`GROQ_API_KEY`, fast, the audio
leaves the machine) -> OpenAI (`OPENAI_API_KEY`). If no route works, the script prints exactly
what to install; do that or tell the user, never fake a transcript.
Read `work/transcript.txt` in full. That reading is the job: do not score from the title,
the description, or a summary someone else wrote.

## 4. Score the moments (Mode B only) (read references/clip-rubric.md in full first)
List 8 to 12 candidates from the transcript. Drop any candidate that fails a hard gate in the
rubric (needs outside context, not one complete idea, intro/outro/sponsor/crosstalk, or footage
or music the user does not own). Score the survivors out of 100 with the rubric.
Show ONE table: number, start-end, length, hook line (3 to 8 words, only words the clip itself
supports), score, one-line reason. Mark 70+ as recommended, 55-69 as maybe, below 55 as dropped.
Default length 25 to 45 seconds, 60 at most, up to 90 only for a story scoring 85+.
No overlapping clips; spread them across the whole video, one per sub-topic.
**Then wait for the user to pick.** Do not render clips nobody chose.

## 5. Preview, then render (Mode B)
Write `projects/<name>/clips.json` for the picked clips (exact format in
references/output-specs.md). For each clip choose `reframe`:
- `crop` - one speaker; the 9:16 window follows `focus_x` (0 = left, 0.5 = centre, 1 = right)
- `fit` - two speakers far apart, screen share, or a wide shot: whole frame over a blurred copy

```
SKILL/scripts/py SKILL/scripts/make_clips.py projects/<name>/clips.json \
  --transcript projects/<name>/work/transcript.json --out projects/<name>/out/ --preview
```
Open every `preview-XX.jpg` (3 frames with the planned crop). If the crop misses the speaker,
fix `focus_x` or switch to `fit`, and preview again. Then render for real (drop `--preview`).
Re-render a single fixed clip with `--only 02`.

## 6. QA: never show a clip you haven't looked at
Open `out/contact-sheet.jpg` and the first 5 seconds of every rendered clip. Check:
- The clip starts on a strong line, not mid-thought or on a warm-up ("so...", "and then...")
- The ending lands on a complete last sentence, it does not trail off
- Captions are word-synced, spelled right, and do not cover the speaker's face
- The hook (first 3.5 seconds) does not just repeat the first spoken words
- The speaker stays in frame for the whole clip; nobody is cut in half by the crop
- Audio is clear and even (the renderer normalises to -14 LUFS, -1 dB true peak)
Fix problems in `clips.json`, re-render only that clip, and re-check. Resolve every warning in
`out/manifest.json` or tell the user about it. Tell the user what you caught and fixed.

## 7. Deliver
Hand over: the MP4 files in `out/`, the contact sheet, and for each clip its hook, its
YouTube Shorts title (under 70 characters) and its TikTok/Reels caption (search phrase first,
3 to 5 specific hashtags) - all already stored in `manifest.json`. Titles, hooks and captions
say only what the clip itself says: never invent a quote, number or claim.
If the user also asked to post: show one table (clip, platform, account, text, time with
timezone) and post only after a clear yes. Never post the identical clip at the same time to
many accounts.

## Guardrails
- Only footage the user owns or has permission to clip. The agent asks first and stops without it.
- No downloading a video the user has no right to clip.
- Hooks, titles and captions never invent what the clip does not say.
- Nothing is posted, uploaded or scheduled without the user's clear yes.
- Missing platform numbers later are "not reported", never zero.
