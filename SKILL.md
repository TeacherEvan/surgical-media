---
name: surgical-media
description: "Use when building YouTube, TikTok or Reels social video."
version: 3.6.0
author: "TeacherEvan, Hermes Agent"
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    category: creative
    tags: [video, social-media, shorts, reels, tiktok, youtube, research, attribution, photography, image-first, ffmpeg, pillow, threejs, blender, tts, storyboard, safe-zones, licensing, qc]
    requires_tools: [terminal, read_file, write_file, search_files, web_search]
    related_skills: [video-production-pipeline, surgical-investigation, surgical-orchestration, surgical-audit]
---

# Surgical Media (v3.6.0) — Image-First Social Video Pipeline

Deterministic, monetization-safe path from a topic prompt to a verified MP4.
**The subject must be on screen.** Every capability ships as tested code (`tests/`).

**Triggers:** YouTube, Facebook or TikTok social video — Shorts, Reels, explainers, news,
comedy and multi-style hybrids that show their real subject with attributed licensed
photography, plus optional programmatic 2D/3D, TTS and hard QC.

**Scope boundary — animation briefs are not this pipeline.** This skill renders attributed
licensed photography. When a brief specifies animation, an anime/illustrated look, generated
characters or a synthetic world, switch to the generative path (`visual-production-pipeline`
AI-video-generation guide). Extract *every* requirement from a forwarded chat first; a
technically clean MP4 that ignores the brief is a failed deliverable. See
`references/music-video-pitfalls.md`.

## Step 1 — Mandatory intake

Confirm three inputs (ask only for what is missing):
- **Time**: 30 s / 60 s / 90 s / 3 min / 10 min.
- **Style**: Comedic, Serious, Formal, Catchy, Poetic, Artistic, or a tonal arc.
- **Platform**: YouTube Long 16:9 / Shorts 9:16, Facebook Feed 4:5 / Reels 9:16, TikTok 9:16, or master + adapted exports.
Resolve the contract: `python3 scripts/pipeline_preflight.py --time 60 --style comedic --platform tiktok --intake-out intake.json`

## Step 2 — Live spec & technique refresh

`python3 scripts/spec_refresh.py --check [--fetch] --out spec_report.json` (exit 3 = drift).
Probe the host with `python3 scripts/tool_probe.py --out capabilities.json`. Never render against an unverified assumption.

## Step 3 — Research & acquire subject imagery (BEFORE scripting)

Emit a brief against `schemas/investigation_brief.schema.json` (≥3 sourced facts →
visual anchors + `visual_assets`). Fetch licensed subject photographs **before** writing
narration — one query per beat, not one for the whole video:
`python3 scripts/fetch_scene_assets.py --input script.json --out-dir assets --subject "<subject>" --count 3`
(`--dry-run` prints the query plan; explicit per-scene `visual.query` wins).
Named real people require authentic photos (Wikimedia/Wikipedia/press rooms), never AI
stand-ins without approval: `scripts/media_harvester.py` (rejects mononyms — use
`fetch_assets.py --query` with a verified full name, and **visually curate every result**).
Log outlet/headline/date/URL per claim; keep `credits.json` + `CREDITS.md` with AI-disclosure flags.
If Openverse 429s or Commons search is busy, use the Wikipedia `pageimages` + Commons `imageinfo`
lookup documented in `references/lessons-learned.md`.

**Footage & interviews — `yt-dlp` is installed.** When the brief names a person, statement,
interview or event with real footage, pull it with `/usr/bin/yt-dlp` into `clips/`, credit
channel + title + URL in `CREDITS.md`, quote briefly from official sources, and extract stills
or composite via `references/video-sourcing-ytdlp.md` and `references/gameplay-footage.md`.

**Maximise real imagery.** Target a real licensed photo in **every** scene (100% coverage, not
just the 60% floor). Procedural overlays are accents **on** photos; never game `subject_imagery`
with `chat_bubble` / `social_post` / `map` mockups standing in for a real person.

## Step 4 — Write an image-directed beat script

