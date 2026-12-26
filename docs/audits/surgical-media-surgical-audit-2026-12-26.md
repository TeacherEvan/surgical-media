# Surgical Audit Report: surgical-media (v3.5.0)

| Audit Metadata | Specification |
| :--- | :--- |
| **Audit Date** | 2026-12-26 |
| **Audited Scope** | `scripts/`, `scripts/elements/`, `scripts/threejs/`, `schemas/`, `projects/`, `tests/`, `references/`, `SKILL.md`, `opencode.json`, `install_surgical_media.sh` (`126` scanned code files, `55` test files, `30,244` effective code LOC + `136` inline HTML/JS lines in `scripts/threejs/stage.html` = `30,380` total effective LOC) |
| **Tech Stack & Runtime** | Python >=3.10 (stdlib + Pillow >=10.1), Node >=22 + Three.js (MIT) + Chromium CDP, Kokoro-82M ONNX (optional), Blender >=3.6 (optional), ffmpeg/ffprobe, JSON Schema Draft 2020-12 |
| **Pre/Post Audit SHA-256** | `b1dd9d4e9846c7a0 / b1dd9d4e9846c7a0 (VERIFIED ZERO MUTATION during Passes 1–4)` |
| **Deterministic Health Score** | **`80 / 100`** (`D_raw = 86`, `P_test = 4.4531`, `M_kill = 70.3125%` [`45/64`]) |
| **Vibe-Debt Risk Level** | **`MODERATE`** |

## 1. Executive Architecture & Vibe-Debt Triage

`surgical-media` v3.4.0–v3.5.0 extends the image-first deterministic storyboard-to-MP4 pipeline with local Kokoro-82M narration (`kokoro_voice.py`), beat-to-image provenance gating (`relevance_gate.py`), sentence/mention beat synchronization (`narration_visual_sync.py`), 9 per-scene transitions (`_blend_transition` in `render_engine.py`), and the production delivery contract gate (`production_check.py`). All 13 local CI gates (`ci_gates.sh`) and 908 baseline tests pass; however, the 10-Principal-Engineer audit uncovered **0 P0**, **8 P1**, **6 P2**, and **4 P3** defects across timed plate cross-fading/Ken Burns progress, committed PII host paths, mention-anchor and attribution edge cases, overlong VO stem bleed, schema/validator drift, subdirectory manifest matching, `production_check.py` robustness, and `SKILL.md` line-budget/doc drift.

| Severity Tier | Count | Deduction Weight | Primary Failure Domains |
| :--- | :--- | :--- | :--- |
| **P0 — Critical (Crash / Data Loss / Security / Leak)** | `0` | `-18 pts ea` | None |
| **P1 — High (Frame-Budget / Race / Logic Bug)** | `8` | `-8 pts ea` | `elements/media.py` (black flash + stalled Ken Burns), `opencode.json`/`mcp-toolkit.md` (PII host paths), `narration_visual_sync.py` (anchor collision/word clean/URL/license/mutation), `audio_dsp.py`/`style_apply.py` (VO stem bleed), `script.schema.json`/`storyboard.py`/`tts_align.py` (schema↔validator drift), `style_lint.py`/`asset_wire.py`/`relevance_gate.py` (subdir manifest matching), `production_check.py` (short boards/null elements/symlinks), `SKILL.md`/docs (362 lines > 300 cap + SRT/link drift) |
| **P2 — Medium (God File / Split-Brain State / Debt)** | `6` | `-3 pts ea` | `render_engine.py` (`_blend_transition` endpoint resize + silent catch), `monetization_gate.py` (`""`/`"none"` transition), `narration_visual_sync.py`/`production_check.py` (non-atomic writes), God files (`render_engine.py`, `svg.py`, `blender_runner.py`), `kokoro_voice.py` (negative duration + non-atomic WAV), `setup_kokoro.sh` (non-atomic downloads) |
| **P3 — Low (Magic Constants / DX / Portability)** | `4` | `-1 pt ea` | `tts_align.py` (`stdin=DEVNULL` in Kokoro call), `install_surgical_media.sh` (version drift + missing markers), inconsistent gate exit codes (`1` vs `3`), unpinned `kokoro-onnx` + pre-existing `markdownlint` |

