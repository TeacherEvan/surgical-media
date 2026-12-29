# Surgical Media — Project Plan & Task Status

**Version:** 3.6.1 · **Updated:** 2026-12-29 · **Owner:** Evan (TeacherEvan), agent-assisted
**Contract:** code + `tests/` are the contract; this plan is the living map. Verification is local-first — `bash scripts/ci_gates.sh` green *is* the quality bar ([ADR 0002](adr/0002-local-first-verification.md)).

Docs entrypoint: [`docs/index.md`](index.md) · Human manual: [`README.md`](../README.md) · Agent manifest: [`SKILL.md`](../SKILL.md) · Agent rules: [`AGENTS.md`](../AGENTS.md) · Release history: [`CHANGELOG.md`](../CHANGELOG.md)

## 1. What this project is

A deterministic, QC-gated pipeline that turns a topic prompt into a social-ready MP4:

```
research brief → audio-first timing (tts_align) → storyboard.json (schema-validated)
→ 2x-supersampled Pillow frames (render_engine) → ffmpeg H.264/AAC master → ffprobe QC
```

As of v1.3.0 a scene may optionally carry `scene_spec` + `backend` and route to a
parametric 3D pass (exploded hardware, stellarator/orbital torus) with a
motion-tracked HUD — Blender-optional, stdlib software renderer always available
([ADR 0003](adr/0003-optional-3d-scene-backends.md)).

## 2. Architecture map

| Layer | Files | Notes |
| :--- | :--- | :--- |
| Timing | `scripts/tts_normalizer.py`, `scripts/tts_align.py`, `scripts/audio_dsp.py` | Spoken-text normalization before voicing; audio-first; measured edge-tts WordBoundary or offline syllable model; never re-split joined strings |
| Contract | `schemas/*.schema.json`, `scripts/storyboard.py` | Draft 2020-12 + runtime validator, pinned to parity by `tests/test_schemas_contract.py` and `tests/test_scene_spec_integration.py` |
| 2D render | `scripts/render_engine.py`, `scripts/canvas.py`, `scripts/camera.py`, `scripts/elements/`, `scripts/rig.py`, `scripts/easings.py` | RGB end-to-end, 2x SSAA floor, bloom pyramid, safe zones |
| 3D backends | `scripts/scene_router.py`, `scripts/software_3d_projection.py`, `scripts/hybrid_compositor.py`, `scripts/layout_solver.py`, `scripts/blender_runner.py`, `scripts/threejs_bridge.py`, `scripts/threejs/` | Routing + capability probes; stdlib 4×4 look-at/Painter's sort; SAT-solved HUD cards; optional headless Three.js WebGL PBR bake (Node ≥22 CDP) and optional Blender bake, both with software fallback |
| Imagery | `scripts/fetch_assets.py`, `scripts/media_harvester.py`, `scripts/blender_plate.py` | Open-licensed photos (allowlist `by`/`by-sa`/`cc0`/`pdm`), face-centered real-person portraits with safe-zone credit badges, optional Workbench plates |
| QC | `scripts/qc_gate.py`, `scripts/verify_output.py`, `scripts/ci_gates.sh` | yuv420p/H.264 high 4.2/+faststart, measured ebur128 −14 LUFS / −1 dBTP, dead-air gate, dual safe-zone audit overlays, ≤150 ms A/V drift; 14 local gates |
| Docs | `references/`, `docs/adr/`, this plan | Element catalog + 3D backend specs in [`references/storyboard-guide.md`](../references/storyboard-guide.md) |

Examples: [`examples/tri_archetype_storyboard.json`](../examples/tri_archetype_storyboard.json) (generated — regenerate via `scripts/build_demo.py`, never hand-edit) · [`examples/hybrid_3d_storyboard.json`](../examples/hybrid_3d_storyboard.json) (hand-written 3D HUD showcase).

## 3. Priority pipeline (v3.2.0) — image-first; v3.1.0 merged from social-media-studio-pro