`schemas/script.schema.json` supports `subject`, `kokoro_voice`, and per-scene `visual`:
`{"kind":"photo","query":"emperor penguin","fit":"backdrop_blur"}`.
`visual.image` pins a specific plate; `kind: "svg"|"3d"|"procedural"` opts out of auto-imagery
only when the visual itself carries meaning. One `visual.query` per distinct subject angle.

## Step 5 — Audio-first timing + image wiring

Never lock frames before audio. Normalize, align, wire plates, and lock style:
```bash
python3 scripts/tts_normalizer.py --input script.json --output script.spoken.json
python3 scripts/tts_align.py --input script.spoken.json --output storyboard.json \
    --voice en-US-ChristopherNeural --aspect 9:16 \
    --subject "<subject>" --assets-manifest assets/manifest.json --brief investigation.json   # --offline if no network
python3 scripts/style_apply.py --intake intake.json --board storyboard.json --out storyboard.styled.json
python3 scripts/storyboard.py storyboard.styled.json
```
`tts_align` strips `placeholder: true` filler, inserts full-bleed subject plates with Ken Burns
+ manifest attribution, and warns on unplated scenes. Standalone boards: `scripts/asset_wire.py`.
**Verify auto-wiring before styling:** print each scene's `image.src` vs `visual.query` and
rewire any round-robin mismatch from the manifest by scene id before `style_apply`.