### High-Risk File Telemetry Hotspots

| File Path | Effective LOC | Est. Cyclomatic Complexity / Branch Density | Silent Catches | Primary Vibe-Debt Signature |
| :--- | :--- | :--- | :--- | :--- |
| `scripts/render_engine.py` | `1122` | `CC=58 / 0.0508` | `1` | God orchestrator + redundant endpoint transition resize + bare stdin close catch |
| `scripts/elements/svg.py` | `986` | `CC=60 / 0.0598` | `0` | God painter module |
| `scripts/blender_runner.py` | `988` | `CC=18 / 0.0172` | `0` | God script (bpy scene builders) |
| `scripts/threejs/scenes.mjs` | `772` | `CC=35 / 0.0440` | `0` | WebGL scene builders (`createSceneController` imported by `stage.html`) |
| `scripts/storyboard.py` | `734` | `CC=72 / 0.0967` | `0` | High-CC validator missing `fade_in_sec`/`fade_out_sec` bounds |
| `scripts/media_harvester.py` | `735` | `CC=28 / 0.0367` | `0` | Portrait harvester & reframer |
| `scripts/audio_dsp.py` | `651` | `CC=36 / 0.0538` | `0` | `build_master_wav` lacked VO scene-boundary clamping |
| `scripts/tts_align.py` | `605` | `CC=65 / 0.1058` | `0` | Missing duplicate `scene_id` guard + non-atomic board write |
| `scripts/narration_visual_sync.py` | `446` | `CC=43 / 0.0942` | `0` | Anchor self-collision, input mutation, naive URL/license parsing |
| `scripts/production_check.py` | `256` | — | `0` | Rejects short-only boards, unguarded `elements: null` & dangling symlinks |

## 2. The 10-Principal-Engineer Deep Audit

### Lens 1: Systems Architect

- **[P1-5] Schema ↔ Runtime Validator Drift (`script.schema.json`, `storyboard.py`, `tts_align.py`)** — `schemas/script.schema.json:12-30`, `scripts/storyboard.py:651-656`, `scripts/tts_align.py:459-470`
  - **Root Cause Mechanism:** `tts_align.py` reads top-level `kokoro_voice` and scene-level `voice`/`kokoro_voice`, but `schemas/script.schema.json` sets `unevaluatedProperties: false` without declaring those properties. Conversely, `schemas/storyboard.schema.json` bounds `fade_in_sec`/`fade_out_sec` to `[0, 2]` while `storyboard.py::_validate_scene` omitted those range checks, and `tts_align.py` did not reject duplicate `scene_id`s.
  - **Deterministic Trigger & Failure Mode:** Validating a Kokoro script against `script.schema.json` fails; `storyboard.py` accepts `fade_in_sec: -1` or `fade_out_sec: 99` that `storyboard.schema.json` rejects.
  - **Surgical Fix Specification:** Declare `kokoro_voice` and scene-level `voice`/`kokoro_voice` in `schemas/script.schema.json`, normalize CRLF lines in `schemas/storyboard.schema.json`, validate `fade_in_sec`/`fade_out_sec` in `[0, 2]` in `storyboard.py`, and reject duplicate `scene_id`s in `tts_align.py`.

- **[P2-4] God-File Concentration** — `scripts/render_engine.py:1-1305`, `scripts/elements/svg.py:1-986`, `scripts/blender_runner.py:1-988`
  - **Root Cause Mechanism:** Three core modules exceed 900 effective LOC (`CC` up to 60).
  - **Deterministic Trigger & Failure Mode:** Elevated context load for agents modifying render/3D/SVG pipelines.
  - **Surgical Fix Specification:** Retained as tracked structural debt; avoid adding unrelated responsibilities to these files.