| Item | Evidence |
| :--- | :--- |
| 8-step orchestration (intake → live refresh → research/attribution → image-directed script → audio-first + sync → intro/outro → QC → production protocol) | `SKILL.md` (≤300 lines), `references/specs-licensing-compliance.md`, `references/style-and-architecture.md` |
| Executable live spec refresh + drift detection | `scripts/spec_refresh.py`, `tests/test_spec_refresh.py` |
| Executable intake + 7-style mapping + intro/outro + originality gate | `scripts/pipeline_preflight.py`, `tests/test_pipeline_preflight.py` |
| Generation-side style matrix application (idempotent) | `scripts/style_apply.py`, `tests/test_style_apply.py` |
| Spoken-text normalization (dates/numbers/currency/hashtags/ordinals) | `scripts/tts_normalizer.py`, `tests/test_tts_normalizer.py` |
| Authentic-person harvest, face-centered reframing, subtle safe-zone credit badges, manifests | `scripts/media_harvester.py`, `tests/test_media_harvester.py`, `scripts/elements/media.py` |
| Measured loudness + dead-air + dual safe-zone audit overlays gate | `scripts/qc_gate.py`, `tests/test_qc_gate.py`, `scripts/verify_output.py` |
| 7-style execution matrix, locked-timeline contract, originality gate | `references/style-and-architecture.md` |
| License matrix (2026 Shorts Content ID change, originality, C2PA, TTS/renderers) | `references/specs-licensing-compliance.md` (live-refresh required before each run) |
| Pro templates mapped to shipped code; Remotion/Manim stay optional/external | `references/render-templates.md` |

The pipeline deliberately keeps all new work stdlib+Pillow-only: OpenCV is an optional
face-detection accelerator, never a dependency, and no second timeline file is introduced —
`storyboard.json` remains the single source of truth.

## 3a. v3.3.0–v3.5.0 waves — voice, beat sync, production protocol & audit (completed 2026-12-26)

| Item | Evidence |
| :--- | :--- |
| Local Kokoro-82M voice engine (`af_heart` default, phoneme-weighted spans) + beat-to-image relevance gate | `scripts/kokoro_voice.py`, `scripts/setup_kokoro.sh`, `scripts/relevance_gate.py`, `pipeline_preflight.py --manifest` |
| Narration ↔ visual beat sync (`start_sec` per plate, mention anchors, short on-screen credits) + true cross-dissolve & beat-relative Ken Burns | `scripts/narration_visual_sync.py`, `scripts/elements/media.py`, `scripts/elements/_shared.py` |
| Production delivery gate (`production_check.py`), platform parity, yt-dlp sourcing, 9 scene transitions, 2026-12-26 surgical audit remediation | `scripts/production_check.py`, `scripts/render_engine.py`, `scripts/storyboard.py`, `docs/audits/surgical-media-surgical-audit-2026-12-26.md`, `tests/` (985 tests green — 978 passed, 7 skipped — 14/14 gates) |

## 3b. v3.6.0 — entertainment & cinema-physics pass (completed 2026-12-29)

| Item | Evidence |
| :--- | :--- |
| Pure-stdlib sound design: phone-ready sub drops, 6-octave Shepard–Risset riser, whooshes/pops/ticks/chimes/vinyl stops, deterministic SFX pack | `scripts/entertainment_fx.py`, `tests/test_entertainment_suite.py` |
| Eye-trace continuity solver (10% diagonal, clamp, 25% block) and J/L-cut EDL compiler | `scripts/entertainment_fx.py`, suite tests |
| Sawtooth tension curve, flatline zones, whiplash, score/exit codes, JSON report | `scripts/entertainment_gate.py` |
| Prompt-to-blueprint director: retention anchor, five levers, tonal arc, schema-valid script/storyboard, EDL, kinetic ASS, treatment, self-gate, optional SFX pack | `scripts/entertainment_director.py` |
| Optional focal anchors on storyboards; 15 new tests; director smoke added as gate 14/14; playbook + SKILL/README/AGENTS/CHANGELOG v3.6.0 | `schemas/storyboard.schema.json`, `tests/test_entertainment_suite.py`, `scripts/ci_gates.sh`, `references/entertainment-director-playbook.md` |