**Local voice (default when installed).** `tts_align --engine auto` prefers local Kokoro-82M
(`af_heart` — this user's narration default) over edge-tts (no network/API key). Setup:
`bash scripts/setup_kokoro.sh` (caches ONNX model + voices to `~/.cache/surgical-media/kokoro`).
Word spans use phoneme lengths; `--engine edge` uses WordBoundary; `--offline` uses WPM.
**Duration is textual, not numeric:** `wpm` only affects `--offline`; to hit a Kokoro runtime,
shorten narration words and re-align (~161 wpm; 790–815 words ≈ 300 s; 15–17 word hook ≈ 6–8 s).
**Verify pronunciation before long renders:** check suspect proper nouns with
`engine.tokenizer.phonemize(word, "en-us")`, respell only demonstrably broken words in the spoken
script, restore real spellings in `narration`/`words[].word`, and get user approval on a short sample.

**Beat-to-image relevance is mandatory.** Every query must name the beat's actual subject, never
generic filler. Run `python3 scripts/relevance_gate.py --board board.json --manifest assets/manifest.json --report relevance.json`
before **any** render (or `pipeline_preflight.py --manifest …`) and inspect a per-beat contact sheet.

**Transitions (per-scene).** `scene.transition` (`cut`, `dissolve`, `dip_black`, `flash`,
`slide_left/right/up/down`, `zoom_punch`) + `transition_sec` (default 0.75 s). Vary at least two
kinds across the video; zero `fade_in_sec` on the incoming scene and `fade_out_sec` on the previous
scene around transitions so edge fades do not turn them into fades-from-black. Adding a new mode is
a three-place edit — `render_engine._blend_transition`, the `transition` enum in
`schemas/storyboard.schema.json`, and `storyboard.VALID_TRANSITIONS` (preflight validates through
the last two: a missing entry fails `storyboard_valid`).

`storyboard.styled.json` is the locked timeline. Estimate → thumbnails → render:
```bash
python3 scripts/render_engine.py --storyboard storyboard.styled.json --estimate
python3 scripts/render_engine.py --storyboard storyboard.styled.json --thumbnails /tmp/thumbs
python3 scripts/render_engine.py --storyboard storyboard.styled.json --output final.mp4 --quality final
```

## Step 5b — Narration ↔ visual beat sync (mandatory)

`tts_align` + `style_apply` leave roughly one plate per scene. Split multi-sentence scenes before rendering:
```bash
python3 scripts/narration_visual_sync.py --board storyboard.styled.json \
    --manifest assets/manifest.json --out storyboard.synced.json --report sync_report.json
```
- Splits at sentence/comma boundaries from `words[]` (`--max-beat 4.5`, `--min-beat 1.5`), wiring
  each beat's `image` with `start_sec` on its first word (`elements/media.py` cross-dissolves cleanly).
- **Mention anchors:** a word uniquely naming one manifest asset cuts its own beat at that word's
  `start_sec` and pulls that plate (`sync_report.json` → `mentions`). Give every named entity its own plate.
- Emits short on-screen credits (`creator · licence · source site`, no URL/title); full references
  stay in `CREDITS.md` / `CREDITS_QC.md`. Render and gate `storyboard.synced.json`; reject any
  multi-sentence scene with `beats == 1`.

**Platform parity:** run gates repeatedly after every edit (not once at the end), fan out research
with subagents, deliver 16:9 + 9:16 (+ 4:5) from one master, iterate v1→v4 via contact sheets,
and re-read `SKILL.md` after any compaction (`[SKILL_PRUNED]`). Details: `references/platform-parity.md`.

## Step 6 — Topic-matched intro & outro

No generic bumper. Short-form: 0.5–3 s hook + kinetic topic stamp readable muted; close with
callback/loop. Long-form: 3–10 s thematic cold-open; close with payoff, one CTA, and credit roll.

## Step 6b — Gameplay-footage briefs (game highlight reels)

Use captured stills in `image` elements (with beat `visual.query` in the manifest) plus custom
`elements[]` (`clip_plate`) composited via `SupersampledCanvas` + `elements.render_element`.
Hand-build `words[]` on a grid derived from the score's measured BPM (120 BPM = 15 frames/beat,
144 BPM = 12.5 frames/beat); `youtube_long` enforces 3–10 s intro text, outro CTA regex + credit,
and `style.preset == intake.style_preset`.
**Order `elements[]` image-first** (`image`, `clip_plate`, then captions/tags): `image` is an
opaque full-bleed plate, so a caption or `source_tag` listed before it is overpainted on plate
scenes and in `--thumbnails` (the clip renderer skips `image` when painting a clip scene).
Schema caps for gameplay boards: `audio.music_level` ≤ 0.5 and `sfx_events[].sfx` must be one of
the nine enum names (`thud`/`pop`/`chime`/`whoosh`/`trauma`/...) — put the real recording in
`wav` and keep `intensity` in 0.1–1.0; a non-enum name like `explosion` fails `storyboard_valid`.
**HUD-bearing capture → keep `camera.zoom` at `(1.0, 1.0)` on every clip scene.** The clip
renderer implements the camera zoom by cropping the decoded frame, so a 1.03–1.14 push-in slices
the in-game HUD, kill feed and weapon label off the frame edges (they sit in the outer ~1 % of the
frame). Keep push-ins for HUD-less plates only; the `camera` object must still exist.
**Staged rivals read as a live match:** leave the game's own MatchHud visible, feed rival
`NetworkedBike` proxies through the real roster + state broadcasts, send kills through the real
kill broadcast, and tag every scene `REAL IN-ENGINE · offline capture · scripted rivals` — never
bare "REAL GAMEPLAY", "LIVE" or "FREE" unless the README states it.
**Two board asserts before the long render:** every avi's `[in_frame, in_frame+frames)` ranges are
disjoint across scenes (`relevance_gate` only counts reused plates, not partial clip replays), and
a read-only audit pass (subagent) checks scene `duration_sec` against `clip_plate.frames`, range
overlaps and caption numbers against the repo README — that audit catches a hook-window
`style_apply` rewrite and unverifiable claims before a 7-minute render.
Details: `references/gameplay-footage.md`.

## Step 6c — Photo-essay boards (full-bleed photography, 16:9 long-form)

