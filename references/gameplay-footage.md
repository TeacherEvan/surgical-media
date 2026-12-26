# Gameplay-footage briefs — using this pipeline on a game's own capture

When the video's subject is a game (highlight reel, trailer, README demo clip), the subject
imagery is real captured gameplay, not stock photography. The pipeline still applies; these are
the rules that differ. Capture with the `godot-gameplay-capture` skill first.

## Marketing arc and multi-vehicle proof

1. Write one compact sequence before recording: immediate game/brand hook → legible hero identities
   → escalating shared battle → one clear climax → truthful CTA. Keep copy short enough to read at
   phone size; use stroked, boxless type over the actual action, not opaque cards or paragraph copy.
2. If the promise is a vehicle battle, show at least two distinct playable models together in the
   same gameplay shot (three is stronger proof); solo beauty shots alone do not prove a battle. Stage
   actors offline with the real game models, weapon/VFX paths and HUD; do not depend on live match
   services or alter the production network protocol just to capture a promo.
3. Label scripted proxy combat as staged offline capture wherever the context could imply live
   matchmaking. Do not invent player counts, performance claims, testimonials, or online capability.
   Blender may render brief cut-ins from the actual game GLBs, but separate those hero renders from
   captured gameplay; never describe them as real-time gameplay footage.
4. Review the combined reel in playback and on a time-labelled contact sheet: every model must be
   identifiable, attacks must read in sequence, and the climax/CTA must not be hidden by particles,
   safe-zone collisions, or a shot change. Keep the final film one coherent deliverable when the
   brief asks for one video; standalone clips are supporting previews, not a substitute.

## Replacing a game's SFX pack safely

Treat a request to replace all in-game sounds as a compatibility-preserving asset migration, not as
an edit to one trailer's soundtrack:

1. Read the sound registry and enumerate every consumer (`play`, `play_3d`, `play_ui`, engine start,
   vehicle-profile weapon sounds, and cinematic ability sounds). Record the keys, timing/loop use,
   spatial vs UI routing, and existing WAV import settings before changing a file.
2. Generate the complete candidate pack in a staging directory. Keep public sound IDs and caller
   signatures compatible unless the change is separately designed and tested. Do not overwrite the
   current pack while composing or while only part of the replacements exist; it must remain a
   rollback target until the full replacement is imported and reviewed.
3. Listen to every candidate in context, then check decoded samples for non-finite values, clipping,
   onset/fade clicks, durations, channels/sample rates, and the engine loop's wrap seam. Inspect
   import compression and measure the actual exported bundle footprint; smaller files alone do not
   prove the sound survived import acceptably.
4. Swap the complete pack atomically, regenerate imports through the project importer, and run the
   project's audio-focused checks plus the complete relevant gate suite. Confirm all old registry
   keys still resolve and that weapon/menu/engine callers reach the intended new assets.
5. Keep game SFX, score/music, and any added editorial accents as separate aligned stems. Use the
   capture's original event audio once; do not lay another copy of the same cannon or explosion over
   it. Audition a short representative battle mix before rendering the whole trailer, then measure
   the final master (gameplay mix target: `loudnorm=I=-14:TP=-2:LRA=11`) and do a full decode pass.
   A reviewed trailer mix does not authorize replacing the runtime sound pack; treat those as two
   separately verified outputs.

If the brief requests a complete audio replacement but only the trailer soundtrack is being edited,
stop and confirm which output is intended before mutating game assets.

## What the gates actually check (`pipeline_preflight.check_board`)

- `storyboard_valid`: scene objects are `unevaluatedProperties: false` — no extra scene-level keys
  (no `clip`, no `video`). `elements[]` items allow additional properties: put the clip reference
  there as a custom element type, e.g.
  `{"type": "clip_plate", "src": "clips/mg_run.mp4", "in_frame": 15, "frames": 135}`.
- `format_matches_intake`: 1920×1080 @ 30 fps for `--platform youtube_long --fps 30`.
- `style_preset_matches` / `platform_preset_matches`: `style.preset` and `platform.preset` must equal
  the intake values. Intake style → preset: `catchy` → `tech_blueprint`, `comedic` → `punchy_pop`,
  `serious` / `formal` → `newsroom_clean`, `poetic` → `soft_clay`, `artistic` → `risograph`.