## 3b-1. v3.6.1 — v3.3 compatibility layer (completed 2026-12-29)

| Item | Evidence |
| :--- | :--- |
| Additive v3.3 six-dimension `S_ent` gate with P0 blocks, presets, and JSON/Markdown reports | `scripts/entertainment_v33_gate.py`; re-exported by `scripts/entertainment_gate.py` |
| Additive v3.3 7-scene blueprint director with 5-lever hooks, retention anchor, EDL/ASS/treatment, and `compile_blueprint`/`write_production_bundle` | `scripts/entertainment_v33_director.py`; re-exported by `scripts/entertainment_director.py` |
| Additive motion/Kokoro/onset/optical/SFX helpers and `chunk-kokoro`/`wrap-punchline` CLI | `scripts/entertainment_fx.py` |
| 17-case offline compatibility suite (director archetypes, P0/flatline gates, motion physics, Kokoro chunking, CLI, filtergraphs, seven-file SFX pack, subprocess hygiene) | `tests/test_entertainment_v33_compat.py` |
| Review of the six v3.3 attachments, API-boundary decisions, and the routing/CLI/subprocess fixes | `references/entertainment-v33-review.md` |
| v3.6.1 version/bump and updated counts | `pyproject.toml`, `install_surgical_media.sh`, `CHANGELOG.md`, this plan |

## 3c. v3.2.0 wave — image-first (completed 2026-11-23)

Root cause fixed: `fetch_assets.py` downloaded licensed photos but nothing ever
wired them into the storyboard; `tts_align.DEFAULT_ELEMENTS` stamped the same
topic-agnostic filler (COMPUTE chart / EXCHANGE diagram / stick rig) on every
subject, and no gate checked that the subject was on screen. All 8 examples had
zero `image` elements.

| Item | Evidence |
| :--- | :--- |
| `fetch_assets.py` manifest → board wiring (keyword scoring, round-robin reuse, explicit pins, placeholder stripping, safe-zone credits) | `scripts/asset_wire.py`, `tests/test_asset_wire.py` (27 tests) |
| Beat script art-direction (`subject`, per-scene `visual`: image/query/kind/fit/note/attribution) | `schemas/script.schema.json`, `schemas/storyboard.schema.json`, `scripts/storyboard.py`, `tests/test_schemas_contract.py` |
| `tts_align.py --assets-manifest` wires plates; generic filler flagged `placeholder: true`; warns on unplated scenes | `scripts/tts_align.py`, `tests/test_tts_align.py` |
| Hard `subject_imagery` preflight gate (no imagery / brief assets never shown) | `scripts/pipeline_preflight.py`, `tests/test_pipeline_preflight.py` |
| Anti-slop lint: `no_subject_imagery`, `placeholder_visual`, `unused_assets` | `scripts/style_lint.py`, `tests/test_lint_and_kit.py` |
| Photo-led reference board + committed CC0 sample plates; CI thumbnail smoke | `examples/photo_essay_storyboard.json`, `examples/assets/`, `scripts/ci_gates.sh` gate 8 |
| Credit line clears `y_anchor≈0.6` captions (y≈1060), stays inside safe x, ellipsises long attributions | `scripts/asset_wire.py`, `scripts/elements/media.py`, `tests/test_elements.py` |
| Per-beat query derivation + fetch (no one-query-for-whole-video); live fetch verified against Commons/Openverse/iNaturalist | `scripts/fetch_scene_assets.py`, `tests/test_fetch_scene_assets.py`, manifest `query` provenance in `fetch_assets.py` + test |
| Brief `visual_anchors` / `visual_assets` drive plate choice | `asset_wire.py`, `tts_align.py --brief`, tests in `test_asset_wire.py` / `test_tts_align.py` |
| Coverage gate: ≥60% of scenes plated, zero filler-only beats | `storyboard.MIN_VISUAL_COVERAGE`, `pipeline_preflight.check_subject_imagery`, `style_lint.low_visual_coverage` |
| Full gate green: 12/12, 860 tests | `bash scripts/ci_gates.sh` run 2026-11-23 |