For a person/brand promo built from the subject's own photo archive, the board is 30–40 short
single-sentence scenes, one full-bleed plate each. Author `assets/manifest.json` yourself (own
photos: `license: "project-owned"`, short `attribution`), pin `visual.image` per scene and keep
`visual.query` equal to the asset's `query`.
**`assets[].file` is relative to the manifest's directory** (`curated/x.jpg`; `asset_wire` prefixes
`assets/` itself — `assets/curated/x.jpg` renders `assets/assets/curated/x.jpg`).
After `narration_visual_sync` run a post-pass — dedupe repeated `src`, overwrite `attribution`,
set caption colours, doc `fit: "backdrop_blur"`, vary camera, second timed plate for long scenes —
then gate. Kokoro word budget (~2.7 words/s → 480–500 words for 180 s), the strict-gate fix
table (`centered_hero` / `single_easing` / `unused_assets` / `off_topic_plate`), `beat_sync`
≥2-plate rule and render timings are in `references/photo-essay-boards.md`.
**Promo boards ship with layers, not just plates.** A gated photo board is still a narrated
slideshow: add a synthesized music bed (`audio.music_wav` + `music_level` 0.30, duck 0.72),
per-scene `transition` (`tts_align` leaves none → hard cuts), `source_tag` section kickers and a
contact end card (email / portfolio / WhatsApp), and make sure the outro narration contains a CTA
keyword (`link`, `watch`, `follow` …) or `style_apply` appends `[CTA: follow/subscribe]` to the
spoken text. Recipes for all four: `references/photo-essay-boards.md` §7.

## Step 7 — Hard QC gate (image-first is enforced)

```bash
python3 scripts/pipeline_preflight.py --board storyboard.synced.json --intake intake.json --brief investigation.json --manifest assets/manifest.json
python3 scripts/style_lint.py storyboard.synced.json --manifest assets/manifest.json
python3 scripts/qc_gate.py --video final.mp4 --format 9:16 --preset strict --frames-dir qc_frames --credits CREDITS_QC.md --json qc_report.json
python3 scripts/monetization_gate.py --board storyboard.synced.json --manifest assets/manifest.json --script script.spoken.json
python3 scripts/thumbnail_gen.py --storyboard storyboard.synced.json --out publish/thumbnail.jpg
```
`pipeline_preflight` fails (`subject_imagery`) if <60% of scenes show the subject, filler remains,
or brief `visual_assets` are unused. `style_lint` flags `no_subject_imagery`, `low_visual_coverage`,
`placeholder_visual`, `unused_assets`. Inspect `qc_frames/*_audit.png` for safe-box compliance.
**Telegram delivery:** send MP4s via `MEDIA:/absolute/path` (50 MiB cap — verify bytes; encode
`-crf 31 -preset slow -c:a copy` review copy if needed). A video upload that times out is dropped
silently: the photo in the same message arrives, `~/.hermes/logs/gateway.log` records
`video <name> unconfirmed (it may already be in the chat, not resending): Timed out`, and nothing
is retried. After every send grep that log for the filename; when it is unconfirmed, encode a
smaller copy (~25 MB at 1080p: `-preset medium -crf 31 -pix_fmt yuv420p -c:a aac -b:a 128k
-movflags +faststart`) and send it as the only MEDIA line of its own message.
**Explicit image-count requests:** count distinct `elements[].src` in the final board; add
beat-specific plates with staggered `start_sec`/`fade_in_sec` (never static grids or off-topic padding).

## Style archetypes & optional 3D accents

Per-scene `archetype`: `geometry_rig`, `doc_essay`, `code_report`, `mixed` (overlays on photos;
`references/archetypes.md`, `references/style-and-architecture.md`).
`scene_spec` routes to `threejs_*` / `blender_*` / `canvas_2d` (one hero 3D beat when structure
requires it; stdlib `software_3d_projection.py` always works; Blender never generates news/doc imagery).

## Step 8 — Production protocol (delivery contract)

Checklist in `references/production-protocol.md`:
1. ≥3 parallel research subagents → `investigation_brief.json`; script draft → revision pass.
2. Step 5b `narration_visual_sync.py`: ≥2 timed plates per multi-sentence scene; captions boxless and last.
3. Delivery matrix: 16:9 master + 9:16 Shorts (+ 4:5), each QC'd (`--min-formats 2` for briefings).
4. Re-run `pipeline_preflight`, `relevance_gate`, `style_lint`, `qc_gate`, `monetization_gate`, `contact_sheet`, `thumbnail_gen` after edits.
5. Review loop v1→v4 via contact sheet + stills; never ship v1 unseen.
6. Full decode clean, publish kit + `CREDITS_QC.md`, 1–3 lessons in `references/lessons-learned.md`, and `python3 scripts/production_check.py --project <dir>` → exit 0.
7. After compaction (`[SKILL_PRUNED]`), re-read `SKILL.md` before continuing.

