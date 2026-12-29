# Lessons learned (operator preferences + field fixes)

## 1. User preference — MAXIMISE REAL PHOTOGRAPHY

**Always use as many authentic, licensed photographs as possible. Target one real
photo in every scene (100% coverage), not the 60% gate minimum.**

Reason given by the user: AI slop is rampant; content without real imagery looks
generated and untrustworthy. Procedural overlays, charts, UI mockups and 3D are
**accents on top of photographs**, never substitutes for them.

Practical rules:
- Never pass the `subject_imagery` gate with fabricated `chat_bubble`, `social_post`,
  `phone_frame`, `map` or `app_toast` elements standing in for a real person. That
  games the check and produces exactly the "no images" result the user rejects.
- Fetch licensed plates for **every named subject** before scripting; wire one plate
  per beat. Multiple distinct photos per subject are better than reusing one.
- Keep `attribution` on every `image` element and list every plate in `CREDITS.md`.
- When the user sets a minimum image count, verify distinct `image` element `src` values in the **final board**, not the asset directory. To raise the count without re-fetching, put several distinct plates in each scene as `image` elements with increasing `fade_in_sec`; draw order lets each later plate replace the previous one. Keep `kinetic_captions` last so text stays above the montage.

## 2. Imagery acquisition gotchas

- `media_harvester.py` requires `--people` values to be **real full names** (first +
  last). Mononyms such as `Sneako`, `Asmongold`, `Tectone`, `QTCinderella`, `Emiru`
  are rejected outright. Either supply a verified full name or use
  `fetch_assets.py --query "<name>" --source commons`.
- `fetch_assets.py` returns **false positives**. Real examples: query "Tectone"
  returned a guitar amplifier ("Angeltone DM-280") and "Eggy Ley Smoking Sax";
  "QTCinderella" returned Blaire White. ** visually curate every plate** (contact
  sheet) before wiring. Discard wrong subjects rather than using them.
- Wikimedia Commons exact-title search finds plates the keyword search misses:
  `https://commons.wikimedia.org/w/api.php?action=query&list=search&srsearch=<name>&srnamespace=6&format=json`
  then fetch by exact file title. For group shots (e.g. OTK lineup) credit honestly
  as a group photo — do not claim it is a portrait of one person.
- If Openverse returns HTTP 429 or Commons search is busy, use the Wikipedia pageimages
  path instead of the search index: `https://en.wikipedia.org/w/api.php?action=query&titles=<Article>&prop=pageimages&pithumbsize=1920&redirects=1&format=json`
  gives `pageimage`; then `https://commons.wikimedia.org/w/api.php?action=query&titles=File:<file>&prop=imageinfo&iiprop=url|extmetadata|size&iiurlwidth=1920&format=json`
  gives the thumb URL, artist, licence and source page. Use short queries, pace requests
  and retry later; never let a missing beat fall back to a round-robin plate.
- CC0 / Public Domain Mark / CC BY / CC BY-SA are commercial-safe with attribution, but
  the manifest `license` field must be canonical: `cc0`, `pdm`, `by`, or `by-sa`.
  Raw labels (`CC BY-SA 4.0`, `Public domain`, `CC BY 4.0`, `CC BY-SA 3.0 de`) fail
  `monetization_gate`; keep the human label in `license_name` and preserve `license_url`.
  `KOGL Type 1` is not allowlisted — replace that plate. Log license + source URL per plate.
- Normalise harvested originals to full-bleed 1080x1920 plates: cover-crop portraits,
  contain-over-blurred-cover for landscape group shots (avoid black bars), then wire
  with `fit: "cover"`, `kb_zoom`, `attribution`, `attribution_y: 1060`.

## 3. TTS pronunciation must be verified before a long render

- Kokoro (`af_heart`) is the default female local voice, but it mangles proper nouns.
  The user heard **"lawyers" pronounced as "liers"**; names like Hasan/Emiru were also
  affected. Never commit to a 25-min render without checking the VO.