### Task status — v1.3.0 wave

### Done (verified locally)

| Item | Evidence |
| :--- | :--- |
| v1.5.0 creative visuals: personality painters (`orb_pulse`, `dot_field`, `orbit_ring`, `equalizer`, `typewriter_text`, `leader_arrow` — `scripts/elements/visual.py`), camera `orbit`/`static` modes + schema, Visual Grammar docs, persona palettes | `scripts/elements/visual.py`, `tests/test_visual_creativity.py`, `tests/test_elements.py`, `tests/test_camera.py`, `references/storyboard-guide.md`, `references/archetypes.md`, `docs/plans/creative-visual-richness.md`; suite 329 → 375 |
| Design doc: guard-rail review of flat videos (element catalog/palettes/motion) + enhancement plan | `docs/plans/creative-visual-richness.md` |
| Scene routing (`auto`/`blender_hybrid`/`blender_3d`/`canvas_2d`/`manim_math`) + Blender ≥3.6 capability probe | `scripts/scene_router.py`, `tests/test_scene_router.py` |
| Stdlib software 3D projection + anchor tracks | `scripts/software_3d_projection.py`, `tests/test_software_3d_projection.py` |
| Motion-tracked HUD (reticles, elbow leaders, glass cards) + SAT layout solver | `scripts/hybrid_compositor.py`, `scripts/layout_solver.py` + their tests |
| Optional headless Blender bake (EEVEE/Cycles, motion blur, glare probes, anchor export) | `scripts/blender_runner.py`, `tests/test_blender_runner.py` |
| `scene_spec`/`backend` schema + validator parity (elements-or-scene_spec) | `schemas/storyboard.schema.json`, `scripts/storyboard.py`, `tests/test_scene_spec_integration.py` |
| Hybrid example board validates + paints | `examples/hybrid_3d_storyboard.json`, gates 1/7/8 in `scripts/ci_gates.sh` |
| `organic_serpent_3d` — authored-from-pattern snake asset (stdlib polygon tube + bpy curve builder, head/body/tail tracking) | `scripts/software_3d_projection.py`, `scripts/blender_runner.py`, their tests; router/validator/schema registration |
| Design-history rule documented (plans = templates, not copyable assets) | `SKILL.md`, `AGENTS.md`, ADR 0003 |
| ADR 0003 + storyboard-guide scene-backend section | [`adr/0003-optional-3d-scene-backends.md`](adr/0003-optional-3d-scene-backends.md), [`references/storyboard-guide.md`](../references/storyboard-guide.md) |
| Docs scaffolding: this plan + [`index.md`](index.md); version metadata synced (pyproject, installer, README, SKILL) | this file; `git diff pyproject.toml install_surgical_media.sh` |
| Legal note: Blender GPL subprocess / edge-tts LGPL-3.0 optional / MIT unchanged | README → Dependencies & Licensing; ADR 0003 Consequences |
| Gate hardening: all `examples/*.json` validated (gates 1/7); hybrid thumbnail smoke (gate 8) | `scripts/ci_gates.sh` |
| mypy strict enforced — the whole `scripts/` tree is annotated; gate 4/9 fails on any issue | `pyproject.toml` (`strict = true`), `scripts/ci_gates.sh`, `.pre-commit-config.yaml` |
| Failure-path coverage: software-3D exception containment, broken Blender plate → software fallback, plate pre-render timeout/non-zero exit, anchor-track load/merge, `blender_runner` pure helpers | `tests/test_fallback_paths.py` (16 tests; suite 285 → 302) |
| Packaging declared: `pyproject.toml` `dependencies` + `tts`/`dev` extras + coverage config; `requirements-dev.txt` gate venv; GitLab mirror installs it; `.editorconfig`; `.gitignore` hardened | `pyproject.toml`, `requirements-dev.txt`, `.gitlab-ci.yml`, `.gitignore`, `.editorconfig` |
| Agent MCP wiring (project-local, pinned, no secrets): `context7` (`sequential-thinking` attempted; removed — npx egress timeout) | `opencode.json` |
| `validate_storyboard` decomposed into per-section validators; error messages byte-identical (parity contract tests) | `scripts/storyboard.py`, `tests/test_schemas_contract.py` |
| Full local gate run green (9/9): 302 tests — all pass; draft render + ffprobe QC `ok:true`, 0 ms A/V drift | `bash scripts/ci_gates.sh` run 2026-11-19 (requirements-dev.txt venv) |
| Hybrid board renders end-to-end **without Blender** (forced `BLENDER_BIN` fallback): QC `ok:true`, 3.0 s / 720p30 / yuv420p | `BLENDER_BIN=/nonexistent-blender python scripts/render_engine.py --storyboard examples/hybrid_3d_storyboard.json --output … --quality draft` |
| Hybrid board renders end-to-end **with Blender 5.3.0**: both scenes pre-baked (45 frames each), no fallback warnings, QC `ok:true`, 0 ms drift | same command without `BLENDER_BIN` override, run 2026-11-19 |

