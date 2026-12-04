# Output specs and clips.json format

## clips.json

The agent writes this file after the user picks moments. All paths are
resolved relative to the folder that contains clips.json, unless absolute.

```json
{
  "video": "source.mp4",
  "style": {"accent": "#FFD43B", "words_per_line": 3, "uppercase": false, "hook": true},
  "clips": [
    {"id": "01", "start": 754.2, "end": 801.9,
     "hook": "Text shown on screen for the first seconds",
     "title": "Title for YouTube Shorts, under 70 characters",
     "caption": "Caption for TikTok and Reels, search phrase first #specific #hashtags",
     "reframe": "crop", "focus_x": 0.5, "tighten": false}
  ]
}
```

Fields per clip:

- `id` - short label, used in the output file name (`clip-<id>.mp4`)
- `start`, `end` - seconds in the SOURCE video. Snap them to word edges from
  the transcript: start on the first word of the strong line, end on the last
  word of the last strong sentence.
- `hook` - 3 to 8 words, shown for the first 3.5 seconds (and again for
  2 seconds halfway through clips over 40 seconds). Must not just repeat the
  first spoken words.
- `title`, `caption` - written text for posting; say only what the clip says.
- `reframe` - `crop` (a 9:16 window on the speaker, placed by `focus_x`),
  `center` (same as crop with focus_x = 0.5), or `fit` (whole frame over a
  blurred, darkened copy of itself - for two speakers, screen shares, wide shots).
- `focus_x` - 0 to 1, where the crop window sits horizontally. Default 0.5.
- `tighten` - reserved for a future pause-removal pass; v1 renders the cut
  as-is and ignores this field. Do not promise tightened pauses in v1.

## Rendered output (scripts/make_clips.py)

- Video: 1080x1920, source frame rate, H.264 High, yuv420p, AAC 48 kHz,
  faststart (moov at the front). About 4 to 9 Mbps at the default quality.
- Captions: built from the transcript's word timings into an ASS file.
  Up to `words_per_line` words at a time (plus one carried article when a
  group would otherwise end on one), white bold text with a black
  outline. The `accent` colour is stored in the ASS style as the karaoke
  colour for a future per-word highlight pass; v1 highlights per group,
  not per word. Groups break at
  punctuation and at pauses over 0.35 seconds, and never end on a small
  word like "the". Captions sit in the lower-middle safe area, above where
  TikTok, Reels and Shorts put their buttons and captions.
- Hook: black text on a white rounded box, first 3.5 seconds.
- Audio: 80 Hz high-pass, loudness normalised to -14 LUFS with a -1 dB
  true-peak ceiling, 10 ms fades at the cut edges so cuts do not click.
- Files per run: `clip-<id>.mp4` for each clip, `preview-<id>.jpg` in
  preview mode, one `contact-sheet.jpg`, and `manifest.json` with file
  sizes, durations, texts and warnings (clip under 15 s or over 60 s).

## transcript.json (scripts/transcribe.py output)

```json
{
  "segments": [{"start": 754.2, "end": 761.0, "text": "A full sentence."}],
  "words": [{"start": 754.2, "end": 754.5, "word": "A"}, {"start": 754.5, "end": 754.9, "word": "full"}]
}
```

`transcript.txt` next to it has one timestamped line per segment:
`[12:34.2-12:41.0] A full sentence.` - compact enough for an agent to read
an hour of video in one go.