- `topic_matched_intro`: first scene duration inside 3–10 s (`youtube_long`) and it must carry text
  (narration, or any element with a `text` key).
- `payoff_outro`: last scene text must match
  `subscribe|follow|link|watch|next|share|comment|like|see more|read more` AND it must carry a
  credit signal — any element with an `attribution` key, or a `source_tag` element.
- `originality_brief`: ≥3 brief `facts[]` each with `claim_id` matching `claim-[0-9a-f]{8}` and a
  non-empty `source`. For a game, build these from the repo README/docs (weapon damage, cooldowns,
  arena size, vehicle count) with the repo/site URL as `source`.
- `no_synthetic_tones`: no `audio.pad`, `allow_synth_sfx`, `allow_synth_pad`; every `sfx_events`
  entry must reference a real wav.
- `subject_imagery`: ≥60% of scenes need an element whose type is in SUBJECT_VISUAL_TYPES
  (`image`, `svg`, `map`, `phone_frame`, `social_post`, …) or a `scene_spec`. A still extracted from
  each captured clip, wired as an `image` element, is the honest plate — do NOT claim
  `meta.visual_intent` exemption for gameplay.
- `plate_relevance`: every `image` element's basename must exist in the manifest and its recorded
  `query` must overlap the scene's `visual.query` (or narration) tokens — `overlap_score ≥ 0.25`.

## Manifest entry for a captured still

```json
{
  "file": "assets/stills/mg_run.jpg",
  "query": "Kiepie Quad machine gun drum explosion gameplay",
  "title": "Kiepie Quad gameplay still — MG run",
  "source_url": "https://github.com/<owner>/<repo>",
  "license": "Project-owned gameplay capture"
}
```

`query` is the provenance the relevance gate scores — write the beat's own query into it, not a
generic word like "gameplay". `credits` text passed to `qc_gate --credits` must contain each
`assets[].file` string exactly (emit a `<filename> — <attribution>` line per asset).

## Compositing clips that move (render_engine has no video element)

Painters are stills + procedural elements only (`image`, `svg`, `kinetic_captions`, `hud_badge`,
`typewriter_text`, …). Unknown element types are skipped with a warning, so the custom
`clip_plate` element passes schema and the stock engine harmlessly. To render gameplay scenes,
reuse the skill's own drawing code over decoded clip frames:

