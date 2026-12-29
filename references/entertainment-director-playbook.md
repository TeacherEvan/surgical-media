# Entertainment Director Playbook — cinema physics & retention (v3.6.1)

This playbook covers the optional entertainment layer added in v3.6.0: a
prompt-to-blueprint director, a tension/eye-trace gate, and a pure-stdlib sound
design toolkit. It is a **blueprint compiler**, not a research or VO engine.
Narration comes from a fixed template bank; replace it with final, researched
voice before production. The storyboard stays image-first and expects licensed
plates through the normal asset-wiring path. This edition also backs the
additive v3.3 compatibility layer (`scripts/entertainment_v33_gate.py` /
`scripts/entertainment_v33_director.py`); the v3.6 storyboard-tension gate
remains canonical for board-only audits.

## Quick start

```bash
# 30s / 9:16 blueprint with the optional procedural SFX pack
python3 scripts/entertainment_director.py "why octopuses change color" \
  --out ./blueprint --seconds 30 --sfx

# 60s / 16:9, explicit scene count, JSON summary
python3 scripts/entertainment_director.py "how coral reefs rebuild" \
  --out ./blueprint_60 --seconds 60 --aspect 16:9 --scene-count 8 --json

# Audit an existing board (content-only, no audio needed)
python3 scripts/entertainment_gate.py --storyboard storyboard.json \
  --out gate_report.json

# Audit with measured per-beat loudness
python3 scripts/entertainment_gate.py --storyboard storyboard.json \
  --audio mix.wav --out gate_report.json
```

Exit codes: `0` SHIP, `2` REVISE, `1` BLOCK. A director run that does not SHIP
still writes its files and a `gate_report.json`; read the blockers before
editing the prompt or the template bank.

## Output map

| File | Purpose |
|---|---|
| `script.json` | Narration scenes + per-scene `visual.query`, validated by `schemas/script.schema.json` |
| `storyboard.json` | Render-ready board: timings, words, focal anchors, camera, kinetic-caption element, SFX slots |
| `timeline_edl.json` | J-cut/L-cut/picture-only events with picture/audio rails |
| `captions.ass` | Safe-zone-clamped kinetic captions with per-event scale, overshoot pop, accent colours |
| `production_treatment.md` | Retention anchor, five-lever hook plan, tonal arc, eye-trace table, QC checklist |
| `gate_report.json` | Full tension curve, flat zones, whiplash, score, warnings, blockers |
| `manifest.json` | Prompt, seed, WPM/BPM, aspect, gate result, file list |
| `sfx/` | Optional `--sfx` pack: seven deterministic WAVs + `manifest.json` |

The director adds `focal_x`, `focal_y` and optional `focal_label` to each
storyboard scene. Those fields are optional in `schemas/storyboard.schema.json`
and default to centre (0.5, 0.5) in the gate, so older boards still validate
and still gate.

## The retention-first method

1. **Retention anchor first.** Write the one sentence the viewer should be able
   to say at the end. The director uses: *"{subject} is not a fact to memorize;
   it is a system with a boundary."* The last scene must pay that off.
2. **Five levers in the first three seconds.** Curiosity gap (break the
   assumption), stake (name the cost), scale (detail → system), contrast (two
   states side by side), payoff (promise the specific ending). The treatment
   lists each lever and its job; the first scene carries the hook.
3. **Tonal arc.** Alternate wonder, stakes, mechanism, evidence, turn, depth,
   payoff. Kurzgesagt-style contrast is the point: a calm explanation next to a
   concrete, slightly dramatic image. Avoid a monotone lecture.
4. **Backward check.** Anchor lands in the last scene; hook lands in the first;
   every beat is roughly 3–10s. If a beat runs past 8s, split it before
   rendering — long beats flatten the tension curve and trip the gate.
5. **Replace the scaffold.** The template bank is deterministic and deliberately
   generic. Swap in final narration, then re-time words and re-run the gate.

The director builds 3–10 scenes (default `round(seconds / 6)`, clamped
3–10), with the first scene 1.1× the base duration and the last scene at base.
For 30s that is five scenes of about 6–6.6s. `--scene-count` overrides it
(1–12).

## Psychoacoustic laws

All synthesis is pure stdlib at 48 kHz, 16-bit, mono, deterministic. No NumPy,
no FFmpeg, no RNG state.

* **Missing-fundamental sub drop (`sub_drop`).** A 55 Hz stack with harmonics
  at 110/165/220 Hz, but the 110 Hz partial is reinforced (`0.95` vs `0.55` for
  the fundamental). Small phone speakers reproduce 110/220 Hz far more easily
  than 55 Hz, so the pitch still reads. A 3.5 kHz transient (1.8 ms) gives the
  attack, and a short 90→45 Hz body adds weight. The fundamental sweeps
  1.6×→1.0× over the first 120 ms for the drop.
