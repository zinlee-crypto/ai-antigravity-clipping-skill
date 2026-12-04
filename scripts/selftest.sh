#!/usr/bin/env bash
# Self-test: build a synthetic 20s landscape video, clip it both ways
# (crop and fit), verify the outputs are 1080x1920, print SELFTEST PASSED.
set -eu
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cd "$TMP"

echo "== making synthetic source (1280x720, 20s) =="
ffmpeg -y -v error \
  -f lavfi -i "testsrc2=size=1280x720:rate=30:duration=20" \
  -f lavfi -i "sine=frequency=440:duration=20" \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest source.mp4

cat > transcript.json <<'EOF'
{"segments": [{"start": 2.0, "end": 12.0, "text": "This is a test clip for the clipping skill."}],
 "words": [
  {"start": 2.0, "end": 2.4, "word": "This"}, {"start": 2.4, "end": 2.7, "word": "is"},
  {"start": 2.7, "end": 3.0, "word": "a"}, {"start": 3.0, "end": 3.6, "word": "test"},
  {"start": 3.6, "end": 4.2, "word": "clip"}, {"start": 4.4, "end": 4.8, "word": "for"},
  {"start": 4.8, "end": 5.2, "word": "the"}, {"start": 5.2, "end": 6.0, "word": "clipping"},
  {"start": 6.0, "end": 6.8, "word": "skill."},
  {"start": 7.0, "end": 7.5, "word": "Second"}, {"start": 7.5, "end": 8.2, "word": "sentence"},
  {"start": 8.2, "end": 8.8, "word": "here."}
 ]}
EOF

cat > clips.json <<'EOF'
{"video": "source.mp4",
 "style": {"accent": "#FFD43B", "words_per_line": 3, "hook": true},
 "clips": [
  {"id": "01", "start": 2.0, "end": 12.0, "hook": "THE TEST CLIP",
   "title": "Test clip", "caption": "test clip #test", "reframe": "crop", "focus_x": 0.5},
  {"id": "02", "start": 5.0, "end": 15.0, "hook": "THE FIT VERSION",
   "title": "Test clip fit", "caption": "test clip fit #test", "reframe": "fit"}
 ]}
EOF

echo "== preview =="
python3 "$SKILL_DIR/scripts/make_clips.py" clips.json --transcript transcript.json --out out/ --preview
test -f out/preview-01.jpg

echo "== render =="
python3 "$SKILL_DIR/scripts/make_clips.py" clips.json --transcript transcript.json --out out/

for f in out/clip-01.mp4 out/clip-02.mp4; do
  test -f "$f"
  DIMS="$(ffprobe -v quiet -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$f")"
  [ "$DIMS" = "1080,1920" ] || { echo "FAIL: $f is $DIMS, expected 1080,1920"; exit 1; }
  echo "$f OK ($DIMS)"
done
test -f out/contact-sheet.jpg
test -f out/manifest.json

echo "== direct cut (the user's mode: a range like 9:00 - 9:37, here 0:05 - 0:15) =="
python3 "$SKILL_DIR/scripts/direct_clip.py" source.mp4 --start 0:05 --end 0:15 \
  --hook "DIRECT CUT TEST" --transcript transcript.json --out direct-out/
test -f direct-out/clip-01.mp4
DIMS="$(ffprobe -v quiet -select_streams v:0 -show_entries stream=width,height -of csv=p=0 direct-out/clip-01.mp4)"
[ "$DIMS" = "1080,1920" ] || { echo "FAIL: direct cut is $DIMS, expected 1080,1920"; exit 1; }
DUR="$(ffprobe -v quiet -show_entries format=duration -of csv=p=0 direct-out/clip-01.mp4)"
python3 -c "import sys; d=float('$DUR'); sys.exit(0 if 9.5 <= d <= 10.5 else 1)" \
  || { echo "FAIL: direct cut duration $DUR, expected about 10s"; exit 1; }
echo "direct cut OK (1080,1920, ${DUR}s)"

cp out/contact-sheet.jpg "$SKILL_DIR/selftest-contact-sheet.jpg"
echo "Contact sheet saved to $SKILL_DIR/selftest-contact-sheet.jpg - open it and look at it."
echo "SELFTEST PASSED"
