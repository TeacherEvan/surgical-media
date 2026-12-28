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
   matchmaking — an on-screen corner tag such as `REAL IN-ENGINE · offline capture · scripted
   rivals` is the honest form; bare "REAL GAMEPLAY" reads as a live multiplayer match. Do not
   invent player counts (quote README-backed numbers only, e.g. "8-rider lobbies" only when
   `max_players` is 8), performance claims, testimonials, online capability, or the word "FREE"
   unless the README says so. Blender may render brief cut-ins from the actual game GLBs, but
   separate those hero renders from
   captured gameplay; never describe them as real-time gameplay footage.
4. Review the combined reel in playback and on a time-labelled contact sheet: every model must be
   identifiable, attacks must read in sequence, and the climax/CTA must not be hidden by particles,
   safe-zone collisions, or a shot change. Keep the final film one coherent deliverable when the
   brief asks for one video; standalone clips are supporting previews, not a substitute.

## Multiplayer-match look from an offline capture (roster rivals + the game's own HUD)

When the brief wants gameplay that reads as an actual multiplayer match being played, drive the
game's real multiplayer code path offline instead of faking overlays:

1. **Roster + proxies.** Fill `Match.players` with the local rider plus N rival rows (`user_id`,
   `display_name`, `color`, `vehicle`, `score`, `is_ready`) and `apply_lobby` a `playing` lobby row
   (set `my_user_id` to the local id). Rival `NetworkedBike` proxies spawn from the game's roster
   sync; drive each one every frame with a synthetic monotonic `state` broadcast
   (`{"id","p","r","t","d","n"}`) emitted on the backend facade's `broadcast_received`
   signal — the proxy lerps toward it (`1-exp(-14*dt)`) and carries a `Label3D` nameplate.
2. **Kills through the real handler.** Emit the `kill` broadcast (`killer` = local user id,
   `victim`, `token`) and let the game's handler run: score, kill feed, hitstop, streak callout
   ("RAMPAGE ×N" at ≥3) and victim hide/respawn. Mint the token fresh from the mock backend's
   `issue_shot` RPC (unknown, used or >10 s-old tokens are rejected); the host-side kill cooldown
   is 1 s of WALL clock — in Movie Maker (≈0.3 s wall per frame) kills ~20 frames apart pass.
3. **Repair the mock's placeholder victim row.** The offline mock echoes a victim row with
   `display_name: "TARGET"`, so kill-feed lines read "KIEPIE × TARGET". Seed the mock's own
   players dict with the real roster rows before loading the arena, and after each kill restore the
   victim's `display_name`/`color`/`vehicle` in both `Match.players` and the mock dict, and rewrite
   the last `KillFeed` label's text.
4. **Keep the HUD.** The MatchHud CanvasLayer is what makes the footage read as a live match —
   leave it visible and hide only the menu chrome (`HUD/MenuBtn`, `TouchHUD`). Call
   `_refresh_banner()` after setup (banner shows `score/kill_target`), toggle standings with
   `_on_toggle_scores()`, and bank standings by writing `Match.players[uid].score` plus the mock's
   `scores`/`kills` before the shot. The win panel ("<NAME> WINS") fires when `register_kill`
   reaches `lobby.settings.kill_target` — use a low target (e.g. 5) when the clip must reach it.
5. **Aim at a clear lane.** The arena centre line carries ramps: put duels on a clear offset lane
   with the rival 8–14 m straight ahead. A rival standing beyond a ramp is never hit — rockets and
   the horn-beam ray stop on the ramp geometry and nothing registers. Confirm each take by logging
   `hit_confirmed` frame indices and the final `STATE … score=N` in the capture script.
6. **Rival-weapon quirks.** LEA's horn beam takes its direction from the proxy's `basis.z` (not the
   shot payload) and a direct hit is lethal — freeze the proxy's yaw toward an offset point to stage
   a near-miss, or let it hit for a "they shoot back" beat. A rival `meteor` payload on EVAN is the
   Devil Hand (instant kill on the local player → "DOWN — RESPAWNING" → respawn at a spawn ring).
   LIGHTNING strikes need a 12–44 m aim: start ~14 m from the cluster so rivals stay readable.
7. After teleporting the local bike, call the chase rig's `snap_to_target()` so the camera does not
   swing in from the old position.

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

### `style_lint` and `production_check` on a hand-built gameplay board

`style_lint` is stricter than preflight on a hand-authored board. Zero findings requires:

- every flat scene carries a `camera` object (e.g.
  `{"mode":"zoom","zoom_start":1.02,"zoom_end":1.12,"easing":"ease_out_expo"}`) — most scenes
  without one flag `flat_motion`, and a single `easing` value repeated across the board flags
  `single_easing`;
- only preset-palette hex colours, black and white in elements (anything >70 RGB distance counts
  off-palette; >3 off colours, >3 saturated hues, or >3 `"glow": true` elements in one scene flag
  `off_palette` / `hue_sprawl` / `glow_overuse`);