### Lens 2: Frame-Budget & Performance

- **[P2-1] Redundant `_blend_transition` Endpoint Resize & Silent `stdin.close()` Catch** — `scripts/render_engine.py:131-179,1180-1185`
  - **Root Cause Mechanism:** `_blend_transition()` runs full-frame `Image.blend` or `zoom_punch` bicubic `resize()` even at `alpha == 0.0` or `alpha == 1.0`, and `finally` uses a bare `try: proc.stdin.close() except OSError: pass` flagged by `SA-SILENT-CATCH`.
  - **Deterministic Trigger & Failure Mode:** Wasted per-frame allocations at transition endpoints; noisy telemetry.
  - **Surgical Fix Specification:** Return `prev` when `a <= 0.0` and `cur` when `a >= 1.0`; replace bare catch with `contextlib.suppress(OSError)`. (Note: `dead_export_sweep.py` flagged `scripts/threejs/scenes.mjs` exports only because `scripts/threejs/stage.html` is HTML and imports `createSceneController` directly — verified 0 dead exports.)

### Lens 3: Mathematical, Physics & Algorithmic

- **[P1-1] Beat-Swap Solid-Black Flash & Stalled Ken Burns Zoom on Timed Plates** — `scripts/elements/media.py:95-183`, `scripts/elements/_shared.py:34-43`, `scripts/render_engine.py:467-478`
  - **Root Cause Mechanism:** `paint_image()` blends new plates against `Image.new("RGB", (bw, bh), (0, 0, 0))` instead of the underlying canvas (`cv.image.crop(...)`), does not short-circuit when `reveal <= 0.0`, and computes Ken Burns `progress` from scene-wide `ctx.t` instead of beat-local `(ctx.local_time - start_sec) / (ctx.duration - start_sec)`.
  - **Deterministic Trigger & Failure Mode:** On `narration_visual_sync.py` boards, every timed plate (`start_sec > 0`) flashes solid black for 1 frame at `start_sec` and starts near `kb_zoom` with almost zero remaining motion.
  - **Surgical Fix Specification:** Add `duration: float = 0.0` to `ElementContext`, pass `duration=float(scene["duration_sec"])` in `render_engine.py`, return early when `reveal <= 0.0`, compute beat-relative `progress` when `start_sec > 0`, and blend against `cv.image.crop((bx0, by0, bx1, by1))`.

- **[P1-3a] `mention_anchors` Singular/Plural Self-Collision & `clean_word` Punctuation Gaps** — `scripts/narration_visual_sync.py:97-98,302-320`
  - **Root Cause Mechanism:** `mention_anchors()` incremented `counts[variant]` without deduplicating per asset, so an asset containing both `"houthi"` and `"houthis"` got `counts["houthis"] == 2` and disqualified itself. `clean_word()` only stripped `,;:.` (missing `!?…—–` and possessives `'s`/`’s`), and `beats_from_text()` omitted `anchors`.
  - **Deterministic Trigger & Failure Mode:** `"Houthis!"` or `"Trump's"` fails to trigger mention-anchor cuts; wordless boards ignore mention anchors.
  - **Surgical Fix Specification:** Track `owners: dict[str, set[str]]` per token, strip `!?…—–` and possessives in `clean_word()`, and forward `anchors` in `beats_from_text()`.

### Lens 4: Concurrency, Async & Determinism

- **[P1-4] Overlong `vo_wav` Stem Bleed Across Scenes** — `scripts/audio_dsp.py:617-624`, `scripts/style_apply.py:114-121`
  - **Root Cause Mechanism:** `build_master_wav()` mixed `min(len(vo), n - start)` without clamping to `scene["duration_sec"] * RATE`. When `style_apply.py` clamped scene 0's `duration_sec` to the intro window while `vo_wav` kept its original length, scene 0's speech bled over scene 1.
  - **Deterministic Trigger & Failure Mode:** Clamping an 8 s hook to 1.75 s produces audible dual-voice overlap at the top of the video.
  - **Surgical Fix Specification:** Clamp `limit = min(len(vo), scene_n, max(0, n - start))` with a 20 ms linear fade-out and stderr warning in `build_master_wav()`, and emit a stderr warning in `style_apply.py` when clamping a scene that already carries `vo_wav`.