### Pending / open (explicit gaps — not hidden)

| ID | Item | Action needed | Owner |
| :--- | :--- | :--- | :--- |
| P-01 | GitLab mirror **configured, never executed** | Import repo (Repository by URL), run one pipeline, record result here + ADR 0002 | Evan |
| P-02 | v1.3.0 tagged locally, not pushed | Push `main` (fast-forward only) + `git push origin v1.3.0` when ready — main is protected: linear history only | Evan |
| P-03 | 2 schema categories unimplemented: `rigid_body_physics_3d`, `mathematical_manifold_3d` (`network_topology_3d` and `external_asset_3d` are implemented) | By design raise loud `NotImplementedError`; implement only with a tested use case (claims = code) | future |
| P-04 | `manim_math` backend accepted-with-warning, renders as `canvas_2d` | Manim deliberately excluded (ADR 0001/ADR 0003); no action unless policy changes | — |
| P-05 | ~~mypy advisory only~~ — **resolved 2026-11-19**: strict-enforced as gate 4/9, `scripts/` annotated (249 → 0), verified 9/9 green | Keep it green; the gate now fails on any regression | — |
| P-06 | markdownlint fails on pre-existing house docs (MD022/MD031/MD034/MD060) | Fix `references/` + `docs/adr/` formatting before ever adding it as a gate | future |
| P-07 | Blender-path verification is host-dependent | Blender 5.3 present on this host; capability probes in `blender_runner.py` must keep passing on 4.2–4.5/5.x hosts. Measured 2026-11-19 (CPU-only N150): EEVEE bake ≈ 6–10 s/frame — a 45-frame scene takes ~5–8 min, the 3 s hybrid board ~16 min with Blender vs ~2 min software-only. The per-scene bake timeout is 600 s (`render_engine._prerender_blender_plates`); slower scenes fall back to software by design — keep hero scenes short. | agents |

## 3c. Task status — v2.2.0 wave (completed 2026-11-20)

Comedy time: `ui_mockups` painters (`phone_frame`, `swipe_card`, `social_post`, `chat_bubble`, `app_toast` — Horse Tenny genre), `maps` (`paint_map` world clusters + `paint_map_callout` + `paint_map_arrow`) — registered in `RENDERERS` + `KNOWN_ELEMENTS`.

Monetization guards (advisory → blocking where required):
- `scripts/monetization_gate.py` — `check_board_monetization` (license firewall on `assets/manifest.json`, asset-file existence, adversarial-phrasing scan of script narration, `retention_static_hold` static-hold pacing); wired into `verify_output.py` (`--manifest`/`--script` — ERRORs fail export).
- `scripts/thumbnail_gen.py` — CTR thumbnail picker (contrast ≥4.5:1 + 168×94 legibility, JPEG < 2 MB).
- `scripts/tool_probe.py` — host capability probe → `capabilities.json`.
- Multi-voice casting: `voices` map in `schemas/script.schema.json`, `tts_align` per-scene override (priority: scene override > script.voice > CLI `--voice`).