## Editing & footage tools on this host

`auto-editor` (`~/.local/bin/auto-editor`, v31, EDL/silence cuts), `scenedetect` (`~/.local/bin/scenedetect`,
shot detection), `yt-dlp` (`/usr/bin/yt-dlp`, `references/video-sourcing-ytdlp.md`), `ffmpeg` (`loudnorm`, `silencedetect`).

## Entertainment pass — cinema physics & retention (opt-in)

For short-form explainers/hooks, compile a retention-first blueprint before the
normal image-first pipeline:

    python3 scripts/entertainment_director.py "why octopuses change color" \
        --out ./blueprint --seconds 30 [--sfx]

Writes `script.json`, `storyboard.json` (focal anchors), `timeline_edl.json`
(J/L cuts), `captions.ass` (safe-zone kinetic), `production_treatment.md`,
`gate_report.json`, optional `sfx/`. The director self-gates: 0 = SHIP (≥92),
2 = REVISE, 1 = BLOCK. `--sfx` is opt-in; synth slots stay muted by default.

Audit an existing board:

    python3 scripts/entertainment_gate.py --storyboard storyboard.json \
        [--audio mix.wav] [--out gate_report.json]

The gate builds a sawtooth tension curve per scene, flags flatline zones
(≥1.5 s at ≤0.02 tension/s, mean ≤0.35), and checks focal-anchor jumps across
cuts against 10% of the frame diagonal (>25% blocks). Physics: sub drops lead
with 110/220 Hz for phone speakers; the Shepard riser sweeps six octaves;
J-cuts lead audio, L-cuts let it run past picture; captions clamp and scale to
the safe box. Details: `references/entertainment-director-playbook.md`.

## Hard invariants

1. **Real subject photography on screen** — target 100% (≥60% floor); overlays/3D are accents, not substitutes.
2. **Images must MOVE — no static mosaic montages** — staggered `start_sec`/`fade_in_sec`, `kb_zoom`, never static grids.
3. **yuv420p or nothing** — H.264 high/4.2 + `+faststart` required for iOS/IG/TikTok.
4. **Audio before frames** — measured VO or explicit beats; no synthetic pads or WAV-less SFX.
5. **No linear motion** (`easings.py`), **2x supersample floor**, **safe zones load-bearing** (9:16 organic `(84,220)→(w-150,h-440)`, strict `x=65..888, y=288..1248`).
6. **Credits travel with plates** — short on-screen credit; full URLs/titles in `CREDITS.md` / `CREDITS_QC.md`; boxless stroked captions.
7. **Claims = code** — no NumPy in audio/geometry; Three.js/Blender optional; tests green before ship.

## Verification

`bash scripts/ci_gates.sh` (14 local gates; exit 3 = fail). Before delivery run
`ffmpeg -v error -i final.mp4 -f null -` (full decode pass). On this host run pytest with `TMPDIR=/tmp`
for snap-Chromium browser tests (`references/lessons-learned.md`).

## Gotchas

- `style_apply` can also **stretch** scene 0 to the platform hook window (e.g. 1.67 s → 6.5 s from `hook_max_sec`). On a hand-built gameplay board that silently desyncs every `clip_plate.frames` from its scene `duration_sec` and the total frame count, and the clip renderer dies with `clip ended early at frame N`. After styling, read `style_changes.json` for any `scenes/0/duration_sec` edit, assert `sum(round(duration*30)) == sum(clip_plate.frames)`, and author scene 0 at ≥ the hook length (or give it enough footage) before rendering.
- `style_apply` can clamp scene 0 shorter than its `vo_wav` if outside the intro window; re-voice or shorten narration and recompute `start_sec`.
- YouTube descriptions cap at 5,000 chars (keep full attributions in `CREDITS.md`, short credits in description); `qc_gate --credits` needs `CREDITS_QC.md` with exact `assets[].file` strings.
- Strict QC `no_dead_air` fails silences > 0.61 s (`ok: false` fails `production_check.py`); a lone
  ~0.64–0.7 s internal Kokoro pause is fixed without re-rendering: extract the 48 kHz audio, cut
  ~60 ms out of the pause in the WAV, remux `-c:v copy -c:a aac -ar 48000 -ac 2 -shortest`, re-run
  `qc_gate`. Never pad with synth audio.