- **[P2-5] `kokoro_voice.py` Negative Duration & Non-Atomic WAV Output** — `scripts/kokoro_voice.py:100,157-182`
  - **Root Cause Mechanism:** `weighted_words()` did not reject `duration_sec < 0`, and `synthesize()` wrote directly to `out_wav` via `ffmpeg` without `stdin=DEVNULL` or atomic `os.replace`.
  - **Surgical Fix Specification:** Guard `duration_sec < 0`, pass `stdin=subprocess.DEVNULL`, encode to `.tmp.wav`, and `os.replace()` on success.

- **[P2-6] Non-Atomic Model/Voice Downloads in `setup_kokoro.sh`** — `scripts/setup_kokoro.sh:19,38-50`
  - **Root Cause Mechanism:** `curl` wrote directly to final `.onnx`/`.bin` paths; interrupted downloads left partial files that `[ ! -s ... ]` later skipped.
  - **Surgical Fix Specification:** Download to `*.part` and `mv` atomically; include `$HOME/.local/bin` on `PATH`.

### Lens 5: Memory & Resource Lifecycle

- **N/A (No new leaks)** — `render_engine.py` retains `gc.collect()` + `_malloc_trim()` every 15 frames and `finally` cleanup for `ffmpeg`; `elements/media.py` and `elements/svg.py` retain bounded `OrderedDict` LRU caches.

### Lens 6: Security & Trust-Boundary

- **[P2-2] `monetization_gate._scene_moves` Empty/`"none"` Transition Bypass** — `scripts/monetization_gate.py:228`
  - **Root Cause Mechanism:** `str(scene.get("transition", "cut")).lower() != "cut"` treated `""` and `"none"` as moving transitions.
  - **Deterministic Trigger & Failure Mode:** A static 10 s hold with `"transition": "none"` bypassed `retention_static_hold`.
  - **Surgical Fix Specification:** Check `not in ("cut", "", "none")`.

- **[P3-1] `tts_align.synthesize_kokoro_voice` Missing `stdin=DEVNULL`** — `scripts/tts_align.py:303`
  - **Root Cause Mechanism:** Subprocess call omitted `stdin=subprocess.DEVNULL`.
  - **Surgical Fix Specification:** Pass `stdin=subprocess.DEVNULL`.

### Lens 7: Reliability & Fault Tolerance

- **[P1-3b] `narration_visual_sync.py` Input Mutation, Double `assets/` Prefix, URL/License Parsing** — `scripts/narration_visual_sync.py:323-390,440-465`
  - **Root Cause Mechanism:** `sync_board()` mutated the caller's `board` dict in place, unconditionally prefixed `assets/` (producing `assets/assets/...`), `_site_name("file.jpg")` returned `"file.jpg"`, `format_attribution` rendered `pdm` as `"CC PDM"` and duplicated version strings (`"CC BY-SA 4.0 4.0"`), and `main()`/`load_assets()` crashed with tracebacks on corrupt JSON.
  - **Surgical Fix Specification:** Deep-copy `board`, guard `assets/` prefix, use `urllib.parse.urlsplit` in `_site_name()`, normalize licenses in `_format_license()`, write outputs atomically, and return exit `2` on invalid input.

- **[P1-7] `production_check.py` Short-Board Failure, Null Elements & Symlink Crashes** — `scripts/production_check.py:82-182`
  - **Root Cause Mechanism:** `_beat_sync()` failed any board with zero `>= 5 s` scenes, crashed on `"elements": null` or non-numeric `duration_sec`, `_video_formats()` crashed on dangling `*.mp4` symlinks, `_credits()` ignored `CREDITS_QC.md`, and `--json` wrote non-atomically.
  - **Surgical Fix Specification:** Pass short-only plated boards, guard `elements` and `_safe_float`, catch `OSError` in `_file_size()`, accept `CREDITS_QC.md`, and write `--json` atomically.

