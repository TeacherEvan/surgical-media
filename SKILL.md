---
name: surgical-media
description: "Use when building YouTube, TikTok or Reels social video."
version: 3.4.0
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

# Surgical Media (v3.4.0) — Image-First Social Video Pipeline

Deterministic, monetization-safe path from a topic prompt to a verified MP4.
**The subject must be on screen.** Every capability ships as tested code (`tests/`).

**Triggers:** YouTube, Facebook or TikTok social video — Shorts, Reels, explainers, news,
comedy and multi-style hybrids that show their real subject with attributed licensed
photography, plus optional programmatic 2D/3D, TTS and hard QC.

**Scope boundary — animation briefs are not this pipeline.** This skill renders attributed
licensed photography. When a brief specifies animation, an anime/illustrated look, generated
characters or a synthetic world, do not substitute a photo montage and present it as the deliverable:
switch to the generative path (see the `visual-production-pipeline` skill's AI-video-generation reference).
If the brief arrives as a forwarded chat, extract *every* requirement first — animation style, story
edits, the exact ending and any audio edits — then choose the pipeline that can satisfy them. A
technically clean MP4 that ignores the brief is a failed deliverable; say so rather than defending
the pipeline. See `references/music-video-pitfalls.md`.
## Step 1 — Mandatory intake

Before research or render, confirm three inputs; ask only for what is missing:
- **Time**: 30 s / 60 s / 90 s / 3 min / 10 min.
- **Style**: Comedic, Serious, Formal, Catchy, Poetic, Artistic, or a tonal arc.
- **Platform**: YouTube Long 16:9 / Shorts 9:16, Facebook Feed 4:5 / Reels 9:16, TikTok 9:16, or master + adapted exports.
Resolve the contract: `python3 scripts/pipeline_preflight.py --time 60 --style comedic --platform tiktok --intake-out intake.json`
## Step 2 — Live spec & technique refresh

`python3 scripts/spec_refresh.py --check [--fetch] --out spec_report.json` (exit 3 = drift).
Probe the host with `python3 scripts/tool_probe.py --out capabilities.json`. Never
render against an unverified assumption.
## Step 3 — Research & acquire subject imagery (BEFORE scripting)

Emit a brief against `schemas/investigation_brief.schema.json` (≥3 sourced facts →
visual anchors + `visual_assets`). Fetch licensed subject photographs **before** writing
narration — one query per beat, not one for the whole video:
`python3 scripts/fetch_scene_assets.py --input script.json --out-dir assets --subject "<subject>" --count 3`
(`--dry-run` prints the derived query plan; explicit per-scene `visual.query` wins).
Named real people require authentic photos (Wikimedia/Wikipedia/press rooms), never
AI stand-ins without approval: `scripts/media_harvester.py`. Log outlet/headline/date/URL
per claim; keep `credits.json` + `CREDITS.md` with AI-disclosure flags.

If Openverse rate-limits (HTTP 429) or Commons search is busy, fall back to Wikipedia
`action=query&titles=<Article>&prop=pageimages&pithumbsize=1920&redirects=1&format=json`
for the lead image filename, then Commons
`action=query&titles=File:<file>&prop=imageinfo&iiprop=url|extmetadata|size&iiurlwidth=1920&format=json`
for thumb URL, author, licence and source page — this avoids the search index. Prefer short
queries and paced requests; never let missing beats fall back to round-robin plates. Details:
`references/lessons-learned.md`.

**Footage & interviews — `yt-dlp` is installed.** When the brief names a person, a
statement, an interview or an event with real footage, pull it with `yt-dlp`
(`/usr/bin/yt-dlp`, run in the terminal) into `clips/` and add it to the final
product (clip element or extracted still). Credit channel + title + URL in
`CREDITS.md`; prefer official sources and quote briefly. Recipes and licence
guardrails: `references/video-sourcing-ytdlp.md`.

**User preference — maximise real imagery.** Always aim for a real licensed photo in
**every** scene (100% coverage), not the 60% gate minimum. AI slop is rampant when
real images are absent; procedural overlays are accents **on** photographs, never a
substitute. Never satisfy the image-first gate with fabricated `chat_bubble` /
`social_post` / `map` mockups standing in for a person. `media_harvester.py` rejects
mononyms (`Sneako`, `Asmongold`, `Tectone`, `QTCinderella`, `Emiru`) — use
`fetch_assets.py --query` with a verified full name, and **visually curate every
result** (keyword search returns false positives). See `references/lessons-learned.md`.
## Step 4 — Write an image-directed beat script

`schemas/script.schema.json` now supports `subject` and per-scene `visual`:
`{"kind":"photo","query":"emperor penguin","fit":"backdrop_blur"}`.
`visual.image` pins a specific plate; `kind: "svg"|"3d"|"procedural"` opts a beat
out of auto-imagery only when the visual itself carries meaning. One `visual.query`
per distinct subject angle — never leave every scene to generic filler.
## Step 5 — Audio-first timing + image wiring

Never lock frames before audio. Then wire the fetched plates into the board:
```
python3 scripts/tts_normalizer.py --input script.json --output script.spoken.json
python3 scripts/tts_align.py --input script.spoken.json --output storyboard.json \
    --voice en-US-ChristopherNeural --aspect 9:16 \
    --subject "<subject>" --assets-manifest assets/manifest.json --brief investigation.json   # --offline if no network
python3 scripts/style_apply.py --intake intake.json --board storyboard.json --out storyboard.styled.json
python3 scripts/storyboard.py storyboard.styled.json
```
`tts_align` strips generic `placeholder: true` filler, inserts full-bleed subject
plates with Ken Burns + manifest attribution, and warns on unplated scenes. Standalone
boards: `python3 scripts/asset_wire.py --board board.json --manifest assets/manifest.json --out board.wired.json`.

**Verify auto-wiring before styling.** After `tts_align --assets-manifest`, print each
scene's `image.src` and compare it to that scene's `visual.query`; `asset_wire` can pick a
plate from another beat (round-robin) even when a matching query exists. Rewire each
scene's `image` element (`src`, `attribution`) explicitly from the manifest by scene id
before `style_apply`; do not accept a cross-topic plate just because preflight passes.

**Local voice (default when installed).** `tts_align --engine auto` prefers the
local Kokoro-82M engine over edge-tts — no network, no API key, default voice
`af_heart`. One-time setup: `bash scripts/setup_kokoro.sh` (creates a Python 3.12
venv, downloads the 89 MB quantised ONNX model + voice bank to
`~/.cache/surgical-media/kokoro`). Override with `--engine kokoro --kokoro-voice
`af_heart` (or a script-level `kokoro_voice` field). Kokoro's export has no duration
output, so word spans are allocated from the model's own phoneme lengths. Keep
`--engine edge` for the old network path, or `--offline` for WPM estimates.

**Beat-to-image relevance is mandatory — count targets never justify filler.**
Every query must name the beat's actual subject (game, publisher, franchise,
event), never a generic concept ("gaming", "controller", "arcade", "LAN party").
If a beat has no topic-specific licensed photography, use fewer plates and say so.
`fetch_scene_assets.py` records the query on every manifest entry; that provenance
is what the gate checks. Before **any** render:
`python3 scripts/relevance_gate.py --board board.json --manifest assets/manifest.json --report relevance.json`
(`pipeline_preflight.py --manifest assets/manifest.json` runs the same check). It
fails untracked and off-topic plates. Review a per-beat contact sheet before
committing hours of render time.

**This user's narration default: local Kokoro `af_heart`** (the female voice used in their news digests). Never substitute edge-tts or a cloud TTS service without explicit approval; if the runtime is absent, run `bash scripts/setup_kokoro.sh` on the render host before scripting.

**Duration is textual, not numeric.** A script `wpm` field and `--wpm` only feed
`--offline` estimates; with `--engine kokoro` the board duration is the measured
length of the synthesised audio. To hit a target runtime, shorten the narration
words and re-run `tts_normalizer` + `tts_align`; check the printed total BEFORE
rendering. Never try to fix a too-long Kokoro board by raising `wpm`.

**5-minute long-form calibration (Kokoro `af_heart`):** measured ~161 wpm; 790–815 words
lands 295–305 s. A 20-scene comedy-news roundup (hook + rundown + 2 scenes per story +
wrap + CTA) at ~40 words per scene measures ~302 s. Keep the hook 15–17 words (~6–8 s).

**Verify pronunciation before any long render.** Kokoro mangles proper nouns — the
user heard `lawyers` as "liers". Check suspect words with Kokoro's own phonemiser
(`engine.tokenizer.phonemize(word, "en-us")`) and respell **only** where the default
is demonstrably wrong (`lawyers → law-yers`, `Hasan → ha-sahn`, `Kabul → kah-bul`);
over-aggressive hyphenation makes things worse. Apply respellings to the spoken
script only and restore correct spellings in `narration` / `words[].word`. Render a
short sample (hook + names), give the user the path and get approval before shipping
a full render. See `references/lessons-learned.md`.

**Transitions (per-scene, keep the eye moving).** Scene objects take `"transition"`
and `"transition_sec"` (default 0.75 s): `cut` (default), `dissolve`, `dip_black`,
`flash`, `slide_left` / `slide_right` / `slide_up` / `slide_down` (push), `zoom_punch`
(the new scene lands with a scale punch). Vary them across the video — at least two
kinds, never the same move on every cut: `flash`/`slide_*` on punchy story changes,
`zoom_punch` on hooks, `dissolve` on calm turns, `dip_black` on a chapter break.
Transitions are scene-level — image-element swaps inside a scene stay cross-fades
(`fade_in_sec`) plus Ken Burns drift. When a scene carries a transition, set
`fade_in_sec: 0` on it and `fade_out_sec: 0` on the previous scene: the default
0.25 s scene-edge fades otherwise turn the move into a fade-from-black.

`storyboard.styled.json` is the single locked timeline. Then estimate → thumbnails → render:
```
python3 scripts/render_engine.py --storyboard storyboard.styled.json --estimate
python3 scripts/render_engine.py --storyboard storyboard.styled.json --thumbnails /tmp/thumbs
python3 scripts/render_engine.py --storyboard storyboard.styled.json --output final.mp4 --quality final
```
## Step 5b — Narration ↔ visual beat sync (mandatory)

`tts_align` + `style_apply` leave roughly one plate per scene, so a 10–17 s scene with
2–3 sentences stares at a single photo while the narration moves on. Fix it before rendering:

```
python3 scripts/narration_visual_sync.py --board storyboard.styled.json \
    --manifest assets/manifest.json --out storyboard.synced.json --report sync_report.json
```

- Splits each scene at sentence boundaries from `words[]` (long sentences split at commas) so no
  visual holds longer than `--max-beat` (default 4.5 s; `--min-beat` 1.5 s merges fragments).
- Gives every beat its own full-bleed image element whose `start_sec` lands on the beat's first
  word (`scripts/elements/media.py` honours `start_sec`; it defaults to 0 for old boards).
- Picks plates only from the scene's own manifest query (tokens within 1 of the best match —
  never a single-token off-topic filler) and copies the attribution; if the manifest has no
  confident match it falls back to the scene's existing plates.
- **Mention anchors — who/what the narration names must be on screen at that word.** A
  word that uniquely names one manifest asset (a person, a company, an object) cuts its
  own beat at that word's `start_sec` and pulls that asset's plate; `sync_report.json`
  lists them under `mentions`. Give every named entity its own plate in the manifest
  (and `visual.query` naming it) so the anchor can fire — never let a name fall through
  to a generic scene plate.
- Attribution written to the board is the short on-screen credit (`creator · licence ·
  source site`, no URL/title); the URL and title stay in `CREDITS.md` / `CREDITS_QC.md`.
- Render and gate `storyboard.synced.json` (not the old board). Reject any scene whose report
  row shows `beats == 1` while its narration has 2+ sentences.

**Platform parity — why OpenCode runs come out bigger (same skill, same model class).**
OpenCode video projects ran on a free flash-tier model and still delivered 16–28 scene, 3–5 minute,
multi-format videos: the difference is execution behaviour, not the LLM. Reproduce it in Hermes:
- Run the gate chain repeatedly — strong runs called `pipeline_preflight` 5–22×, `relevance_gate`
  up to 11×, `qc_gate` 8–12×, `style_lint` 2–5×, `monetization_gate` up to 7× and `ci_gates` 3×
  per project; re-run the relevant gate after EVERY board/asset fix, not once at the end.
- Fan out research and verification with subagents (`delegate_task`; OpenCode used 3–11
  `subagent` calls per project) instead of researching alone.
- Deliver multiple formats from one master: adapt the board to 16:9, 9:16 and 4:5 with a separate
  render and QC per format.
- Close the review loop: sample frames / contact sheet → fix → re-render (v1 → v4) → publish
  (`thumbnail_gen`, `publish_kit`, description, `CREDITS_QC.md`).
- After a Hermes context compaction loaded skill text is dropped (`[SKILL_PRUNED]`): call
  `skill_view` on this skill again before resuming a video task — never work from the summary.
- Never stop at the script: `tts_align` → `style_apply` → Step 5b sync → gates → render →
  `qc_gate` → delivery. Measurement and trace queries: `references/platform-parity.md`.

## Step 6 — Topic-matched intro & outro

No generic bumper. Short-form: 0.5–3 s hook + kinetic topic stamp readable muted;
close with a callback/loop. Long-form: 3–10 s thematic cold-open; close with payoff,
one CTA and a credit roll from `CREDITS.md`.
## Step 6b — Gameplay-footage briefs (game highlight reels)

When the subject is a game's own footage (highlight reel, trailer, README demo), the subject plate
is a still extracted from the capture — not stock photography. Capture with the
`godot-gameplay-capture` skill, then:
- Keep one `image` element per scene pointing at a captured still listed in the manifest with the
  beat's own `visual.query` — that passes `subject_imagery` and `plate_relevance` honestly. Put the
  moving-footage reference in a custom element on `elements[]` (scene objects are
  `unevaluatedProperties: false`, so unknown scene-level keys fail the schema; element items allow
  extra properties) and composite clip frames under the painted overlays instead of the still.
- No narration needed: hand-build the board with `words[]` for timed kinetic captions on the beat
  grid (120 BPM → 0.5 s beats, every scene a multiple of 0.5 s). `tts_align` is for voiced pieces.
- `youtube_long` enforces a 3–10 s first scene carrying topic text, and a last scene whose text
  matches the CTA regex (`subscribe|follow|link|watch|next|share|comment|like|see more|read more`)
  plus an element with `attribution` (or a `source_tag`). `style catchy` → preset `tech_blueprint`,
  `comedic` → `punchy_pop`; `style.preset` must equal the intake's `style_preset`.
- `render_engine` has no video element — gameplay scenes need a small compositor reusing
  `canvas.SupersampledCanvas` + `elements.render_element` over decoded clip frames at 2× supersample.
Field rules and manifest shape: `references/gameplay-footage.md`.

## Step 7 — Hard QC gate (image-first is enforced)
```
python3 scripts/pipeline_preflight.py --board storyboard.styled.json --intake intake.json --brief investigation.json
python3 scripts/style_lint.py storyboard.styled.json --manifest assets/qc_manifest.json   # basename-only file values
python3 scripts/qc_gate.py --video final.mp4 --format 9:16 --preset strict --frames-dir qc_frames --credits CREDITS_QC.md --json qc_report.json
python3 scripts/monetization_gate.py --board storyboard.json --manifest assets/manifest.json --script script.spoken.json
python3 scripts/thumbnail_gen.py --storyboard storyboard.json --out publish/thumbnail.jpg
```
`pipeline_preflight` fails (`subject_imagery`) if <60% of scenes show the subject, if
filler remains without its own visual, or if brief `visual_assets` are never shown.
`style_lint` flags `no_subject_imagery`, `low_visual_coverage`, `placeholder_visual`,
`unused_assets`. `style_lint --manifest` compares manifest `file` values to image `src`
basenames — give it a basename-only QC manifest; use board-relative paths for
`pipeline_preflight` / `relevance_gate`. Inspect the audit PNGs (Frame 1 / mid / outro)
for safe-box compliance.

**Telegram delivery:** finish by sending MP4s in-chat with `MEDIA:/absolute/path`;
keep the full-res master on disk. The bot upload cap is 50 MiB — verify bytes, not `ls -h`.
A 5-minute 1080p motion-heavy master is ~166 MB at CRF 18; CRF 27 is still ~66 MB;
`-crf 31 -preset slow -c:a copy` lands ~48 MB. Encode a review copy and re-check byte
size before sending:
`ffmpeg -i final.mp4 -c:v libx264 -preset slow -crf 31 -pix_fmt yuv420p -profile:v high -level 4.2 -c:a copy -movflags +faststart final_telegram.mp4`.

**Explicit image-count requirements:** when the user specifies a minimum number of
images used, count distinct `elements[].src` values in the final styled board —
files downloaded into `assets/` do not count. One plate per scene yields only the
scene count. To raise it, fetch **more beat-specific plates** (one query per beat)
and add distinct `image` elements with increasing `fade_in_sec` in draw order
(each later opaque plate covers the previous one), keeping `kinetic_captions`
last so text stays above the plates. Give each added plate its own fade/dissolve
and Ken Burns drift; never bake several plates into one static grid. **Relevance
beats count:** never pad with unrelated plates to hit a number — run
`relevance_gate.py` before rendering and prefer fewer on-topic plates over
generic filler.
## Style archetypes

Per-scene `archetype`: `geometry_rig` (fast kinetic gags), `doc_essay` (photo essay +
charts), `code_report` (DAGs/diffs), `mixed`. Archetypes are **overlays on photos**,
not replacements. Field guide: `references/archetypes.md`; matrix: `references/style-and-architecture.md`.
## 3D backends (optional accent only — never the default)

`scene_spec` routes to `threejs_*`/`blender_*`/`canvas_2d` (categories: exploded_hardware_3d,
orbital_or_field_3d, organic_serpent_3d, network_topology_3d, external_asset_3d).
Use one hero 3D beat when it explains structure a photo cannot; never fill a whole
video with procedural geometry. Stdlib `software_3d_projection.py` always works.
**User constraint:** Blender never generates news or documentary imagery; it may
only polish footage that has already been rendered. Real-world subjects always
come from licensed photographs.
## Step 8 — Production protocol (delivery contract)

One-pass renders are the floor, not the standard. The OpenCode runs that produced
the strongest videos did the full loop — run it on every project (checklist:
`references/production-protocol.md`):

1. Research fan-out: ≥3 parallel research subagents → `investigation_brief.json`
   before scripting; script draft → revision pass with per-scene word budgets.
2. Per-beat plates: Step 5b `narration_visual_sync.py` report shows ≥2 timed
   plates per multi-sentence scene (no plate > 4.5 s); overlay typography where
   the style calls for it; captions boxless and last.
3. Delivery matrix: 16:9 master + 9:16 Shorts (+4:5 feed) from the same locked
   audio timeline, each QC'd (`--min-formats 2` for non-Shorts briefings).
4. Gates after **every** board edit: `pipeline_preflight` (10–20 runs is
   normal while wiring), `relevance_gate`, `style_lint`, `qc_gate` per format,
   `monetization_gate`, `contact_sheet` look review, `thumbnail_gen`.
5. Review loop: contact sheet + stills → concrete fixes → re-render (v1→v4);
   never ship a first render unseen.
6. Close-out: full decode clean, publish kit + `CREDITS_QC.md`, write 1–3
   lessons back to `references/lessons-learned.md`, and run
   `python3 scripts/production_check.py --project <dir>` → must exit 0.
7. After any context compaction: `skill_view('surgical-media')` again before
   continuing (Hermes replaces loaded skill text with `[SKILL_PRUNED]`).

## Editing & footage tools on this host

- `auto-editor` (`~/.local/bin/auto-editor`, v31) — automatic edit decisions from audio
  activity / motion (tightens interviews and talking-head footage):
  `auto-editor clip.mp4 --quiet -o trimmed.mp4` or export an edit list:
  `auto-editor clip.mp4 --export final_edl.json`.
- `scenedetect` (PySceneDetect, `~/.local/bin/scenedetect`) — shot-boundary detection on
  downloaded footage: `scenedetect -i clip.mp4 detect-adaptive list-scenes save-images`
  (cut at the detected boundaries, or just survey what is in the clip).
- `yt-dlp` (`/usr/bin/yt-dlp`) — pull interviews, press conferences and official clips:
  see `references/video-sourcing-ytdlp.md`.
- `ffmpeg` — trims, concat, loudness (`loudnorm`), `silencedetect`.

## Hard invariants

1. **Real subject photography on screen** — a licensed photograph in **every** scene where possible (target 100%; ≥60% is only the hard floor). SVG/map/mockup/3D are overlays, not substitutes; no filler-only beats and no default-3D-and-captions videos. Never game this gate with UI-card mockups.
2. **Images must MOVE — no static mosaic montages.** Multiple plates in a scene must phase in and out on their own timing (staggered `fade_in_sec` / cross-dissolve, `kb_zoom` Ken Burns drift, subtle parallax or camera move), each with its own attribution. A 5x2 grid of images baked into one static JPEG is explicitly NOT acceptable — that is lazy compositing, not video. Use one `image` element per plate with per-element timing, or precompose per-plate frames; only use a mosaic if the user explicitly approves it in advance. If a renderer is too slow with many image elements, reduce the frame cost — never flatten the plates into a still.
3. **yuv420p or nothing** — RGBA/yuv444p fails iOS/IG/TikTok.
4. **Audio before frames** — counts from measured VO or explicit beats.
5. **No linear motion** (`easings.py`); **2x supersample floor**; **safe zones load-bearing** (organic 9:16 `(84,220)→(w-150,h-440)`; strict ad-safe `x=65..888, y=288..1248`).
6. **Credits travel with plates** — manifest attribution on every `image`; captions/credits stay boxless. On-screen credit is the short line (`creator · licence · source site`) — it must not block the picture; full reference (title + URL) lives in `CREDITS.md` / `CREDITS_QC.md`.
7. **Claims = code** — no NumPy in audio/geometry; Three.js/Blender optional; tests green before ship.
## Verification

`bash scripts/ci_gates.sh` — examples → ruff → format → mypy --strict → pytest →
schema metaschema → thumbnails (2D + **photo** + hybrid 3D + Three.js 3D) → draft
render + ffprobe QC → style_lint (advisory) → jobs → loudness/safe-zone audit. Exit 3 = fail.
Before delivery also run a FULL decode pass (`ffmpeg -v error -i final.mp4 -f null -`); a
file can pass ffprobe header checks with a valid duration yet contain hundreds of
invalid H.264 NAL units from a concurrent/interrupted render. Any decode error means
re-render — never ship it. On this machine run pytest with `TMPDIR=/tmp`: the
snap-confined Chromium browser tests (live Three.js / SVG raster) fail under the hidden
Hermes scratch TMPDIR with a profile/SingletonLock error and pass elsewhere.
## Gotchas

- `edge-tts` needs network → local Kokoro (`--engine auto`/`kokoro`) is preferred when installed; `--offline` uses WPM estimates. Measured WordBoundary beats win on the edge path.
- **`style_apply` can clip a scene shorter than its VO stem.** If the first scene falls outside the intro window (3–10 s on `youtube_long`, 0.5–3 s on `shorts`) it is clamped to the midpoint (6.5 s / 1.75 s) while `vo_wav` keeps its original length; a 7.6 s long-form hook inside 3–10 s is left alone. The next scene then starts on time while the old narration is still playing — audible overlap at the top. After `style_apply`, assert every scene's `duration_sec >= vo_wav` length; if not, regenerate a short intro stem (Kokoro) or restore the unstyled duration. Fix already-rendered MP4s without re-rendering frames: rebuild a mono 48k master by pasting each stem at its `start_sec` and truncating to `duration_sec`, then `ffmpeg -c:v copy -map 0:v -map 1:a ... -af loudnorm=I=-14:TP=-2:LRA=11`. Verify with `silencedetect`: the intro gap must be clean before the next scene starts.
- No word re-splitting: wrap the measured token stream.
- Photos: `image` (cover|contain|backdrop_blur) + `kb_zoom`; `Image.blend` fades. 9:16 default `backdrop_blur`; auto credit at y≈1060 sits **above** captions (`y_anchor≈0.6`) — do not move it to 1150.
- **YouTube descriptions are capped at 5,000 characters.** `CREDITS.md` with 100+ per-image attributions is ~24K chars and YouTube rejects it. Publish a separate plain-text description: short hook, scene timestamps, source links, AI/imagery disclosure, <=4 hashtags — then keep the full attribution list as a companion file, not pasted into the description box.
- Rebuilding a master WAV: preserve the source channel count. Render engines often write 48 kHz **stereo** masters even when Kokoro stems are mono — duplicating a mono intro into interleaved stereo and slicing by `duration * rate * channels * samplewidth` avoids a half-length timeline and shifted audio.
- `qc_gate`'s `credits_assets_listed` check compares exact `assets[].file` strings against the credits text. A human-readable `CREDITS.md` listing titles/licenses fails even when every plate is attributed; emit a companion `CREDITS_QC.md` with one `<filename> — <attribution>` line per asset and pass that to `--credits`.
- Strict QC's `no_dead_air` fails any silence longer than 0.61 s. When a narration stem is shorter than its scene, regenerate the stem to fit the scene or re-time the board; never leave a long silent tail and never pad with synthetic audio. An **internal** Kokoro pause just over the limit (0.62–0.70 s) is fixed without re-rendering: locate the span with `ffmpeg -af silencedetect=noise=-50dB:d=0.45`, cut ~60–80 ms out of the middle of that silent span in the 48 kHz master WAV, remux with `ffmpeg -i final.mp4 -i fixed.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest out.mp4`, then re-run `qc_gate` — cut only silence, never speech. Always read `qc_report.json["ok"]`: a report with `ok: false` (e.g. one 0.64 s internal pause) in an old project means the strict gate was never passed — `production_check.py` fails on it.
- Never stack opaque `quote_card`/dark boxes on a photo; captions and credits are stroked, boxless.
- Clean audio: no synthetic pads or procedural SFX (`pop`/`chime`/…) without a real `wav`; use `trauma` for camera-only shake.
- `meta.visual_intent` (`procedural_showcase`/`style_reference`/`abstract_art`) is the **only** imagery-gate opt-out, for genuine abstract work.
- **No black/opaque text boxes on photographs.** Set `hud_badge` / `source_tag` `fill: "none"` (boxless stroked text + underline); remove `map`, `code_terminal`, `social_post`, `chat_bubble`, `phone_frame`, `app_toast`, `scaling_chart`, `system_architecture` cards instead of layering them on a photo.
- A growing MP4 is not a finished render: until ffmpeg writes the moov atom, `ffprobe` reports no duration. Treat an export as complete only when `ffprobe` returns the expected duration AND the size is stable across two checks.
- Run full `render_engine.py` jobs **sequentially** — parallel encoders can kill ffmpeg mid-render.
- Files in Trash are an intentional rejection, not cleanup: ask why before restoring them.
- One natural ~0.7 s narration pause is acceptable; do not add a synthetic pad to silence it.
- **Explicit `visual.image` can silently drop attribution.** `asset_wire` matches explicit paths to a manifest by basename or by `manifest_dir / file`. If manifest `file` values include subdirectories but `visual.image` is board-relative (`assets/slug/plate.jpg`), the match fails and the plate is wired with an empty credit. Either make manifest `file` values match the explicit path convention, or re-attach `attribution` to each `image` element after `tts_align` and before render. Verify with `style_lint --manifest`; a basename-only QC manifest avoids the false positive.
- **`style_apply` can inject an editorial caption pill below the 16:9 safe line.** For YouTube Long, `youtube_long` maps to `caption_style: editorial`, which draws a translucent pill near y≈1000 — below the 972 strict title-safe line and over the bottom-left credit. Switch `platform.caption_style` to `sticker` and pin boxless `kinetic_captions` (`bg_color: none`, `y_anchor: 0.80`, `max_lines: 2`) and move image `attribution_y` to ~132 before rendering. In a custom 16:9 compositor, the strict-safe band is y 112–968: use `y_anchor ≤ 0.79` for two-line captions and keep the bottom-left credit's visible glyphs above y=968 (17 px font pasted around top y≈922); at y≈972 the credit lands in the red audit band and forces a rerender.
## References

`references/lessons-learned.md` (**user preferences + field fixes — read first**) · `references/music-video-pitfalls.md` (music-driven video, audio acquisition and photo-vs-animation pitfalls) · `references/gameplay-footage.md` (game-capture highlight reels: gates, manifest, clip compositing, beat-grid timing) · `references/platform-parity.md` (OpenCode-vs-Hermes run evidence, trace audit recipes, parity checklist) · `references/production-protocol.md` (delivery contract checklist — research fan-out, beat sync, gates, review loop, multi-format) · `references/video-sourcing-ytdlp.md` (yt-dlp footage/interview recipes, licence guardrails) · `references/mcp-toolkit.md` (MCP tools for research, 3D, browser verification, licensing and repo work) · `references/specs-licensing-compliance.md` · `{style-and-architecture,pipeline-scripts,render-templates,storyboard-guide,archetypes,ffmpeg-encoding,job-workflow,video_fast_path}.md` · `examples/photo_essay_storyboard.json` (image-first reference).