- Use Kokoro's own phonemiser for objective checks:
  `engine.tokenizer.phonemize(word, "en-us")`. It showed `lawyers` → `lˈɔɪɚz`
  (correct) while `loy-ers` → `lˈɔɪˈɜːz` and `law-yers` → `lˈɔːjˈɚz`. Aggressive
  hyphenation often makes pronunciation **worse**; respell only where the default is
  demonstrably wrong (e.g. `Hasan → ha-sahn` because default is `hˈæsən`).
- Respelling pattern that worked: apply a 1-token-in/1-token-out map to the spoken
  script only, run `tts_normalizer` + `tts_align`, then restore the original tokens
  in `narration` and `words[].word` from a reverse map so captions stay correctly
  spelled.
- Generate a short sample (hook + names + optional female edge voice comparison),
  give the user the path, and get an explicit go/no-go **before** rendering.
- If the user says pronunciation is bad, believe them — do not argue from G2P output.
- `wpm` in the script and `--wpm` affect `--offline` estimates only. Kokoro duration is the measured length of the generated audio; shorten narration text (roughly two words per second) and re-align before rendering when a board runs long.

## 4. Rendering reliability

- Do **not** run multiple full `render_engine.py` jobs in parallel. A parallel 4:5
  job died with `ffmpeg died mid-render` at ~1/5 of the frames. Render sequentially.
- Always run `--thumbnails` and inspect a contact sheet before a full render; this
  caught clipped headlines, overflowing terminal lines, stock mockup text and a
  washed-out threejs plate.
- Size stability alone is not render completion: a growing MP4 without a moov atom fails `ffprobe`. Require a valid `format=duration` plus a stable size before treating an export as done.
- Adapted exports should be **native reflows**, not pillarboxed masters. Map the 9:16
  safe rectangle onto each target safe rectangle (see `canvas.safe_rect`), scale
  font/coordinates, and set `kinetic_captions.y_anchor` from that format's captions
  zone. Drop 9:16-only evidence cards that would collide with adapted captions.

## 5. Working with the user

- If outputs are in Trash, treat that as **intentional rejection**, not cleanup.
  Ask why before restoring them. In this project the male-TTS renders were trashed
  because the user hated the voice.
- Keep critique responses short, own the mistake, and fix the root cause rather
  than defending the previous attempt.
- The user writes in enthusiastic/all-caps broken English when frustrated; it is
  not a request for clarification. Respond calmly and concretely.
- `qc_gate`'s `no_dead_air` can flag one natural ~0.64–0.7 s narration pause, and an `ok: false`
  report fails `production_check.py` — do not ship it. Never add a synthetic pad. Fix without
  re-rendering: extract the 48 kHz audio (`-vn -ac 2 -ar 48000 -c:a pcm_s16le`), cut ~60 ms out of
  the silence in the WAV, remux `-c:v copy -c:a aac -b:a 192k -ar 48000 -ac 2 -shortest`, then
  re-run `qc_gate` (expect 0 silences).

## 6. Credits & disclosure for this workflow

- Disclose AI voice (engine + voice name), any phonetic respellings, and that
  on-screen captions keep correct spelling.
- Disclose that all imagery is licensed photography (no AI-generated likenesses).
- Update `publish_kit.md` per export with format, safe-zone verification and the
  disclosure line.

## 7. No black/opaque boxes on photographs

The user reacted strongly to dark cards layered over the photos (map panels,
terminal windows, social-post cards, chat bubbles, phone frames, dark HUD/source
pills). Rule: **photograph first, boxless stroked text only.**

- Set `hud_badge` and `source_tag` to `fill: "none"`, `outline: "none"`, `alpha: 0`
  — the renderers then draw boxless stroked text with a small accent underline.
- Remove `map`, `map_callout`, `map_arrow`, `code_terminal`, `social_post`,
  `chat_bubble`, `phone_frame`, `app_toast`, `scaling_chart` and
  `system_architecture` elements from photo-led beats rather than restyling them.
  The spoken captions already carry the facts.