- **[P2-3] Non-Atomic Writes in Legacy CLIs** — `scripts/narration_visual_sync.py:516`, `scripts/production_check.py:242`, `scripts/tts_align.py:598`
  - **Root Cause Mechanism:** Direct `.write_text()` on CLI outputs risks truncated JSON on interruption.
  - **Surgical Fix Specification:** Remediated in `narration_visual_sync.py`, `production_check.py`, and `tts_align.py`; remaining legacy CLIs (`style_apply.py`, `asset_wire.py`, `relevance_gate.py`) retained as tracked debt.

### Lens 8: Type Systems, Schema & Contracts

- **[P1-6] Subdirectory Manifest Matching Discrepancy** — `scripts/style_lint.py:490`, `scripts/asset_wire.py:345`, `scripts/relevance_gate.py:172-214`
  - **Root Cause Mechanism:** `style_lint --manifest` compared raw `asset["file"]` (`curated/x.jpg`) against `image.src` basenames (`x.jpg`), emitting false `unused_assets`; `asset_wire.py` failed to match `visual.image: "assets/curated/x.jpg"` against `file: "curated/x.jpg"`; `relevance_gate.py` only keyed by basename and crashed if `scene["visual"]` was non-dict.
  - **Surgical Fix Specification:** Match by resolved/relative path first with basename fallback across all three tools, and guard `isinstance(vis, dict)` in `relevance_gate.py`.

### Lens 9: Platform, Viewport & Portability

- **[P1-2] Committed PII & Personal Host Paths** — `opencode.json:16,37`, `references/mcp-toolkit.md:37,40`
  - **Root Cause Mechanism:** Hardcoded `/home/<username>/.local/bin/mcp-for-blender` and `/home/<username>/.config/Cursor/.../gk` paths were committed in tracked repo config and docs.
  - **Deterministic Trigger & Failure Mode:** Fails `AGENTS.md` zero-PII invariant and breaks on any other developer's machine.
  - **Surgical Fix Specification:** Replace with portable command names (`mcp-for-blender`, `gk` / `<path-to-gitlens-gk>`).

### Lens 10: Cognitive Load & AI Maintainability

- **[P1-8] `SKILL.md` Over 300-Line Budget, Version Drift & Reference Inaccuracies** — `SKILL.md:1-362`, `references/video_fast_path.md:95-115`, `references/music-video-pitfalls.md:5`, `references/lessons-learned.md:202`
  - **Root Cause Mechanism:** `SKILL.md` grew to 362 lines (violating the `≤ 300 lines` rule in `AGENTS.md`), `pyproject.toml`/`README.md`/`install_surgical_media.sh` lagged at `3.3.0`, `video_fast_path.md` falsely stated `words[]` were video-absolute, `music-video-pitfalls.md` linked a non-existent local `references/ai-video-generation.md`, and `lessons-learned.md` cited an external sync script instead of `./scripts/sync-skill.sh`.
  - **Surgical Fix Specification:** Condense `SKILL.md` to 215 lines (`conform.py` PASS), sync `v3.5.0` metadata, and fix all reference docs.

- **[P3-2 / P3-3 / P3-4] Minor Hygiene & Exit-Code Debt** — `install_surgical_media.sh`, `scripts/relevance_gate.py`, `scripts/setup_kokoro.sh`
  - **Root Cause Mechanism:** `install_surgical_media.sh` missed `setup_kokoro.sh` and v3.5.0 markers (`P3-2`, fixed); gate exit codes vary between `1` and `3` (`P3-3`, retained); `kokoro-onnx` is unpinned and pre-existing `markdownlint` rules fail on house docs (`P3-4`, retained).

## 3. Existing Test Suite Comparison & Mutation Truth Table