* **Shepard–Risset riser (`shepard_risset`).** Six partials by default, each
  sweeping up one octave across the clip with a sine amplitude envelope. The
  ear hears a tone that rises without resolving. Use 3–5s under a hook or a
  turn; it is a tension bed, not a beat.
* **Whoosh (`whoosh`).** Deterministic xorshift noise through a one-pole band
  approximation (difference of low/high pass equivalents), amplitude-swelled
  with `sin(pi*u)^1.5`. Good for transitions; keep it under 0.8s.
* **Pop / tick / chime / vinyl stop.** Short damped transients for punches and
  UI ticks; a two-partial 880/1320/1760 Hz bell for accents; a vinyl stop with
  a noise wash, a 90→38 Hz rumble, and an abrupt cut at 82% for a needle-lift
  edit.
* **Loudness.** These are one-shots, not a master. Run final audio through the
  repo's measured loudness path (`qc_gate` / `ffmpeg loudnorm`, target around
  −14 LUFS for web social, true peak ≤ −1.5 dBTP) before delivery. Do not sum
  a riser and a sub drop into a VO stem without a limiter/duck.

### SFX pack

`--sfx` renders `sub_drop`, `shepard_riser`, `whoosh`, `pop`, `tick`, `chime`
and `vinyl_stop` into `sfx/`, plus `manifest.json` with duration/peak/RMS. The
whoosh is stereo-panned (two independent swells for width); the other six are
mono, so the manifest reports `channel: mixed` and a per-file `channel`. The
storyboard maps `whoosh`, `pop` and `chime` events to those WAVs and sets
`audio.allow_synth_sfx: true`. Without `--sfx`, synth slots remain muted by
default, matching the repo's audio policy: supply real `wav` files or opt in
explicitly.

## Eye-trace continuity

The rule (George Miller / Johnny Harris editing practice): keep the focal anchor
move across a cut under **10% of the frame diagonal**. For 1920×1080 the diagonal
is `hypot(1920, 1080) ≈ 2202 px`, so 10% is about 220 px. For 1080×1920 the
same diagonal applies.

* `eye_trace_jumps(shots, width, height, limit_pct=10)` measures every
  consecutive pair and returns `distance_px`, `distance_pct`, `ok`.
* `clamp_eye_trace` moves the **current** shot's anchor along the line toward
  the previous anchor until the jump is exactly at the limit. It never moves
  the previous shot (that would re-break the cut before it) and clamps to the
  frame.
* The gate blocks on a jump **> 25%** of the diagonal; 10–25% is a warning.
  Default limit is 10%; `--limit` overrides it.
* Director focal anchors vary by only ±0.025 around centre, so normal cuts stay
  well under 10%. A deliberately whip-cut board (0.1 → 0.9) is the test fixture
  for the BLOCK path.

## J-cut / L-cut EDL

`compile_edl` takes `Clip(clip_id, picture_start, picture_duration,
audio_start, audio_duration, label)` and emits a dry-run EDL:

* **J-cut**: audio enters before picture (`audio_in < picture_in`).
* **L-cut**: audio outlasts picture (`audio_out > picture_out`).
* **J+L**: both; reported as `J+L`.
* **picture_only**: no audio rail.
* `cut`: audio inside the picture rail.

The director builds a mixed pattern: first clip L (audio tail +0.30s), odd clips
J (audio leads by 0.25s), even clips L (audio tail +0.25s). The EDL summary
counts `j_cuts`, `l_cuts` and `picture_only`; `duration_frames` is
`round(picture_duration * fps)` at the declared fps.

J-cuts are useful when the next line should land before the image changes; L-cuts
let a thought continue across a cut. Neither should extend past the timeline
without an intent — the EDL is a dry-run blueprint, not a conform.

## Kinetic ASS

`build_kinetic_captions` takes `words` (`word`, `start`, `end`, optional
`emphasis`) and a `(x1, y1, x2, y2)` safe box in pixels.

* Tokens are packed by `max_chars` (default 42); a chunk is one Dialogue event.
* The font is fitted to the safe width, then the event carries
  `\fscx/\fscy` at `size / font_size * 100`, so the style font is the maximum
  and long lines actually shrink instead of overflowing.
* Position is centred and clamped inside the safe box with a descent margin.
* Bounce adds `\t(0,90,\fscx110…)\t(90,190,\fscx100…)`; fade is 60/140ms.
* Accent words wrap in `{\1c&H0066D1FF…}` for `#FFD166` (ASS order is
  `&HAABBGGRR`); the style line uses the same conversion.