- Keep only decorative primitives (`orb_pulse`, `dot_field`, `orbit_ring`,
  `equalizer`, `stick_rig`, simple `svg` outlines), `typewriter_text` and
  `kinetic_captions` on top of the plate.
- Inspect a contact sheet of all 16 thumbnails before rendering: a single black
  card is enough to make the whole piece feel like "AI slop" to the user.

## 8. Intake when the user is away

- If the mandatory Time/Style/Platform clarification times out, proceed with the recommended defaults offered in the choices (60 s, serious newsroom, 9:16 shorts) and state them explicitly in the delivery message. Do not block a requested video indefinitely on intake confirmation.

## 9. Script and environment gotchas found in live runs

- `script.schema.json` uses `unevaluatedProperties: false`; `kokoro_voice` and scene-level `voice`/`kokoro_voice` were added to `script.schema.json` in v3.5.0. Pass `--kokoro-voice af_heart` on the CLI or set `kokoro_voice` in the script.
- `style_apply` enforces the shorts intro cap (1.75 s) by rewriting the hook's `duration_sec` while its Kokoro VO stem stays ~8 s. That clips narration into the next beat. Fix by rewriting the hook to <= 3 s, regenerating that one stem with `kokoro_voice.py`, restoring its measured `words`/`duration_sec`, and recomputing every `start_sec` sequentially. Never raise the platform cap to hide it.
- Call the Kokoro venv helper from a clean `terminal` shell, not from an `execute_code` kernel: the kernel environment can inject a Python path that breaks the venv's numpy import (`No module named numpy._core._multiarray_umath`), causing `tts_align` to silently fall back to offline WPM estimates. After any align run, assert `voiced` count equals scene count and each `duration_sec >= vo_wav` length.
- `tts_align --assets-manifest` can wire a plate from the wrong beat (round-robin)
  even when the manifest holds a matching query. After align, print `scene_id → image.src`
  and diff against each scene's `visual.query`; replace `src`/`attribution` per scene id
  from the manifest before `style_apply`.
- `relevance_gate` and `style_lint --manifest` (fixed in v3.5.0) both match manifest entries to board `image.src` by basename (or relative path), while `qc_gate --credits` still requires `CREDITS_QC.md` with exact `assets[].file` strings.
- Visually curate fetched plates with a contact sheet before wiring: a search for "Ebola treatment health worker" returned a labeled facility floor-plan diagram, not a photograph. Replace it with a real treatment-unit photograph rather than shipping the diagram.
- **Chromium-backed tests need a non-hidden TMPDIR on this host.** Snap Chromium cannot write its profile / `SingletonLock` under a hidden temp path (`TMPDIR=~/.hermes/cache/scratch`), so the live Three.js and SVG tests fail with `assert None == plate_dir` while the pure tests pass. Re-run with `TMPDIR=/tmp` (the env prefix only) before treating those failures as code bugs; never move the tests' temp outputs into a repo dir.

## 10. Relevance beats image count (hard-won)
- A board can pass `subject_imagery` while every plate is off-topic: coverage is
  not relevance. Generic queries ("video games", "gaming convention", "trophy")
  then round-robined across beats produce controllers on a GTA VI story and
  Geoffrey Rush on a PUBG story. That triggered a user meltdown and hours of
  wasted rendering — do not repeat it.
- Write one **subject-specific** `visual.query` per beat (game, publisher,
  franchise, event), run `fetch_scene_assets.py`, then wire only plates whose
  recorded `query` belongs to that beat.
- Run `relevance_gate.py --board … --manifest …` (or `pipeline_preflight.py
  --manifest …`) before rendering. It fails untracked plates and off-topic
  provenance. Review a per-beat contact sheet before committing to a long render.
- If a beat has no licensed topical photography, ship fewer plates. Never hit a
  numeric image target with unrelated filler; the user explicitly prefers
  relevance over count.

## 11. Publishing copy

- `publish_kit.py` emits a draft description that is just the narration concatenated. For delivery, write a separate platform copy file: title bank with real numbers (accurate curiosity, never invented claims), timestamped description with source URLs, comma-separated tags, AI-voice/photo disclosures, and per-platform variants (YouTube Shorts, TikTok, Reels, Facebook, X). Validate character counts against each cap before shipping.