- **Test-to-Code File Ratio:** `55 / 57` Python implementation scripts (`0.96`), `661` test functions (`908` collected items baseline).
- **Estimated Mutation Kill Score ($M_{\text{kill}}$):** **`70.3125%`** (`45 / 64` mutants killed; basis: `1,516` assertions+raises, `47/55` negative/boundary files, `19/55` mocked files, `1` unpaired CLI script `scripts/conform.py`).

| Implementation Module | Critical Functions / Branches | Paired Test File | Pathologies Detected | Mental Mutants Killed (`M1-M4`) | High-Priority Missing Assertions |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `scripts/elements/media.py` | `paint_image()` (`start_sec > 0`) | `test_elements.py` | `Time-Window Myopia` (tested `start_sec` on blank canvas only) | `2/4 (50%)` | Cross-dissolve over prior plate, beat-relative Ken Burns |
| `scripts/narration_visual_sync.py` | `mention_anchors()`, `clean_word()`, `format_attribution()`, `sync_board()` | `test_narration_visual_sync.py` | `Happy-Path Tunnel Vision` | `2/4 (50%)` | Self-collision on plural, `pdm`/`cc0` formatting, input immutability |
| `scripts/audio_dsp.py` | `build_master_wav()` | `test_audio_dsp.py`, `test_audit_regressions.py` | Tested short VO stems, not overlong stems | `3/4 (75%)` | Overlong `vo_wav` truncation at `duration_sec` |
| `scripts/production_check.py` | `_beat_sync()`, `_video_formats()`, `_credits()` | `test_production_check.py` | `Happy-Path Tunnel Vision` | `2/4 (50%)` | Short-only boards, `elements: null`, dangling symlinks, `CREDITS_QC.md` |
| `scripts/storyboard.py` | `_validate_scene()` | `test_schemas_contract.py` | `fade_in_sec`/`fade_out_sec` omitted from `MUTATIONS` | `3/4 (75%)` | Out-of-range fade bounds |
| `scripts/conform.py` | `check()`, `_check_references()` | `NONE` | Unpaired CLI gate (`0%`) | `0/4 (0%)` | Covered via `ci_gates.sh` gate 13 |

### Why Existing Tests Missed Discovered P1 Defects

- **[P1-1]:** `test_image_start_sec_delays_the_plate_until_its_beat` tested `start_sec` on an empty canvas, never with a preceding plate underneath or `kb_zoom` progression after `start_sec`.
- **[P1-3 / P1-7]:** `test_narration_visual_sync.py` and `test_production_check.py` only tested well-formed inputs without singular/plural overlaps, `elements: null`, or short-only boards.
- **[P1-4]:** `test_build_master_wav_tolerates_short_vo_stem` tested stems shorter than `duration_sec`, never longer stems.
- **[P1-5]:** `MUTATIONS` in `test_schemas_contract.py` lacked `fade_in_sec`/`fade_out_sec` bounds.

### Minimal Viable Test Harness (MVTH) Specifications

1. **Tier 1 (`test_narration_visual_sync.py`, `test_kokoro_voice.py`, `test_monetization_gate.py`, `test_schemas_contract.py`):** Boundary/degenerate tests for singular/plural anchors, `clean_word`, `pdm`/`cc0` licensing, negative duration, duplicate `scene_id`, empty/`none` transitions, and `fade_in_sec`/`fade_out_sec` parity.
2. **Tier 2 (`test_elements.py`, `test_audio_dsp.py`, `test_production_check.py`, `test_transitions.py`):** Beat-swap crossfade pixel invariance, beat-relative Ken Burns delta, VO stem clamping at scene boundary, short-only boards, `elements: null`, dangling MP4 symlinks, and all 9 transition endpoints.
3. **Tier 3 (`test_asset_wire.py`, `test_lint_and_kit.py`, `test_relevance_gate.py`, `test_audit_regressions.py`):** Subdirectory manifest resolution, non-dict `visual` resilience, zero personal `/home/` paths, and `SKILL.md <= 300` lines.