- `style_apply` on `youtube_long` sets `caption_style: editorial` (pill near y≈1000); switch to `sticker` + boxless `kinetic_captions` (`bg_color: "none"`, `y_anchor: 0.80`, `attribution_y: 132`) for strict 16:9 safe-band compliance.
- Run `render_engine.py` sequentially; never treat a growing MP4 without `ffprobe` duration as done; treat Trash as intentional rejection; never re-split `words[]` token streams.
- After editing any script that writes the board (`narration_visual_sync`, `style_apply`, `asset_wire`), regenerate the board and check one changed field (e.g. an `attribution` string) before starting the full render — a stale board silently renders the old content for the whole 20-minute run.
- `render_thumbnails` / `contact_sheet.py` paint `image` elements opaquely — a caption or tag placed before the `image` in `elements[]` disappears from stills and thumbnails. Run `--thumbnails` and eyeball them before any long render; a 1080p gameplay render (2× SSAA, per-frame clip decode) runs ~3.5 fps, so 45 s ≈ 7 min.
- When the brief asks for a finished video ("create … and send it"), an intermediate stage — captures done, board green — is not a stopping point: finish render → QC → delivery in the same pass. Ending the turn with "say go and I'll render" reads as quitting.
- Light-ground style presets (`punchy_pop` for `style: comedic`, `soft_clay`) resolve `kinetic_captions` to dark ink: on full-bleed photos captions come out near-black. Set explicit caption props per scene (cream ink + dark stroke, `bg_color: "none"`; recipe in `references/photo-essay-boards.md`).
- `narration_visual_sync` re-emits the same plate at every beat when a scene's pool holds one asset (it re-fades and re-zooms → pumping); dedupe consecutive same-`src` images in a post-pass. `format_attribution` formats `project-owned` as `Project-Owned` (override with a shorter custom credit if desired).
- `production_check._find_board` prefers canonical `storyboard.synced.json` / `board.synced.json` over `*synced*.json` backups (still good practice to name backups `*.bak`). Its `beat_sync` needs ≥2 distinct image `start_sec` on scenes ≥5 s with ≥10 words, and adding a second plate requires widening `scene.visual.query` so `relevance_gate` (≥0.25 overlap) passes for every plate.
- Background shell redirects are noclobber: `python3 … > render.log` fails with "cannot overwrite existing file" when the log exists — the run never starts and the stale log reads like a fresh failure. `rm -f render.log` first in the same command.
- strict `style_lint` on plain photo boards also trips `centered_hero` (drop the explicit `box` key on image elements; the renderer defaults to full frame) and `single_easing` (vary `camera.easing`/`zoom_end`/pan per scene).
- `ffmpeg -vf fps=1/5,…,tile` contact sheets can show black tiles at seconds whose real frame is fine — confirm with `ffmpeg -ss <t> -frames:v 1` before chasing a black frame.

## References

`references/lessons-learned.md` · `references/production-protocol.md` · `references/platform-parity.md` · `references/video-sourcing-ytdlp.md` · `references/music-video-pitfalls.md` · `references/gameplay-footage.md` · `references/photo-essay-boards.md` · `references/mcp-toolkit.md` · `references/specs-licensing-compliance.md` · `references/entertainment-director-playbook.md` · `{style-and-architecture,pipeline-scripts,render-templates,storyboard-guide,archetypes,ffmpeg-encoding,job-workflow,video_fast_path}.md` · `examples/photo_essay_storyboard.json`.