* Output is boxless by design (`bg_color: "none"` in the director's element);
  captions stay last in the stack and never cover the subject.

`ass_safe_zone((1080, 1920), margin_frac=0.06)` returns roughly
`(64.8, 192, 1015.2, 1728)` — a 9:16 organic-safe box with breathing room.
For 16:9 it returns a wider, shorter box.

## Director output and schema notes

* `script.json`: one scene per beat, `archetype: doc_essay`, per-scene
  `visual.query` (subject + role cue such as "close-up detail" or "process or
  diagram"), plus the repo default voices (`en-US-ChristopherNeural`,
  `af_heart`) and WPM.
* `storyboard.json`: `start_sec`/`duration_sec`, per-scene `words` on the scene
  clock, `focal_x/focal_y`, a zoom camera (`1.0 → 1.08`,
  `ease_out_expo`), a `background` + `kinetic_captions` element, SFX slots,
  `style.preset: punchy_pop`, a shorts platform preset, and
  `audio.allow_synth_sfx` only when `--sfx` was used.
* `timeline_edl.json`: produced by `fx.compile_edl` at 30 fps; the summary and
  per-event cut types are the quick review.
* `production_treatment.md`: the retention anchor, five-lever table, per-scene
  tone/narration/query, backward-writing check, eye-trace table, audio plan,
  safe zones, QC checklist, and a note that the narration is a template
  scaffold.

The template bank keys on role: `hook`, `tension`, `mechanism`, `evidence`,
`turn`, `depth`, `payoff`, `close`. Long scenes (≥7.5s) use the longer variant;
short scenes use the compact one. The bank is intentionally not a research
source — it exists to make the structure and timing deterministic.

## Gate scoring and exit codes

Per scene, peak tension is:

```
0.35
+ 0.25 * min(1, words_per_sec / 3)
+ 0.20 * min(1, sfx_count / 2)
+ 0.15 * duration_pressure          # 1.0 at ≤4s, linearly to 0 at 12s
+ 0.10 * min(1, narration_chars / 240)
+ 0.25 * min(1, audio_rms / 0.25)   # only when --audio is supplied
```

The curve is a sawtooth: each beat ramps 0→peak, then resets at the cut.
Flatline zones are runs with `|slope| ≤ 0.02` tension/sec for at least
`--flat-min-sec` (default 1.5s) and mean tension ≤ 0.35.

Score:

```
100
− 1.5 × flat seconds
− 4 × over-limit cuts
− 0.5 × beats longer than 8s
− 1.0 × low-density beats (<1.5 words/s)
```

Clamped to 0–100. Status:

* **BLOCK (1)** — score < 60, or any cut > 25% of the diagonal.
* **REVISE (2)** — score < 92, any flat zone, or any warning (long beat, low
  density, no words, near-limit eye trace).
* **SHIP (0)** — score ≥ 92 with no warnings or blockers.

The gate is deliberately content-first: with no `--audio`, `audio_rms` is 0 and
the audio term contributes 0. Supply a mix when loudness is part of the decision.

## CI and tests

`tests/test_entertainment_suite.py` has 15 tests covering the pack determinism,
sub-drop harmonic balance, Shepard rise, WAV round-trip, eye-trace clamping,
J/L EDL classification, ASS safe-zone/scale/accent/bounce, the ASS CLI, 120 BPM
beat detection, all three gate exit codes, JSON report serialization, director
schema-valid output, SFX wav mapping, bad-runtime handling, and AST hygiene
(no third-party imports, no `shell=True`).

`scripts/ci_gates.sh` is 14 gates: the original 13 plus
**gate 14/14 — entertainment director smoke**, which compiles a 20s blueprint,
requires exit 0, and leaves the artifacts in a temp directory. Run it with:

```bash
bash scripts/ci_gates.sh
```

The gate venv is `requirements-dev.txt`; the new tests need only the standard
library plus the existing dev extras (`pytest`, `jsonschema`, `Pillow`).

## Troubleshooting

| Symptom | Check / fix |
|---|---|
| Director exits 2 with flatline warnings | Scenes are too long or too sparse; split beats, add words/SFX, or lower `--flat-min-sec` deliberately. |
| Director exits 1 on eye trace | A focal anchor jumped >25%; keep anchors within ~±0.05 or re-plan the cut. |
| ASS text still overflows | The event should carry `\fscx` < 100; check `max_chars`, safe box, and that you are reading the Dialogue line, not the style. |
| SFX slots are silent in render | `audio.allow_synth_sfx` is false and the events have no `wav`; re-run with `--sfx` or supply real files. |
| Board fails schema with `focal_x` | You are on a schema before v3.6.0; update `schemas/storyboard.schema.json` or drop the focal fields and let the gate default to centre. |
| Beat detection returns too few beats | The audio may be tonal/ambient rather than percussive; pass `bpm_hint` via the library, or use clicks/percussion for the test. |
| Pack is not byte-identical | Synthesis is deterministic; check you are not passing a different rate/names or post-processing the WAVs. |