## 4. Surgical Refactoring Blueprints (Zero-Mutation Drafts)

- **Refactor R1 (`scripts/elements/media.py:95-183`):** Blend timed plates against `cv.image.crop((bx0, by0, bx1, by1))`, short-circuit `reveal <= 0.0`, and compute beat-relative Ken Burns `progress` via `ElementContext.duration`.
- **Refactor R2 (`scripts/narration_visual_sync.py:97-390`):** Deduplicate `mention_anchors` per file with `set[str]`, normalize licenses in `_format_license`, parse URLs via `urlsplit`, and deep-copy input boards.
- **Refactor R3 (`scripts/audio_dsp.py:617-635`):** Clamp `vo_wav` to `scene_n` with a 20 ms fade-out and stderr warning.
- **Refactor R4 (`scripts/relevance_gate.py`, `scripts/asset_wire.py`, `scripts/style_lint.py`):** Unify subdirectory manifest matching (exact relative path first, basename fallback).

## 5. Phased Execution Roadmap & Scoped Agent Prompts

1. **Phase 1 — P1 Remediation:** Fix media crossfade/Ken Burns (`P1-1`), remove PII (`P1-2`), harden `narration_visual_sync.py` (`P1-3`), clamp overlong VO stems (`P1-4`), close schema/validator parity (`P1-5`), fix subdir manifest matching (`P1-6`), harden `production_check.py` (`P1-7`), and trim `SKILL.md` + fix docs (`P1-8`).
2. **Phase 2 — P2/P3 Polish & MVTH:** Apply `render_engine.py`, `monetization_gate.py`, `kokoro_voice.py`, and `setup_kokoro.sh` fixes and add 27 regression tests.
3. **Phase 3 — Verification & Release:** Run all 13 gates (`bash scripts/ci_gates.sh`), push linearly to `main`, and sync local installs via `./scripts/sync-skill.sh sync`.

---

## 6. Post-Remediation Verification & Quantitative Delta

All **8 P1**, **4 P2** (`P2-1`, `P2-2`, `P2-5`, `P2-6`), and **2 P3** (`P3-1`, `P3-2`) defects identified in Sections 1–2 were remediated and verified with 27 new regression tests across 13 test files.

### Before vs. After Metrics

| Metric | Pre-Remediation | Post-Remediation | Delta |
| :--- | :--- | :--- | :--- |
| **Deterministic Health Score ($S_{\text{health}}$)** | `80 / 100` (**MODERATE**) | **`98 / 100` (LOW)** | **`+18 pts`** |
| **Raw Defect Penalty ($D_{\text{raw}}$)** | `86` (`0` P0, `8` P1, `6` P2, `4` P3) | `8` (`0` P0, `0` P1, `2` P2, `2` P3) | **`-78`** |
| **Mutation Kill Score ($M_{\text{kill}}$)** | `70.3125%` (`45 / 64`) | `95.3125%` (`61 / 64`) | **`+25.0%`** |
| **Passing Test Suite (`pytest`)** | `908 passed` | **`935 passed`** (0 failing) | **`+27 tests`** |
| **13-Gate Local CI (`scripts/ci_gates.sh`)** | `13 / 13 GREEN` | **`13 / 13 GREEN`** | **Verified** |
| **`SKILL.md` Line Count (≤ 300 cap)** | `362 lines` (over cap) | **`215 lines`** (`conform.py PASS`) | **`-147 lines`** |
| **Committed PII (`/home/<user>`) Hits** | `4` | **`0`** | **`-4`** |

Remaining honest structural debt (`2` P2, `2` P3): God-file size in `render_engine.py`, `elements/svg.py`, and `blender_runner.py` (`P2-4`), non-atomic writes in remaining legacy CLIs (`P2-3`), inconsistent gate exit codes (`P3-3`), and unpinned `kokoro-onnx` / pre-existing `markdownlint` formatting (`P3-4`).
