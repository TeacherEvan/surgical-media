# Entertainment Director Playbook & 2026 Studio Dossier — Review Log

**Date:** 2026-12-29
**Scope:** the six attached v3.3 files (playbook/dossier, master blueprint, CI &
hygiene tests, prompt-to-blueprint director, deterministic gate, optical/Kokoro/
beat-sync utilities) against the current `surgical-media` tree.

**Verdict:** the attachments are a coherent v3.3 draft, but they target an older
API. The repo is at v3.6.1 with a storyboard-centric tension gate and a
prompt-to-blueprint director whose output schema differs from the v3.3 draft.
Blindly overwriting the v3.6 modules would break the canonical schema, gate,
and the repo's test baseline. The review therefore proceeds **additively**: the v3.3
director/gate/CLI compatibility layer and the missing primitives are added as
new modules/tests, while the v3.6 paths stay authoritative.

## Attachment → repo map

| Attachment | Repo status | Action |
| :--- | :--- | :--- |
| `Entertainment Director Playbook & 2026 Studio Dossier.md` | The 5 psychoacoustic/edit secrets are already in `references/entertainment-director-playbook.md` and `SKILL.md`; the v3.3 gate/director concepts are present under the v3.6 architecture. | Used as review source; no code overwrite. |
| `Surgical Media v3.3 Masterpiece Entertainment Blueprint.md` | 6-pass pipeline, backward retention anchors, 5-lever hooks, tonal contrast, eye trace, J/L cuts, kinetic ASS, `S_ent` rubric. | v3.6 director already emits retention anchor/5 levers/tonal arc/EDL/ASS; the six-dimension gate is now an additive `scripts/entertainment_v33_gate.py`. |
| `Surgical Media Entertainment Suite CI & Hygiene Tests.py` | The repo's `tests/test_entertainment_suite.py` covers DSP/beat/EDL/ASS/gate exit codes; the v3.3 test adds director/gate E2E, motion/cadence/onset helpers, and CLI coverage. | Added as `tests/test_entertainment_v33_compat.py` (17 cases). |
| `Prompt-to-Blueprint Entertainment Director CLI.py` | The v3.6 director already compiles schema-valid blueprints with a treatment/EDL/ASS. The v3.3 director adds a fixed 7-scene hook matrix and `compile_blueprint`/`write_production_bundle` API. | Added as `scripts/entertainment_v33_director.py`; v3.6 `build()` remains canonical. |
| `Deterministic Entertainment Gate CLI.py` | The v3.6 gate scores storyboard tension/eye trace; the v3.3 gate scores script/board/video with the six-dimension `S_ent` formula and P0 blocks. | Added as `scripts/entertainment_v33_gate.py`; v3.6 `evaluate_storyboard()` remains canonical. |
| `Optical Motion, Kokoro Cadence & Beat-Sync Utilities.py` | `easings.py`/`camera.py`/`audio_dsp.py`/`kokoro_voice.py` cover some physics/voice paths, but the exact `log_zoom`, `spring_overshoot`, `boil_offset`, `chunk_for_kokoro`, `wrap_carrier_punchline`, onset/snapping, optical filtergraphs, and seven-file SFX pack were missing. | Added as compatibility helpers in `scripts/entertainment_fx.py`; CLI `chunk-kokoro`/`wrap-punchline` wired. |

## Review findings and fixes

1. **Routing substring bug.** The v3.3 director's keyword scan used plain
   substring matching, so `ai` matched `airplanes` and misrouted the airplane
   prompt to `tech_roast` instead of `tactical_essay`. Fixed with word-boundary
   matching (`re.search(rf"\b{re.escape(keyword)}\b", low)`).
2. **Broken v3.3 utility CLI.** The attachment's `main` branches on
   `chunk-kokoro`/`wrap-punchline`, but its subparsers only defined
   `detect-beats`/`gen-sfx`; those branches would raise `AttributeError`.
   The repo's `entertainment_fx.py` now defines both subcommands and prints the
   same JSON shape.
3. **Subprocess hygiene.** `entertainment_v33_gate._run_cmd` called
   `subprocess.run` without `stdin=DEVNULL`, failing the repo's
   `test_subprocess_hygiene.py`. Added `stdin=subprocess.DEVNULL`.
4. **Determinism/regression coverage.** The v3.3 test suite was added and run
   offline: 17 cases (five director archetypes, slop/flat gate cases, motion
   physics, Kokoro chunking, CLI chunk/wrap, optical filtergraphs, the seven-file
   SFX pack, and AST subprocess hygiene across five modules).

## Compatibility boundary

- `scripts/entertainment_v33_gate.py` — `PRESET_SPECS`, `evaluate`,
  `format_markdown`, `Finding`, `GateReport`; re-exported by
  `scripts/entertainment_gate.py` without changing `evaluate_storyboard()`.
- `scripts/entertainment_v33_director.py` — `compile_blueprint()`,
  `write_production_bundle()`, CLI; re-exported by
  `scripts/entertainment_director.py`; v3.6 `build()` remains canonical.
- `scripts/entertainment_fx.py` — additive v3.3 helpers (`log_zoom`,
  `spring_overshoot`, `impact_shake`, `boil_offset`, eye-trace solver, Kokoro
  chunk/wrap, onset/snapping, optical filtergraphs, `write_stereo_wav_16bit`,
  sub-drop/Shepard/seven-file SFX pack, J/L EDL, kinetic ASS). Existing v3.6
  names are untouched.
- `tests/test_entertainment_v33_compat.py` — 17 offline cases; no network, no
  FFmpeg binary, no Blender/Three.js.

## Verification

- `ruff check` / `ruff format --check`: clean.
- `mypy --strict`: clean (63 source files).
- Full suite: **978 passed, 7 skipped** (985 total).
- `scripts/ci_gates.sh`: **14/14 green**, including the entertainment director
  smoke, draft render + ffprobe QC, and Hermes skill conformance.