## 12. Long-form 5-minute comedy news roundup (measured recipe)

- Timing: 808 words at Kokoro `af_heart` measured 302.4 s (~161 wpm). A 20-scene
  structure hit 5:02: 7.6 s hook (15–17 words), 16.8 s rundown, 8 stories × 2 scenes
  (~14–17 s / 38–45 words each), 15.4 s wrap, 15.2 s CTA. Spelled-out numbers/years
  are mandatory for Kokoro; validate word counts per scene after any punch-up pass.
- Let a coding agent draft in two passes: first the 20-scene JSON with distinct,
  searchable `visual.query` per scene; second a punch-up pass focused on weak setups,
  repeated sentence shapes and factual framing. The fact sheet must be authoritative;
  reject any invented number or quote.
- One licensed plate per scene gives 20/20 coverage; curate with a contact sheet, then
  pin each scene's plate explicitly (see §9 wiring pitfall).
- Real music bed: trim trailing silence and crossfade loops with ffmpeg `acrossfade` to
  the full runtime because `audio_dsp` loops `music_wav` without a crossfade. Use
  `music_level≈0.26`, `duck_depth≈0.72`; credit the CC BY track in the description and
  `CREDITS.md`. A 5-min master at -20.3 LUFS pre-normalisation passed strict QC at
  -14.0 LUFS / -1.9 dBTP once the measured `_loudnorm_filter` was applied.
- Custom Pillow compositor: 2112×1188 plate base with baked soft scrims, per-frame
  BICUBIC crop+resize, 2× text sprites and word-span caption pages; 18.9 fps single
  process on a 4-core N150 → 8.2 min for 9,071 frames. Always inspect per-scene
  thumbnails and `qc_gate` audit frames; budget one full rerender for layout fixes.
- Publishing: title ≤70 chars; description (chapters, source URLs, short photo credits,
  music credit, AI disclosure) kept ≤5,000 chars; full attributions in the pinned
  comment / `CREDITS.md`. Thumbnail 1280×720 built from three licensed photos plus
  Anton/Archivo Black display type.

## 13. Narration ↔ visual beat sync + platform parity

- `tts_align` + `style_apply` leave roughly one plate per scene; a 10–17 s scene with
  2–3 sentences then stares at one image. After `style_apply` run
  `scripts/narration_visual_sync.py --board storyboard.styled.json --manifest
  assets/manifest.json --out storyboard.synced.json --report sync_report.json` — it
  splits each scene at sentence boundaries from `words[]` (long sentences at commas;
  max 4.5 s per beat, short fragments merged) and gives every beat its own `image`
  element with `start_sec` on the beat's first word (`elements/media.py` honours
  `start_sec`, defaults to 0 for old boards). Plates come only from the scene's own
  query pool (tokens within 1 of the best match) — never single-token off-topic
  filler. Reject a scene whose report row shows `beats == 1` but 2+ sentences.
- Gate finished projects with `python3 scripts/production_check.py --project <dir>`
  (preflight/relevance/qc ok, long scenes carry ≥2 timed plates, review contact
  sheet, credits, export formats via `--min-formats`). Exit 0 before delivery.
- Platform parity: OpenCode reads `skills.paths` from
  `~/.config/opencode/opencode.jsonc` plus auto-scanned `~/.claude/skills` and
  `~/.agents/skills`; `$HOME` is NOT expanded in `skills.paths` (log: `skill path not
  found <cwd>/$HOME/...`) — use an absolute path. Duplicate copies emit "duplicate
  skill name" and can drift (v3.1 vs v3.2 seen); after editing this skill run
  `./scripts/sync-skill.sh sync` (and `./scripts/sync-skill.sh verify`).
- Hermes compaction replaces loaded skill text with `[SKILL_PRUNED]` and collapses
  turns; after any compaction re-read SKILL.md before continuing. OpenCode's video
  projects came out larger because its sessions ran the full loop for hours (gates
  repeated, subagents, multi-format), not because of the model (free flash-tier).