1. Decode the clip with ffmpeg to `rawvideo rgb24` at the board fps (pipe, don't dump PNGs).
2. `cv = SupersampledCanvas(W, H, scale=2, camera=None, background="#000000")` — then paste the
   frame upscaled to `W*2 × H*2` into `cv.image` (keeps the 2× supersample floor).
3. For every element except `image` / `clip_plate`, call
   `elements.render_element(cv, el, ElementContext(width=W, height=H, t=local_t, scene_time=…,
   local_time=…, words=scene.get("words", []), seed=0, trauma=0.0, base_dir=…))`.
4. `cv.final()` returns the 1920×1080 frame (BOX downsample + bloom); pipe RGB24 into ffmpeg with
   the audio master (`-c:v libx264 -crf 18 -pix_fmt yuv420p -c:a aac -ar 48000`).

Caption style for 16:9 gameplay: `platform.caption_style = "sticker"` with boxless
`kinetic_captions` (`bg_color: "none"`, stroked, `y_anchor: 0.80`, `max_lines: 2`) and
`hud_badge` with `fill: "none"` — the same no-boxes rule as photo beats.

## Timing and audio for highlight reels

- Beat grid: 120 BPM → 0.5 s per beat = 15 frames at 30 fps. Trim every scene to a whole multiple of
  15 frames so cuts land on the beat; total ~60 s = 30 bars.
- The Movie Maker AVI audio (48 kHz stereo PCM) sliced per scene is the real game-SFX bed; mix it
  with the music bed, then `loudnorm=I=-14:TP=-2:LRA=11` to satisfy `qc_gate`.
- `words[]` for kinetic captions can be authored by hand (no TTS) — each `{word, start, end}` in
  scene-local seconds. Give a 2-word title both words the same window so they pop together.

## Assembly recipe when no storyboard engine is involved (cards + clips + score)

Used for a 45 s promo assembled from Blender hero plates, captured clips, PIL cards and the
project's own guitar score:

1. **Cards first, motion second.** Compose each card as a 1920×1080 PNG with PIL: plate → optional
   dim blend → bottom gradient (alpha ramp 0→~220 over the lower 45 %) → stroked text (stroke ≈
   size/18, black) → small top tag and a small bottom-right note. Then animate it with ffmpeg:
   `-loop 1 -framerate 30 -i card.png -t D -vf "zoompan=z='1+0.05*on/N':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=30,format=yuv420p"`.
   Slow zoom (0.03–0.07 over the scene) keeps the card alive; alternate zoom direction across
   repeated cards.
2. **Gameplay scenes = trimmed capture + RGBA caption overlay.** `-ss S -t D -i capture -i ov.png
   -filter_complex "[0:v]scale=1920:1080:flags=lanczos,format=yuv420p[v];[v][1:v]overlay=0:0,format=yuv420p"
   -frames:v round(D*30) -an -c:v libx264 -crf 17`. Encode every scene with identical params, then
   `-f concat -safe 0 -i list.txt -c copy`.
3. **Verify per-scene frame counts and total duration.** `-ss/-t` together with `-frames:v` can
   deliver one frame fewer than asked (119 instead of 120 → 3.967 s instead of 4.0 s); read each
   scene's `nb_frames` and fix the short one before concat, otherwise beat-aligned cuts drift.
4. **Measure every audio source before setting gains.** Sources differ enormously: a guitar score
   was −4.3 LUFS / TP −0.3 while the capture bed was −16.1 LUFS / TP +0.3. Set the bed gain from the
   measurement (score ≈ −15 dB under gameplay), build a duck envelope around gameplay scenes (0.42
   plateau, ~0.18 s ramps) and place each capture slice at its timeline offset plus a short fade.
   Add SFX accents from the new pack at the big cuts.
5. **Loudness: single-pass loudnorm is not enough at the strict gate.** First mux with
   `loudnorm=I=-14:TP=-2.5:LRA=11` can still land ~−15.2 LUFS / TP −0.8. Do the two-pass routine:
   pass 1 `-af loudnorm=I=-14:TP=-2:LRA=11:print_format=json -f null -` → parse `input_i`, `input_tp`,
   `input_lra`, `input_thresh`, `target_offset`; pass 2 with
   `loudnorm=I=-14:TP=-2:LRA=11:measured_I=…:measured_TP=…:measured_LRA=…:measured_thresh=…:offset=…:linear=true`
   (video `-c:v copy`). Linear mode can then overshoot TP (e.g. −14.3 LUFS at −0.3 dBTP) — finish
   with `alimiter=limit=0.891:level=disabled` (audio re-encode, video copy) and re-measure; that
   landed −14.4 LUFS / TP −1.0 dBTP.
6. **Telegram size split.** A 45 s 1080p30 master at CRF 17 is ~104 MB — above the ~50 MB bot
   upload limit. Make a second copy from the master: `-c:v libx264 -preset slow -crf 27` for video
   with the audio stream copied (≈20 MB), upload that, keep the master local. Send the poster JPG
   and a short SFX preview MP3 as extra bare `MEDIA:` lines.

## QC / publishing

- `qc_gate --format 16:9 --preset strict` expects 1920×1080, h264 yuv420p bt709, AAC 48 kHz,
  −14.0 ±1.0 LUFS, TP ≤ −1 dBTP and no silence > 0.61 s.
- `thumbnail_gen.py --storyboard board.json --out thumb.jpg` picks the best scene thumbnail; for
  gameplay a peak-action frame is a legitimate YouTube thumbnail.
- `publish_kit.py` only drafts; write the real description yourself: ≤5,000 chars, chapter
  timestamps (clickable chapters = the interactive part), source links, ≤4 hashtags.
- README display: GitHub strips `<video>`; ship a poster/GIF preview image linked to the MP4 file
  plus the YouTube link.