- no `placeholder: true` element, every manifest asset shown by some `image` element
  (`unused_assets`), and no opaque text box (`kinetic_captions`/`quote_card` `bg_color: "none"`).

`production_check --project <dir>` expects in the project root: `preflight*.json`,
`relevance*.json` and `qc_report*.json` each with `"ok": true`; at least one mp4 > 100 KB; a file
matching `*contact*sheet*` / `*sample_sheet*` / `*review/*sheet*`; and `CREDITS.md` or
`credits.json`. Its `beat_sync` check only applies to scenes ≥5 s: on a trailer of sub-2 s cuts it
passes as long as at least one scene carries an `image` element — but `subject_imagery` and
`plate_relevance` score `image` elements per scene, and `clip_plate` is invisible to them, so give
**every** clip scene its own still `image` element (the custom renderer skips it when painting the
clip).

## Manifest entry for a captured still

```json
{
  "file": "assets/stills/mg_run.jpg",
  "query": "Kiepie Quad machine gun drum explosion gameplay",
  "title": "Kiepie Quad gameplay still — MG run",
  "source_url": "https://github.com/<owner>/<repo>",
  "license": "project-owned"
}
```

`query` is the provenance the relevance gate scores — write the beat's own query into it, not a
generic word like "gameplay". `license` must be an allowlisted token: `project-owned` for the
game's own captures and Blender renders of its own GLBs (allowlist: cc0, pdm, by, by-sa,
ai-generated, project-owned) — any other string is a monetization ERROR. Every `image.src` must
exist on disk (`asset_files_exist`). `credits` text passed to `qc_gate --credits` must contain each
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
5. Repeat the engine's transition + grade logic or every `transition` degrades to a hard cut: keep
   the previous scene's last pre-grade frame and blend it into the first `transition_sec` of the
   next scene with `render_engine._blend_transition(prev_tail, frame,
   ease_in_out_cubic(local_time / transition_sec), mode)`, then run
   `grader_for_board(board, W, H, seed)` on each frame before writing. Apply the scene `camera`
   zoom by cropping the decoded clip frame centre — pasted frames bypass the canvas camera — while
   `kinetic_captions` with `y_anchor` and `source_tag` set `cv.camera = None` and stay screen-fixed.

**Re-check durations after `style_apply` on a clip board.** `style_apply` enforces the platform hook window by rewriting `scenes[0].duration_sec` (observed: 1.67 s → 6.5 s). A hand-built board whose `clip_plate.frames` came from its own beat grid then mismatches its `duration_sec` and the total frame count (1350 → 1495), and the clip renderer fails with `clip ended early at frame N` after painting the hook scene. Read `style_changes.json` for `scenes/*/duration_sec` edits, assert `sum(round(s["duration_sec"] * 30))` equals the sum of every `clip_plate.frames`, and design scene 0 at ≥ the hook window (or give it enough footage) before styling.

`clip_plate.in_frame` is an **absolute frame index in the AVI, pre-roll included** — resolve it as the take log's `MARK shot_start` plus the beat offset (`shot_start` differs between takes of the same shot, e.g. 14 vs 12) and assert `in_frame + frames <= MARK shot_end` when building the board. Deriving it in the board builder from `caps/<shot>.log` keeps a re-captured take in sync with the board automatically.

**HUD-bearing clips want zoom 1.0.** The clip renderer implements the scene `camera` zoom by
cropping the decoded frame centre; a 1.03–1.14 push-in cuts the outer 1.5–7 % of each edge, which
is exactly where the in-game HUD puts its armour/weapon labels and kill-feed lines — they get
sliced mid-word. Set `camera.zoom_start = camera.zoom_end = 1.0` for every clip scene once the
capture carries its own HUD, and keep push-ins for HUD-less plates (the `camera` object must still
exist — `style_lint` flags `flat_motion`).

**Disjoint clip ranges + an audit pass.** `relevance_gate` only reports reused *plates*; it does
not notice two scenes replaying overlapping frames of the same avi. In the board builder collect
`[in_frame, in_frame+frames)` per avi and assert the ranges are disjoint (a payoff replay is fine
only if declared). Before the 7-minute render, dispatch a read-only audit (subagent) over the built
board: scene `duration_sec` against `clip_plate.frames`, per-avi overlaps, `in_frame` inside the
take's `shot_start..shot_end`, and every on-screen number against the repo README. That audit
reliably catches a hook-window `style_apply` duration rewrite, undeclared replays and claims the
docs do not support.

**Element order is load-bearing.** `elements[]` paints top-to-bottom and `paint_image` pastes an
opaque full-bleed plate: list `image` (and `clip_plate`) FIRST, then captions/tags. A caption
placed before the plate is invisible in `render_thumbnails` and on plate scenes — the clip
renderer skips `image` in clip scenes, so only the thumbnails betray it. Eyeball `--thumbnails`
before the long render. Also zero `fade_in_sec` / `fade_out_sec` on every scene that carries a
transition (keep a fade-in on scene 0 and a fade-out on the last scene).