Suite 302 → 476 tests. Design plans: `docs/plans/implementation_plan2.md` (v2.0.1), monetization gates §"Pillar 3" of the style pass.

## 3d. Task status — 3.0 wave (Wave 0 + Wave 1, 2026-11-21)

Source proposal: [`plans/Surgical_Media_3.0_Master_Implementation_Plan.md`](plans/Surgical_Media_3.0_Master_Implementation_Plan.md) · decisions: [ADR 0005](adr/0005-production-job-layer.md) · audit: [`audits/initial-baseline.md`](audits/initial-baseline.md) · usage: [`references/job-workflow.md`](../references/job-workflow.md).

| ID | Item | Status | Evidence |
| :-- | :-- | :-- | :-- |
| SM30-001/003/004/005 | Repo inventory, interface map, baseline, security review | Done | `docs/audits/initial-baseline.md` |
| SM30-002 | Reconcile test-count claims | Done (476 before, 514 after; 11/11 gates green) | audit doc |
| SM30-006/007 | Job contract + ADR | Done | `schemas/production_job.schema.json`, ADR 0005 |
| SM30-010/012/013/014 | Job model, persistence, validation, CLI, idempotency/recovery | Done | `scripts/job_model.py`, `job_store.py`, `job_cli.py`, `tests/test_job_layer.py` |
| SM30-011/015 | Production Director + topic→storyboard→render flow | Done (agent step is file hand-off) | `scripts/job_director.py` |
| SM30-020…055 | Research/claims, Audio/Visual Directors, providers, visual QA, originality, editorial, publishing adapters, analytics | **Deferred** (Waves 2–5) | master plan §9 |

## 3e. Task status — Wave 2 (2026-11-21)

| ID | Item | Status | Evidence |
| :-- | :-- | :-- | :-- |
| SM30-020/021 | Claim-ID research contract (`investigation_brief.py` validator + schema) | Done | `scripts/investigation_brief.py`, `schemas/investigation_brief.schema.json`, `tests/test_investigation_brief.py` (35 tests, parity) |
| SM30-022/023 | `visual_anchors`, `visual_assets`, `target_format` validation parity | Done (was missing; now matches schema) | validator + parity test |
| | Breaking schema change (`schema_version`=1.0.0, required `claim_id`/`claim_type`/`contradictions`) | Done — documented in CHANGELOG | `CHANGELOG.md` [v2.3.1] |
| | Wire validator into `job_cli` plan step | **Done** (`--brief` on `plan`, `validate-brief` subcommand) | `scripts/job_director.py`, `scripts/job_cli.py`, `tests/test_audit_regressions.py` |
| SM30-024 | Horse Tenny comedy pilot as regression test fixture | **Next** (needs design sign-off) | — |

## 4. Invariants (do not regress)


The full list lives in [`AGENTS.md`](../AGENTS.md) → "Hard-won invariants" and [`SKILL.md`](../SKILL.md) → "Hard Invariants". Headlines: audio-first timing; yuv420p or nothing; RGB-only buffers; no NumPy ever; Blender optional, never required; claims = tested code; zero PII; no golden-image tests; open-licensed imagery only (AI generation is not a fallback).

## 5. Verification contract

```bash
bash scripts/ci_gates.sh   # 14 gates: boards → ruff → format → mypy --strict → 985 tests → metaschema → example-vs-schema → thumbnails (2D + photo + hybrid + Three.js) → draft render + ffprobe QC → style_lint (report) → production-job examples → qc_gate (ebur128/dead-air/safe-zone) → entertainment director smoke → conform.py
```

Single gate detail and the local-first decision: [ADR 0002](adr/0002-local-first-verification.md). Test counts quoted in docs must match the current suite run (constant-sweep rule in the documentation-maintenance workflow).

## 6. Design history (input, not contract)

- `docs/plans/Conversation with Gemini.txt` — deleted 2026-11-20 (raw chat transcripts are not shipped in the skill package; roadmap lives in this doc).
- `Concept/` — deleted in v2.0.1 (original pipeline design transcript; no longer shipped in the repo).
