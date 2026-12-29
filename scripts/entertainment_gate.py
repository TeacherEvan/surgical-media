#!/usr/bin/env python3
"""entertainment_gate.py — retention/tension and eye-trace gate for storyboards.

A board can be perfectly formatted and still lose viewers in the first three
seconds or whip the camera across the frame on every cut. This gate scores the
*shape* of the edit before a frame is rendered:

* **Sawtooth tension curve.** Every scene is a beat with a content-based peak
  (word density, SFX density, short-beat pressure, narration load, optional
  measured audio RMS). The curve ramps up within the beat and resets at the
  cut, like a sawtooth.
* **Flatline zones.** Runs of the curve whose slope is effectively zero for at
  least ``--flat-min-sec`` seconds are boring stretches. They are reported with
  their mean tension and penalized in the score.
* **Eye-trace whiplash.** Focal anchors are compared across every cut using the
  10%-of-frame-diagonal rule from ``entertainment_fx.eye_trace_jumps``.
  Jumps above 25% are blockers; smaller overages are warnings.
* **Score / exit codes.** 0 = SHIP (>= ``--min-score``, no blockers), 2 = REVISE
  (below threshold or warnings, not blocking), 1 = BLOCK (score below 60 or a
  severe whiplash). The JSON report carries the full curve and every flag.

Pure functions + a thin CLI; tests run offline with synthetic storyboards and
short generated WAVs.

    python3 scripts/entertainment_gate.py --storyboard storyboard.json \\
        [--audio mix.wav] [--out gate_report.json]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

__all__ = [
    "PRESET_SPECS",
    "Finding",
    "GateReport",
    "evaluate",
    "format_markdown",
]

import entertainment_fx as fx

BLOCK_SCORE = 60.0
SEVERE_WHIPLASH_PCT = 25.0
FLAT_TENSION_MAX = 0.35
DEFAULT_LIMIT_PCT = 10.0
DEFAULT_MIN_SCORE = 92.0
CURVE_STEP_SEC = 0.10


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Beat:
    """One scene treated as one retention beat."""

    index: int
    scene_id: str
    start_sec: float
    end_sec: float
    duration_sec: float
    word_count: int
    narration_chars: int
    sfx_count: int
    tension: float
    density_wps: float
    audio_rms: float
    focal_x: float
    focal_y: float


@dataclass(frozen=True)
class CurvePoint:
    t_sec: float
    tension: float


@dataclass(frozen=True)
class FlatZone:
    start_sec: float
    end_sec: float
    duration_sec: float
    mean_tension: float


@dataclass(frozen=True)
class Whiplash:
    frm: int
    to: int
    distance_pct: float
    limit_pct: float


@dataclass(frozen=True)
class GateResult:
    score: float
    status: str
    exit_code: int
    beats: list[Beat]
    curve: list[CurvePoint]
    flat_zones: list[FlatZone]
    whiplash: list[Whiplash]
    warnings: list[str]
    blockers: list[str]


# ---------------------------------------------------------------------------
# Storyboard -> beats
# ---------------------------------------------------------------------------


def _load_json(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError(f"{path}: expected a JSON object")
    return data


def _word_tokens(scene: dict[str, Any]) -> list[dict[str, Any]]:
    words = scene.get("words")
    if isinstance(words, list) and words:
        return [w for w in words if isinstance(w, dict) and "word" in w]
    narration = str(scene.get("narration", ""))
    return [{"word": tok, "start": 0.0, "end": 0.0} for tok in narration.split()]


def _scene_windows(
    storyboard: dict[str, Any],
) -> list[tuple[str, float, float, dict[str, Any]]]:
    """Return (scene_id, start, end, scene) in order, chaining missing start_sec."""
    scenes = storyboard.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("storyboard: 'scenes' must be a non-empty array")
    out: list[tuple[str, float, float, dict[str, Any]]] = []
    cursor = 0.0
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            raise TypeError(f"storyboard: scenes[{index}] is not an object")
        scene_id = str(scene.get("scene_id") or f"scene_{index:02d}")
        start = float(scene.get("start_sec", cursor))
        duration = float(scene.get("duration_sec", 0.0))
        if duration <= 0:
            words = scene.get("words")
            if isinstance(words, list) and words:
                ends = [
                    float(w.get("end", start)) for w in words if isinstance(w, dict)
                ]
                duration = max(0.1, max(ends, default=start) - start)
            else:
                duration = 1.0
        end = start + duration
        out.append((scene_id, start, end, scene))
        cursor = end
    return out


def _audio_rms_window(
    samples: Sequence[float], rate: int, start_sec: float, end_sec: float
) -> float:
    i0 = max(0, int(start_sec * rate))
    i1 = min(len(samples), int(end_sec * rate))
    if i1 <= i0:
        return 0.0
    chunk = samples[i0:i1]
    return math.sqrt(sum(s * s for s in chunk) / len(chunk))


def build_beats(
    storyboard: dict[str, Any],
    *,
    audio_path: str | Path | None = None,
) -> list[Beat]:
    """Build one Beat per scene, with content-based peak tension."""
    audio: tuple[list[float], int] | None = None
    if audio_path is not None:
        audio = fx.read_wav_mono(audio_path)

    beats: list[Beat] = []
    for index, (scene_id, start, end, scene) in enumerate(_scene_windows(storyboard)):
        words = _word_tokens(scene)
        word_count = len(words)
        narration_chars = len(str(scene.get("narration", ""))) or sum(
            len(str(w.get("word", ""))) for w in words
        )
        sfx_events = scene.get("sfx_events")
        sfx_count = len(sfx_events) if isinstance(sfx_events, list) else 0
        duration = max(0.1, end - start)
        density = word_count / duration

        audio_rms = 0.0
        if audio is not None:
            audio_rms = _audio_rms_window(audio[0], audio[1], start, end)
        audio_level = min(1.0, audio_rms / 0.25)

        duration_pressure = (
            1.0 if duration <= 4.0 else max(0.0, 1.0 - (duration - 4.0) / 8.0)
        )
        density_term = min(1.0, density / 3.0)
        sfx_term = min(1.0, sfx_count / 2.0)
        narration_term = min(1.0, narration_chars / 240.0)
        tension = 0.35
        tension += 0.25 * density_term
        tension += 0.20 * sfx_term
        tension += 0.15 * duration_pressure
        tension += 0.10 * narration_term
        tension += 0.25 * audio_level
        tension = max(0.0, min(1.0, tension))

        beats.append(
            Beat(
                index=index,
                scene_id=scene_id,
                start_sec=round(start, 6),
                end_sec=round(end, 6),
                duration_sec=round(duration, 6),
                word_count=word_count,
                narration_chars=narration_chars,
                sfx_count=sfx_count,
                tension=round(tension, 6),
                density_wps=round(density, 4),
                audio_rms=round(audio_rms, 6),
                focal_x=min(1.0, max(0.0, float(scene.get("focal_x", 0.5)))),
                focal_y=min(1.0, max(0.0, float(scene.get("focal_y", 0.5)))),
            )
        )
    return beats


# ---------------------------------------------------------------------------
# Tension curve + flatline zones
# ---------------------------------------------------------------------------


def sawtooth_curve(
    beats: Sequence[Beat], *, step_sec: float = CURVE_STEP_SEC
) -> list[CurvePoint]:
    """Ramp each beat to its peak, then reset at the cut (sawtooth)."""
    if step_sec <= 0:
        raise ValueError("step_sec must be > 0")
    points: list[CurvePoint] = []
    for beat in beats:
        t = beat.start_sec
        while t < beat.end_sec - 1e-9:
            local = max(0.0, min(1.0, (t - beat.start_sec) / beat.duration_sec))
            value = max(0.04, beat.tension * local)
            points.append(CurvePoint(t_sec=round(t, 6), tension=round(value, 6)))
            t += step_sec
        points.append(
            CurvePoint(t_sec=round(beat.end_sec, 6), tension=round(beat.tension, 6))
        )
    if not points:
        raise ValueError("beats produced no curve points")
    # Collapse duplicate timestamps (adjacent beats sharing a cut).
    deduped: list[CurvePoint] = []
    for point in points:
        if deduped and abs(point.t_sec - deduped[-1].t_sec) < 1e-9:
            deduped[-1] = point
        else:
            deduped.append(point)
    return deduped


def find_flat_zones(
    curve: Sequence[CurvePoint],
    *,
    min_sec: float = 1.5,
    max_slope: float = 0.02,
    max_tension: float = FLAT_TENSION_MAX,
) -> list[FlatZone]:
    """Find runs with near-zero slope and low mean tension.

    A zone must last at least ``min_sec`` and average below ``max_tension`` so
    a fast cut inside a quiet beat does not get flagged.
    """
    if len(curve) < 3:
        return []
    zones: list[FlatZone] = []

    # Explicit scan: collect candidate runs, then close them.
    index = 0
    while index < len(curve) - 1:
        a = curve[index]
        b = curve[index + 1]
        dt = max(1e-9, b.t_sec - a.t_sec)
        slope = abs(b.tension - a.tension) / dt
        if slope <= max_slope:
            start = a
            tensions = [a.tension, b.tension]
            j = index + 1
            while j < len(curve) - 1:
                c = curve[j + 1]
                dt2 = max(1e-9, c.t_sec - b.t_sec)
                slope2 = abs(c.tension - b.tension) / dt2
                if slope2 > max_slope:
                    break
                tensions.append(c.tension)
                b = c
                j += 1
            zone = FlatZone(
                start_sec=round(start.t_sec, 6),
                end_sec=round(b.t_sec, 6),
                duration_sec=round(b.t_sec - start.t_sec, 6),
                mean_tension=round(sum(tensions) / len(tensions), 6),
            )
            if zone.duration_sec >= min_sec and zone.mean_tension <= max_tension:
                zones.append(zone)
            index = j + 1
        else:
            index += 1
    return zones


# ---------------------------------------------------------------------------
# Eye-trace whiplash
# ---------------------------------------------------------------------------


def find_whiplash(
    beats: Sequence[Beat],
    *,
    width: float,
    height: float,
    limit_pct: float = DEFAULT_LIMIT_PCT,
) -> list[Whiplash]:
    """Focal jumps across cuts that exceed the limit (or are severe)."""
    shots = [
        fx.Shot(
            index=b.index,
            start_sec=b.start_sec,
            end_sec=b.end_sec,
            focal_x=b.focal_x,
            focal_y=b.focal_y,
        )
        for b in beats
    ]
    return [
        Whiplash(
            frm=j.frm,
            to=j.to,
            distance_pct=j.distance_pct,
            limit_pct=j.limit_pct,
        )
        for j in fx.eye_trace_jumps(shots, width, height, limit_pct)
        if not j.ok
    ]


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def evaluate_storyboard(
    storyboard: dict[str, Any],
    *,
    audio_path: str | Path | None = None,
    width: float | None = None,
    height: float | None = None,
    limit_pct: float = DEFAULT_LIMIT_PCT,
    min_score: float = DEFAULT_MIN_SCORE,
    flat_min_sec: float = 1.5,
    flat_slope: float = 0.02,
) -> GateResult:
    """Score a storyboard and return the full, serializable result."""
    fmt_raw = storyboard.get("format")
    fmt: dict[str, Any] = fmt_raw if isinstance(fmt_raw, dict) else {}
    width = float(width or fmt.get("width", 1920))
    height = float(height or fmt.get("height", 1080))

    beats = build_beats(storyboard, audio_path=audio_path)
    curve = sawtooth_curve(beats)
    flat_zones = find_flat_zones(curve, min_sec=flat_min_sec, max_slope=flat_slope)
    whiplash = find_whiplash(beats, width=width, height=height, limit_pct=limit_pct)

    warnings: list[str] = []
    blockers: list[str] = []

    long_beats = [b for b in beats if b.duration_sec > 8.0]
    for beat in long_beats:
        warnings.append(f"{beat.scene_id}: {beat.duration_sec:.1f}s beat exceeds 8s")
    low_density = [b for b in beats if b.word_count and b.density_wps < 1.5]
    for beat in low_density:
        warnings.append(
            f"{beat.scene_id}: only {beat.density_wps:.2f} words/s (flat delivery)"
        )
    for beat in beats:
        if beat.word_count == 0 and not str(beat.scene_id).startswith("b_roll"):
            warnings.append(f"{beat.scene_id}: no words on screen")

    for zone in flat_zones:
        warnings.append(
            f"flatline {zone.start_sec:.1f}-{zone.end_sec:.1f}s "
            f"({zone.duration_sec:.1f}s, mean tension {zone.mean_tension:.2f})"
        )
    for jump in whiplash:
        if jump.distance_pct > SEVERE_WHIPLASH_PCT:
            blockers.append(
                f"eye-trace whiplash cut {jump.frm}->{jump.to}: "
                f"{jump.distance_pct:.1f}% of diagonal"
            )
        else:
            warnings.append(
                f"eye-trace near-limit cut {jump.frm}->{jump.to}: "
                f"{jump.distance_pct:.1f}% (limit {jump.limit_pct:.0f}%)"
            )

    penalty = 0.0
    penalty += sum(z.duration_sec for z in flat_zones) * 1.5
    penalty += len(whiplash) * 4.0
    penalty += 0.5 * len(long_beats)
    penalty += 1.0 * len(low_density)
    score = max(0.0, min(100.0, round(100.0 - penalty, 1)))

    if score < BLOCK_SCORE:
        blockers.append(
            f"score {score:.1f}/100 is below the {BLOCK_SCORE:.0f} block threshold"
        )
    if any(j.distance_pct > SEVERE_WHIPLASH_PCT for j in whiplash) and not any(
        "whiplash" in b for b in blockers
    ):
        blockers.append("severe eye-trace whiplash exceeds 25% of the diagonal")

    if blockers:
        status, exit_code = "block", 1
    elif score < min_score or flat_zones or warnings:
        status, exit_code = "revise", 2
    else:
        status, exit_code = "ship", 0

    return GateResult(
        score=score,
        status=status,
        exit_code=exit_code,
        beats=beats,
        curve=curve,
        flat_zones=flat_zones,
        whiplash=whiplash,
        warnings=warnings,
        blockers=blockers,
    )


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


BLOCK_CHARS = "▁▂▃▄▅▆▇█"


def sparkline(values: Sequence[float], width: int = 44) -> str:
    """Map 0..1 values to Unicode block chars, resampled to ``width``."""
    if not values:
        return ""
    if width <= 0:
        width = 44
    if len(values) == 1:
        return BLOCK_CHARS[min(7, int(max(0.0, min(1.0, values[0])) * 8))]
    step = len(values) / width
    out: list[str] = []
    for i in range(width):
        lo = int(i * step)
        hi = max(lo + 1, int((i + 1) * step))
        chunk = values[lo:hi]
        if not chunk:
            chunk = [values[-1]]
        avg = sum(chunk) / len(chunk)
        out.append(BLOCK_CHARS[min(7, int(max(0.0, min(1.0, avg)) * 8))])
    return "".join(out)


def _beat_row(beat: Beat) -> str:
    return (
        f"{beat.index + 1:>2}  {beat.scene_id:<18} {beat.start_sec:6.2f} "
        f"{beat.end_sec:6.2f} {beat.duration_sec:5.2f} {beat.tension:5.2f} "
        f"{beat.word_count:4d} {beat.sfx_count:3d} "
        f"({beat.focal_x:.2f},{beat.focal_y:.2f})"
    )


def format_report(result: GateResult, *, width: int = 44) -> str:
    values = [p.tension for p in result.curve] or [0.0]
    lines = [
        "== entertainment gate ==",
        f"score {result.score:.1f}/100  {result.status.upper()}  (exit {result.exit_code})",
        (
            f"beats {len(result.beats)}  flat zones {len(result.flat_zones)}  "
            f"whiplash {len(result.whiplash)}  curve {len(result.curve)} pts"
        ),
        "tension: " + sparkline(values, width),
        "",
        " #  scene              start    end   dur  tense words sfx  focal",
        _beat_row(result.beats[0]) if result.beats else "  (no beats)",
    ]
    for beat in result.beats[1:]:
        lines.append(_beat_row(beat))
    if result.flat_zones:
        lines.append("")
        lines.append("flatline zones:")
        for zone in result.flat_zones:
            lines.append(
                f"  {zone.start_sec:7.2f}-{zone.end_sec:7.2f}s  "
                f"{zone.duration_sec:5.2f}s  mean {zone.mean_tension:.2f}"
            )
    if result.whiplash:
        lines.append("")
        lines.append("eye-trace cuts over limit:")
        for jump in result.whiplash:
            lines.append(
                f"  cut {jump.frm}->{jump.to}: {jump.distance_pct:.2f}% "
                f"(limit {jump.limit_pct:.0f}%)"
            )
    if result.warnings:
        lines.append("")
        lines.extend(f"warning: {w}" for w in result.warnings)
    if result.blockers:
        lines.append("")
        lines.extend(f"blocker: {b}" for b in result.blockers)
    return "\n".join(lines)


def result_to_json(result: GateResult, *, spark: str) -> dict[str, Any]:
    return {
        "ok": result.exit_code == 0,
        "score": result.score,
        "status": result.status,
        "exit_code": result.exit_code,
        "sparkline": spark,
        "beats": [asdict(b) for b in result.beats],
        "curve": [asdict(p) for p in result.curve],
        "flat_zones": [asdict(z) for z in result.flat_zones],
        "whiplash": [asdict(w) for w in result.whiplash],
        "warnings": result.warnings,
        "blockers": result.blockers,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gate a storyboard for tension/flatlines and eye-trace whiplash."
    )
    parser.add_argument("--storyboard", required=True, help="storyboard JSON")
    parser.add_argument(
        "--audio", default=None, help="optional mix WAV for per-beat RMS"
    )
    parser.add_argument("--out", default=None, help="write the JSON report here")
    parser.add_argument(
        "--json", action="store_true", help="print the JSON report instead of text"
    )
    parser.add_argument("--min-score", type=float, default=DEFAULT_MIN_SCORE)
    parser.add_argument(
        "--limit",
        type=float,
        default=DEFAULT_LIMIT_PCT,
        help="eye-trace limit %% of diagonal",
    )
    parser.add_argument("--flat-min-sec", type=float, default=1.5)
    parser.add_argument("--flat-slope", type=float, default=0.02)
    args = parser.parse_args(argv)

    try:
        storyboard = _load_json(args.storyboard)
        result = evaluate_storyboard(
            storyboard,
            audio_path=args.audio,
            limit_pct=args.limit,
            min_score=args.min_score,
            flat_min_sec=args.flat_min_sec,
            flat_slope=args.flat_slope,
        )
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"entertainment_gate: {exc}", file=sys.stderr)
        return 2

    spark = sparkline([p.tension for p in result.curve] or [0.0])
    payload = result_to_json(result, spark=spark)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(format_report(result))
        if args.out:
            print(f"\nreport: {args.out}")
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))


# ---------------------------------------------------------------------------
# v3.3 compatibility re-exports
# ---------------------------------------------------------------------------
# The v3.3 blueprint and its regression suite expect a script/storyboard-aware
# six-dimension gate. That implementation lives alongside this file and is
# re-exported here without changing the canonical storyboard-tension API.
from entertainment_v33_gate import (
    PRESET_SPECS,
    Finding,
    GateReport,
    evaluate,
    format_markdown,
)
