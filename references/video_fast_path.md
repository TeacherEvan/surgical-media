# Video Fast-Path & Caption Patterns for Surgical Media

This reference documents the thumbnail+ffmpeg fast path for static-scene videos and the SRT generation pattern from storyboard word timings.

---

## Fast Path: Thumbnails + ffmpeg Concat (Static Scenes)

**When to use:** Every scene is a still image + audio narration. No procedural animation, no kinetic elements, no camera moves.

### Pipeline

1. **Storyboard + TTS** (same as standard):
   ```bash
   python3 scripts/tts_align.py --input script.json --output storyboard.json --voice en-US-ChristopherNeural --aspect 16:9
   ```

2. **Generate thumbnails** (seconds, not minutes):
   ```bash
   python3 scripts/render_engine.py --storyboard storyboard.json --thumbnails /tmp/thumbs
   ```
   Produces one PNG per scene at target resolution (1920×1080 or 1280×720).

3. **Per-scene video from thumbnail + audio** (parallelizable):
   ```bash
   # For each scene N:
   ffmpeg -loop 1 -i /tmp/thumbs/scene_N.png -i audio/scene_N.mp3 \
     -c:v libx264 -c:a aac -shortest -pix_fmt yuv420p \
     /tmp/scene_N.mp4
   ```
   `-shortest` stops at audio end; `-pix_fmt yuv420p` ensures platform compatibility.

4. **Concat with re-encode** (fixes any VFR from step 3):
   ```bash
   cat > /tmp/concat_list.txt <<'EOF'
   file '/tmp/scene_1.mp4'
   file '/tmp/scene_2.mp4'
   # ...
   EOF

   ffmpeg -y -f concat -safe 0 -i /tmp/concat_list.txt \
     -vf "fps=30,format=yuv420p" \
     -c:v libx264 -preset slow -crf 18 -profile:v high -level 4.2 \
     -c:a aac -b:a 128k -ar 48000 -ac 2 \
     -movflags +faststart \
     final.mp4
   ```

### Speed Comparison

| Method | 70s video @ 1080p | 70s video @ 720p |
|--------|-------------------|------------------|
| Full Pillow render (final) | ~10–15 min | ~3–5 min |
| Full Pillow render (draft) | ~5–8 min | ~2–3 min |
| **Thumbnails + ffmpeg** | **~1–2 min** | **~30–60 sec** |

**Trade-off:** No procedural animation (kinetic captions, scaling charts, grid motion, easing). If the storyboard uses only `background`, `image`, `quote_card`, `hud_badge`, and `kinetic_captions` (text-only), the visual difference is negligible.

---

## Deterministic Raw-Frame Compositing Fallback

When a full render is too slow with many image elements, or an export decodes with invalid NAL
units, compose frames directly and stream them to ffmpeg. This reuses the locked timeline and the
measured audio; it does not re-render through the engine.

- Read `storyboard.styled.json`; for each scene load its plate(s) and draw captions from `words[]`
  using each word's `start`/`end` relative to the scene.
- Emit exactly `sum(duration_sec) * fps` RGB24 frames at the target size.
- Pipe frames to ffmpeg with `-f rawvideo -pix_fmt rgb24 -s WxH -r fps -i -`, map the measured
  master WAV, then `-c:v libx264 -crf 20 -pix_fmt yuv420p -c:a aac -ar 48000`,
  `-af loudnorm=I=-14:TP=-2:LRA=11`, `-shortest`.
- Verify with a full decode pass (`ffmpeg -v error -i out.mp4 -f null -`) and re-run strict QC.

Keep every plate's attribution in the manifest and in a filename-based credits file. Give each
plate its own fade/dissolve in the compositor; do not flatten several images into one still.

### Measured fast-compositor recipe (5 min, 1080p30, 4-core CPU)

- Pre-fit each plate to 2112×1188 with cover crop and bake top/left/bottom soft gradient scrims
  into the base; per frame crop by `zoom` and resize to 1920×1080 with BICUBIC (~40 ms/frame on
  an N150). Build gradient masks with `ImageDraw` / `ImageChops` (Pillow-only, no numpy) so the
  compositor runs under any interpreter that has Pillow.
- Render headings/stamps once at 2× and downsample to RGBA sprites; cache each caption word in
  ink/dim/accent/pop variants. Lay out two-line caption pages from `words[]` spans; keep extra
  word gap ≈0.38×font size and pop the active word only +3 px so it does not overlap neighbours.
- Run thumbnail mode first (one frame per scene at ~55%), build a contact sheet, and inspect
  `qc_gate` audit frames before the full render. Right-align stamps to `right − sprite.width`
  after rotation; left-anchored rotated text clips at the right edge.
- Measured on a 5-min 1080p30 project: 9,071 frames at 18.9 fps single process (8.2 min), CRF 18
  master ≈166 MB, CRF 31 slow Telegram copy ≈48 MB. Verify safe-zone credit/caption placement
  before rendering — fixing it after costs a full rerender.

## SRT Generation from Storyboard Word Timings

The `storyboard.json` from `tts_align.py` contains per-scene `words[]` arrays with exact `start`/`end` timestamps (seconds from video start). This is the authoritative timing source.

### Python Extraction

`words[]` timestamps are **scene-relative** (0 = scene start), so add each scene's `start_sec` offset:

```python
import json


def fmt(t):
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int((t - int(t)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


with open("storyboard.json") as f:
    sb = json.load(f)

srt_lines = []
idx = 1
cursor = 0.0
for scene in sb["scenes"]:
    offset = float(scene.get("start_sec", cursor))
    for w in scene.get("words", []):
        srt_lines.append(str(idx))
        srt_lines.append(f"{fmt(offset + w['start'])} --> {fmt(offset + w['end'])}")
        srt_lines.append(w["word"])
        srt_lines.append("")
        idx += 1
    cursor = offset + float(scene.get("duration_sec", 0.0))

with open("captions.srt", "w") as f:
    f.write("\n".join(srt_lines))
```

### ffmpeg Burn-In

```bash
ffmpeg -y -i input.mp4 \
  -vf "subtitles=captions.srt:force_style='FontSize=28,PrimaryColour=&HFFFFFF,OutlineColour=&H000000,Outline=2,Shadow=1,MarginV=80,Alignment=2'" \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p \
  -c:a copy \
  output_captioned.mp4
```

**Style notes:** `MarginV=80` keeps captions in lower safe zone at 1080p; `Alignment=2` = bottom-center; `Outline=2` ensures readability on any background.

---

## When NOT to Use Fast Path

- Any scene uses `scaling_chart`, `phi_divider`, `tesseract`, `system_architecture`, `code_terminal`, `stick_rig` — these are procedural/animated.
- Camera moves (`camera.pan_x`, `zoom_start` ≠ `zoom_end`) in storyboard.
- Kinetic elements that need frame-accurate sync to audio beats.
- 3D scene backends (`scene_spec` with `backend: threejs_*` or `blender_*`).

In these cases, run the full `render_engine.py --quality final` pipeline.

---

## Decision Checklist

- [ ] All scenes static (image + audio only)?
- [ ] No camera animation in storyboard?
- [ ] No procedural elements requiring frame-by-frame render?
- [ ] Thumbnails look correct (run `--thumbnails` first)?
- [ ] Audio stems exist in `audio/`?

If all YES → fast path. Otherwise → full render.
