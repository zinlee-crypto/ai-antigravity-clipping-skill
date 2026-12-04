# AI Antigravity Clipping Skill

**Opus Clip, but as an agent skill.** Give your agent a long video you own -
a podcast, interview, talk, lecture, webinar or stream - and it finds the
moments worth clipping, scores them, lets you pick, and renders them as
vertical 9:16 clips with word-by-word captions and a hook line, ready for
TikTok, Instagram Reels, YouTube Shorts and Facebook Reels.

This is the clipping counterpart of
[ai-antigravity-video-skill](https://github.com/zinlee-crypto/ai-antigravity-video-skill):
that skill *creates* an animated video from a topic, this one *cuts* an
existing video into clips. No footage is ever generated.

## The normal way to use it

You give the agent **a link and a sentence**. Two modes, picked from your words:

**Mode A - direct cut (you name the time).** The most common one:

> "Ini videonya https://www.youtube.com/watch?v=... - potong dari menit 9:00 - 9:37"

The agent downloads the video with yt-dlp (`scripts/fetch.py`, subtitles too
when the site has them), cuts **exactly 9:00-9:37** with
`scripts/direct_clip.py`, makes it vertical with captions, and hands you one
finished clip. No scoring, no picking, no other moments offered.

**Mode B - auto (Opus Clip style).** You give a link or a file with no time
range, and the agent finds the moments for you:

```
your link or video.mp4
  -> scripts/fetch.py         source.mp4 + subtitles (for a link)
  -> scripts/transcribe.py    work/transcript.txt + work/transcript.json (word timings)
  -> the agent reads it, scores 8-12 candidate moments with references/clip-rubric.md
  -> you pick (usually 3 to 5)
  -> clips.json               start, end, hook, title, caption, reframe per clip
  -> scripts/make_clips.py --preview    3 frames per clip with the planned crop - check them
  -> scripts/make_clips.py    out/clip-01.mp4 ..., contact-sheet.jpg, manifest.json
```

Scoring rubric (100 points): hook in the first 3 seconds (25), stands alone
for a stranger (20), payoff or turn (20), emotion and energy (15), specifics
(10), strong last line (10). 70+ ships, 55-69 is a maybe, below 55 is dropped.
Hard gates drop anything that needs outside context, is not one complete
idea, or is an intro, outro, sponsor read or crosstalk.

Output: 1080x1920 H.264 clips, captions burned from word timings (short
groups of up to 3 words at a time, timed word by word), hook box for the
first 3.5 seconds, audio normalised to -14 LUFS. Full specs in
`references/output-specs.md`.

## Needs

Antigravity / any agentic assistant with terminal execution (Claude Code,
Codex and Cursor work too), Python 3.10+, ffmpeg with libass, ~200 MB for
Pillow. Optional for free local transcription: faster-whisper plus its
model (~0.5 GB for `small`). No API key is required: transcription can run
fully locally, or from an SRT/VTT file you already have. Groq and OpenAI
keys are supported as faster transcription routes.

Windows: run the scripts in Git Bash (installed with Git for Windows).

## Install

Place this repository in your agent's skills directory, then:

```
bash scripts/setup.sh        # prints "All set"
bash scripts/selftest.sh     # prints "SELFTEST PASSED"
```

For free local transcription, install with `INSTALL_WHISPER=1 bash scripts/setup.sh`.

Start a session and prompt, for example:
"Ini videonya https://www.youtube.com/watch?v=... - potong dari menit 9:00 - 9:37"
or, for auto mode: "Clip my podcast: turn this link into 4 shorts for TikTok and YouTube."

## Weak computer? Render on GitHub Actions

Like the video skill, rendering does not have to happen on your laptop:

1. Put your project in `projects/<project-name>/` with the video, the
   `work/transcript.json` (the agent makes the transcript first) and the
   `clips.json` the agent wrote with you.
2. Push, open the **Actions** tab, run **Clip Video**, type the project name.
3. Download the **clips-hasil** artifact: your finished MP4s, contact sheet
   and manifest.

Note: GitHub repositories are not a video host - keep source videos small,
or use Git LFS, and only ever commit videos you own.

## Layout

`SKILL.md` (the core skill specification) · `scripts/` (setup, selftest,
transcribe, make_clips) · `references/` (clip rubric, output specs) ·
`examples/example-clips.json` (a worked clips.json) · `projects/` (your
projects live here, one folder per video)

## Licenses

Original code, free to use in your own videos. DejaVu fonts: public domain /
Bitstream Vera license. Installed on first use when you choose the local
route: faster-whisper + Whisper models (MIT).