**Decode + throughput.** MJPEG Movie Maker AVIs are all-keyframe, so
`ffmpeg -ss <in_frame/30> -i shot.avi -frames:v N -f rawvideo -pix_fmt rgb24 -` is frame-accurate;
read exactly W*H*3 bytes per frame and stop the pipe at N. Resize each frame to W*2×H*2
(BILINEAR) and paste into `cv.image`. Measured with PIL on llvmpipe: ~3.5 fps at 1080p with 2×
SSAA → 1350 frames ≈ 7 min, audio master ≈ 4 s. Render a 4 s slice (a `--limit-sec` flag) and cut
a 10-frame strip across the first flash cut before committing to the full run. Run the full
render in the foreground with a generous timeout (≥ 600 s; 45 s took 415–480 s) and never pipe its
stdout through `head`/`tail` — a closed pipe kills the encoder mid-render.

Caption style for 16:9 gameplay: `platform.caption_style = "sticker"` with boxless
`kinetic_captions` (`bg_color: "none"`, stroked, `y_anchor: 0.80`, `max_lines: 2`) and
`hud_badge` with `fill: "none"` — the same no-boxes rule as photo beats.

## Timing and audio for highlight reels

- **Measure the track's BPM before choosing a grid — never assume 120 BPM.** Estimate it from
  spectral-flux onsets (FFT flux + autocorrelation; the inter-onset median is the 8th-note unit),
  then derive the unit: 120 BPM → 0.5 s/beat = 15 frames at 30 fps; 144 BPM → 12.5 frames/beat and
  50 frames/bar. Trim every scene to a multiple of that unit so cuts land on the beat.
- **Quantize beat→frame boundaries with `int(math.floor(beat * frames_per_beat + 0.5))`.** Python's
  built-in `round()` is banker's rounding, so `round(12.5)`/`round(37.5)` flip up or down and the
  cut grid sits a frame either side of the beat.
- **Make the music file loop to a whole number of beats.** If the score's natural loop length is not
  an integer beat count (e.g. 15.2 s = 36.48 beats at 144 BPM), trim it to the nearest whole-beat
  length (15.0 s = 36 beats) with a ~45 ms fade-out at the tail and ~10 ms fade-in at the head; then
  `audio.music_wav`'s modulo loop preserves the beat grid across every repeat instead of drifting.
- The Movie Maker AVI audio (48 kHz stereo PCM) sliced per scene is the real game-SFX bed; mix it
  with the music bed, then `loudnorm=I=-14:TP=-2:LRA=11` to satisfy `qc_gate`.
- **Clean each capture-audio slice before mixing.** Slice levels swing ~30× between shots:
  `ffmpeg -ss <in/30> -t <dur+0.02> -i shot.avi -vn -ac 2 -ar 48000 -c:a pcm_s16le
  audio/cap/<scene>.wav`, then RMS-normalise every slice to a common target (~0.15 RMS, gain cap
  ~4×, peak cap 0.98). `audio_dsp` clamps `sfx_events[].intensity` to 1.0 and the schema caps
  `audio.music_level` at 0.5, so balance music vs gameplay by normalising the capture slices —
  not by pushing `music_level` past the cap. Name the event with an enum `sfx` value (`thud`,
  `pop`, `whoosh`, `chime`, …) and put the real recording in `wav`.
- **Loop and outro fades belong to the wav, not the board.** `audio_dsp` loops `music_wav` by
  modulo indexing with no fade options: fade the trimmed loop file's own head/tail (~8 ms in,
  ~45 ms out) and rescale the last ~1 s of the built master wav before muxing, or the 45 s cut
  ends on a clipped chord.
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
   with the audio stream copied (≈20 MB), upload that, keep the master local. Grain-heavy poster
   frames cost more: a 45 s 1080p master at CRF 18 landed 133 MB, CRF 27 → 27 MB, CRF 25 → 40 MB —
   pick the highest CRF (lowest quality number) that still lands under ~45 MB; CRF 25 fits the bot
   cap with visible detail. Send the poster JPG and a short SFX preview MP3 as extra bare `MEDIA:`
   lines.

## QC / publishing

- `qc_gate --format 16:9 --preset strict` expects 1920×1080, h264 yuv420p bt709, AAC 48 kHz,
  −14.0 ±1.0 LUFS, TP ≤ −1 dBTP and no silence > 0.61 s.
- `thumbnail_gen.py --storyboard board.json --out thumb.jpg` picks the best scene thumbnail; for
  gameplay a peak-action frame is a legitimate YouTube thumbnail.
- `publish_kit.py` only drafts; write the real description yourself: ≤5,000 chars, chapter
  timestamps (clickable chapters = the interactive part), source links, ≤4 hashtags.
- README display: GitHub strips `<video>`; ship a poster/GIF preview image linked to the MP4 file
  plus the YouTube link.