## 14. Editing polish: transitions, mention-synced plates, neat credits, footage

- Scene-level transitions: `render_engine` honours `scene["transition"]` with
  `scene["transition_sec"]` (default 0.75): `cut`, `dissolve`, `dip_black`,
  `flash`, `slide_left`/`right`/`up`/`down` (push), `zoom_punch`. Vary at least
  two per video — repeated hard cuts read like a slideshow. Inside a scene,
  image swaps stay `fade_in_sec` cross-fades plus Ken Burns drift.
- Mention anchors: `narration_visual_sync.py` now cuts a beat at any word that
  uniquely names one manifest asset (query/title token, plural tolerated) and
  puts that plate on screen at that word's `start_sec`; `sync_report.json` lists
  them under `mentions`. Every named person/object needs its own manifest entry
  and a `visual.query` naming it, or the name falls through to a generic plate.
- On-screen credits were a long "creator — title · licence · URL" line that
  wrapped and blurred the picture. `format_attribution` now returns the short
  credit (`creator · licence · source site`, no URL/title) and
  `format_attribution_full` keeps the complete reference for CREDITS.md /
  CREDITS_QC.md.
- Footage: `yt-dlp` (`/usr/bin/yt-dlp`) pulls interviews, press conferences and
  official clips — recipes in `references/video-sourcing-ytdlp.md`. Installed
  uv tools: `auto-editor` 31.13.0 (~/.local/bin/auto-editor — automatic
  silence/motion cuts, `--export` EDL) and `scenedetect` 0.7.4
  (~/.local/bin/scenedetect — shot-boundary detection for downloaded footage).

## 15. Entertainment pass (v3.6.0): schema anchoring, scaffold honesty, and exit-code tiers

- Scene-level `focal_x`/`focal_y` were rejected by
  `unevaluatedProperties: false` until the storyboard schema gained optional
  `focal_x`/`focal_y`/`focal_label`. Validate director output against the real
  schema in the test suite — the first blueprint build failed there, not in the
  gate. Optional fields keep old boards valid and let the gate default to centre.
- The director is a deterministic template scaffold, not a research or VO engine.
  The treatment and `manifest.json` say so explicitly; never let a generated
  narration line read as a sourced claim.
- Gate blocking is two-tier: score < 60 or a >25% eye-trace jump is BLOCK (1);
  score < 92 or any flat zone/warning is REVISE (2). A deliberately empty
  2×20s board scores ~37 and correctly blocks, so the exit-code test uses a
  moderate 2×8s flat board for REVISE and keeps the extreme case as a blocker
  fixture.
- Per-event ASS sizing needs `\fscx/\fscy`, not just a fitted `size` local: the
  ASS `Style` line carries one global font, so a long line only shrinks when the
  event scales it. The suite asserts scale ≤ 100 and positions inside the safe box.

## 16. v3.6.1 compatibility layer: additive, not a rewrite

The v3.3 attachments target an older script/storyboard API; the repo's v3.6
modules use a storyboard-centric tension gate and a different director schema.
Overwriting them would have broken the schema, gate, and baseline. The review
proceeded additively: `entertainment_v33_gate.py` / `entertainment_v33_director.py`
add the six-dimension `S_ent` and 7-scene blueprint APIs, while v3.6
`evaluate_storyboard()` / `build()` remain canonical. `entertainment_fx.py`
gained the missing motion/Kokoro/onset/optical/SFX helpers and the
`chunk-kokoro`/`wrap-punchline` CLI.

Three real defects surfaced during review: substring routing let `ai` match
`airplanes` (misrouting the airplane prompt to `tech_roast`); the v3.3 utility
CLI had `chunk-kokoro`/`wrap-punchline` branches with no subparsers; and the
v3.3 gate's `subprocess.run` lacked `stdin=DEVNULL`, failing the repo hygiene
test. All three are fixed with regression coverage. The new suite is 17 offline
cases; full suite 978 passed / 7 skipped; 14/14 gates green.
