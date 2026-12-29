#!/usr/bin/env python3
"""entertainment_fx.py — procedural cinema audio and edit physics.

Pure standard library (``wave``/``math``/``array``/``json``). No NumPy, no
FFmpeg, no third-party packages: every synth writes a plain 48 kHz WAV, with a
stereo-panned whoosh and mono one-shots.

Three jobs, kept deliberately separate:

1. **Sound design** — phone-ready sub drops (a 55 Hz fundamental stack plus a
   3.5 kHz transient so small speakers still "hear" the bass), a six-octave
   Shepard–Risset tension riser, whooshes, ticks, chimes, pops and vinyl stops.
2. **Edit physics** — the George Miller / Johnny Harris eye-trace rule (keep
   focal-anchor jumps under 10% of the frame diagonal across cuts) and a
   J-cut/L-cut timeline compiler that turns dialogue and picture rails into an
   EDL with explicit audio-lead / audio-lag events.
3. **Type** — a safe-zone-clamped kinetic ASS subtitle generator with a
   Hormozi-style overshoot pop and per-word accent colours.

Everything is deterministic: no wall-clock, no RNG state, no network. Same
inputs produce byte-identical WAVs (same sample rate, same interleaving).

CLI::

    python3 scripts/entertainment_fx.py pack --pack /tmp/sfx
    python3 scripts/entertainment_fx.py ass --words words.json --out captions.ass
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
import wave
from array import array
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

RATE = 48000
FULL_SCALE = 32767
TAU = 2.0 * math.pi
EYE_TRACE_LIMIT_PCT = 10.0

# Hex palette used by the ASS generator. ASS stores colours as &HAABBGGRR.
ASS_PRIMARY = "&H00FFFFFF"
ASS_ACCENT = "&H0000FFFF"
ASS_OUTLINE = "&H0005070C"


# ---------------------------------------------------------------------------
# Small signal helpers
# ---------------------------------------------------------------------------


def _clamp01(value: float) -> float:
    return max(0.0, min(value, 1.0))


def _env_ad(
    n: int,
    rate: int,
    attack: float = 0.003,
    decay: float = 0.2,
    floor: float = 0.0005,
) -> list[float]:
    """Simple attack-then-exponential-decay envelope, length ``n``."""
    attack_n = max(1, min(n, int(attack * rate)))
    out: list[float] = []
    for i in range(n):
        t = i / rate
        if i < attack_n:
            env = i / attack_n
        else:
            env = math.exp(-(t - attack / rate) / max(1e-6, decay))
        out.append(max(floor, env))
    return out


def _sweep_phase(
    n: int, rate: int, start_hz: float, end_hz: float, curve: str = "linear"
) -> list[float]:
    """Instantaneous phase for a frequency sweep (inclusive endpoints)."""
    phase = 0.0
    out: list[float] = []
    for i in range(n):
        u = i / max(1, n - 1)
        if curve == "log":
            freq = start_hz * (end_hz / start_hz) ** u
        else:
            freq = start_hz + (end_hz - start_hz) * u
        phase += TAU * freq / rate
        out.append(phase)
    return out


def _peak(samples: Sequence[float]) -> float:
    return max((abs(s) for s in samples), default=0.0)


def normalize_peak(samples: Sequence[float], ceiling: float = 0.89) -> list[float]:
    """Scale a mono signal so its peak is ``ceiling`` (0..1), leaving headroom."""
    peak = _peak(samples)
    if peak <= 1e-9:
        return list(samples)
    gain = ceiling / peak
    return [max(-1.0, min(1.0, s * gain)) for s in samples]


def rms(samples: Sequence[float]) -> float:
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def analyze_samples(samples: Sequence[float], rate: int = RATE) -> dict[str, float]:
    """Cheap waveform report used by the gate and by CLI smoke tests."""
    return {
        "duration_sec": round(len(samples) / rate, 6),
        "peak": round(_peak(samples), 6),
        "rms": round(rms(samples), 6),
        "db_peak": round(20.0 * math.log10(max(_peak(samples), 1e-12)), 2),
    }


def analyze_stereo(
    left: Sequence[float], right: Sequence[float], rate: int = RATE
) -> dict[str, float]:
    """Waveform report for a stereo pair: true peak and per-channel power RMS."""
    if len(left) != len(right):
        raise ValueError("left/right channels must be the same length")
    peak = max(_peak(left), _peak(right))
    return {
        "duration_sec": round(len(left) / rate, 6),
        "peak": round(peak, 6),
        "rms": round(math.sqrt((rms(left) ** 2 + rms(right) ** 2) / 2.0), 6),
        "db_peak": round(20.0 * math.log10(max(peak, 1e-12)), 2),
    }


# ---------------------------------------------------------------------------
# WAV I/O
# ---------------------------------------------------------------------------


def _write_wav(
    path: Path, left: Sequence[float], right: Sequence[float], rate: int
) -> Path:
    if len(left) != len(right):
        raise ValueError("left/right channels must be the same length")
    path.parent.mkdir(parents=True, exist_ok=True)
    interleaved = array("h")
    for l, r in zip(left, right):
        interleaved.append(int(max(-1.0, min(1.0, l)) * FULL_SCALE))
        interleaved.append(int(max(-1.0, min(1.0, r)) * FULL_SCALE))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(interleaved.tobytes())
    return path


def write_wav_stereo(
    path: str | Path, left: Sequence[float], right: Sequence[float], rate: int = RATE
) -> Path:
    """Write two mono float sequences (-1..1) as a 16-bit stereo WAV."""
    return _write_wav(Path(path), left, right, rate)


def write_wav_mono(
    path: str | Path, samples: Sequence[float], rate: int = RATE
) -> Path:
    """Write one mono float sequence (-1..1) as a 16-bit WAV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(
            array(
                "h", (int(max(-1.0, min(1.0, s)) * FULL_SCALE) for s in samples)
            ).tobytes()
        )
    return path


def read_wav_mono(path: str | Path) -> tuple[list[float], int]:
    """Read any 16-bit WAV as mono floats (-1..1) at its native rate."""
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
    samples = array("h")
    samples.frombytes(frames)
    if channels == 1:
        return [s / FULL_SCALE for s in samples], rate
    if channels == 2:
        return [
            (samples[i] + samples[i + 1]) / (2.0 * FULL_SCALE)
            for i in range(0, len(samples), 2)
        ], rate
    raise ValueError(f"unsupported channel count: {channels}")


# ---------------------------------------------------------------------------
# Sound design
# ---------------------------------------------------------------------------


def sub_drop(
    duration: float = 0.5,
    f0: float = 55.0,
    rate: int = RATE,
    intensity: float = 1.0,
    click_hz: float = 3500.0,
) -> list[float]:
    """Missing-fundamental, phone-ready sub drop.

    A 55 Hz fundamental stack (55/110/165/220 Hz) with the upper harmonics
    reinforced — small iPhone speakers reproduce 110/220 Hz far more easily
    than 55 Hz, so the pitch still reads. A 3.5 kHz transient gives the "hit"
    its attack. The fundamental sweeps down slightly for the drop feel.

    Returns mono floats in -1..1, normalized to 0.89 peak.
    """
    duration = max(0.05, float(duration))
    intensity = _clamp01(float(intensity))
    n = int(duration * rate)
    if n == 0:
        return []
    # Sweep the fundamental from 1.6x down to 1.0x over the first 120 ms.
    n = int(duration * rate)
    out = [0.0] * n
    harmonic_amps = ((1.0, 0.55), (2.0, 0.95), (3.0, 0.55), (4.0, 0.30))
    for mult, amp in harmonic_amps:
        phase = 0.0
        for i in range(n):
            t = i / rate
            # Per-harmonic frequency follows the same sweep, scaled by mult.
            frac = min(1.0, t / 0.12)
            freq = f0 * mult * (1.6 - 0.6 * frac)
            phase += TAU * freq / rate
            out[i] += amp * math.sin(phase) * 0.22 * intensity
    # 3.5 kHz transient click: 1.5 ms tone plus a touch of noise-free edge.
    click_n = max(1, int(0.0018 * rate))
    click_env = _env_ad(click_n, rate, attack=0.0005, decay=0.0012, floor=0.0001)
    click_phase = _sweep_phase(click_n, rate, click_hz, click_hz)
    for i in range(click_n):
        out[i] += 0.55 * intensity * math.sin(click_phase[i]) * click_env[i]
    # Body: a soft low thump underneath the drop.
    body_n = int(0.10 * rate)
    body_phase = _sweep_phase(body_n, rate, f0 * 0.9, f0 * 0.5, curve="log")
    body_env = _env_ad(body_n, rate, attack=0.002, decay=0.075, floor=0.0002)
    for i in range(min(body_n, n)):
        out[i] += 0.35 * intensity * math.sin(body_phase[i]) * body_env[i]
    return normalize_peak(out[:n], ceiling=0.89)


def shepard_risset(
    duration: float = 4.0,
    rate: int = RATE,
    intensity: float = 1.0,
    octaves: int = 6,
    f_min: float = 55.0,
) -> list[float]:
    """Six-octave Shepard–Risset infinite tension riser.

    Each of ``octaves`` partials sweeps upward by exactly one octave across the
    clip; its amplitude envelope fades in at the bottom of its range and out at
    the top. The ear hears a tone that never resolves — the Dunkirk illusion.
    """
    duration = max(0.25, float(duration))
    intensity = _clamp01(float(intensity))
    octaves = max(2, min(12, int(octaves)))
    n = int(duration * rate)
    if n == 0:
        return []
    out = [0.0] * n
    for k in range(octaves):
        base = f_min * (2.0**k)
        # One octave sweep, log-spaced, for this partial.
        phases = _sweep_phase(n, rate, base, base * 2.0, curve="log")
        for i in range(n):
            u = i / max(1, n - 1)
            # Fade in/out so partials never stack at the same absolute level.
            env = math.sin(math.pi * min(1.0, max(0.0, u))) ** 1.6
            # Slightly higher partials sit a little lower to keep the sum even.
            gain = 1.0 / (1.0 + 0.12 * k)
            out[i] += gain * math.sin(phases[i]) * env * (0.16 * intensity)
    # Gentle stereo-friendly width: a very short delay on the "right" is added
    # by the writer, not here, so this stays mono and deterministic.
    return normalize_peak(out, ceiling=0.89)


def _whoosh_channel(
    duration: float,
    rate: int,
    intensity: float,
    sweep_hz: tuple[float, float],
    seed: int,
) -> list[float]:
    """One deterministic band-passed noise swell (mono)."""
    duration = max(0.05, float(duration))
    intensity = _clamp01(float(intensity))
    n = int(duration * rate)
    if n == 0:
        return []
    out = [0.0] * n
    # One-pole low/high pair approximates a band pass; coefficients derived from
    # the requested sweep corners. Deterministic and cheap.
    alpha_lo = math.exp(-2.0 * math.pi * sweep_hz[0] / rate)
    alpha_hi = math.exp(-2.0 * math.pi * sweep_hz[1] / rate)
    lo = 0.0
    hi = 0.0
    rng_state = seed
    for i in range(n):
        # Deterministic xorshift noise (no random module state).
        rng_state ^= rng_state << 13
        rng_state ^= rng_state >> 17
        rng_state ^= rng_state << 5
        noise = ((rng_state & 0xFFFF) / 32767.0) * 2.0 - 1.0
        lo += (1.0 - alpha_lo) * (noise - lo)
        hi += (1.0 - alpha_hi) * (noise - hi)
        band = hi - lo
        u = i / max(1, n - 1)
        swell = math.sin(math.pi * min(1.0, max(0.0, u))) ** 1.5
        out[i] = band * swell * 0.9 * intensity
    return normalize_peak(out, ceiling=0.85)


def whoosh(
    duration: float = 0.6,
    rate: int = RATE,
    intensity: float = 1.0,
    sweep_hz: tuple[float, float] = (300.0, 4200.0),
) -> list[float]:
    """Mono band-passed noise swell with a sine amplitude envelope.

    Implemented with a one-pole band approximation (difference of two one-poles)
    so there is no SciPy/FFT dependency. The amplitude follows a sine swell, and
    the output can be panned by the caller or the writer.
    """
    return _whoosh_channel(duration, rate, intensity, sweep_hz, 0x5EED)


def whoosh_stereo(
    duration: float = 0.6,
    rate: int = RATE,
    intensity: float = 1.0,
    sweep_hz: tuple[float, float] = (300.0, 4200.0),
) -> tuple[list[float], list[float]]:
    """Stereo-panned whoosh: two independent band swells for width.

    The right channel uses a slightly different sweep and seed, so the pair reads
    as a wide whip instead of a delayed mono copy. Both channels are normalized
    to 0.85 peak.
    """
    left = _whoosh_channel(duration, rate, intensity, sweep_hz, 0x5EED)
    right = _whoosh_channel(
        duration,
        rate,
        intensity,
        (sweep_hz[0] * 0.92, sweep_hz[1] * 1.05),
        0x5EED1,
    )
    return left, right


def pop(
    duration: float = 0.14, rate: int = RATE, intensity: float = 1.0
) -> list[float]:
    """Short damped wood/bubble pop with a 2.2 kHz attack tick."""
    duration = max(0.03, float(duration))
    intensity = _clamp01(float(intensity))
    n = int(duration * rate)
    if n == 0:
        return []
    phase = 0.0
    out = [0.0] * n
    for i in range(n):
        t = i / rate
        freq = 190.0 + 140.0 * math.exp(-34.0 * t)
        phase += TAU * freq / rate
        env = math.exp(-26.0 * t) * (1.0 - math.exp(-t / 0.0015))
        out[i] = math.sin(phase) * env * 0.55 * intensity
    tick_n = max(1, int(0.006 * rate))
    tick_phase = _sweep_phase(tick_n, rate, 2200.0, 2200.0)
    tick_env = _env_ad(tick_n, rate, attack=0.0003, decay=0.004, floor=0.0001)
    for i in range(min(tick_n, n)):
        out[i] += 0.30 * intensity * math.sin(tick_phase[i]) * tick_env[i]
    return normalize_peak(out, ceiling=0.85)


def tick(
    duration: float = 0.03, rate: int = RATE, intensity: float = 1.0
) -> list[float]:
    """High, dry typewriter/UI tick."""
    duration = max(0.008, float(duration))
    intensity = _clamp01(float(intensity))
    n = int(duration * rate)
    if n == 0:
        return []
    phase = _sweep_phase(n, rate, 2600.0, 3100.0, curve="log")
    env = _env_ad(n, rate, attack=0.0002, decay=0.006, floor=0.0001)
    return normalize_peak(
        [0.6 * intensity * math.sin(phase[i]) * env[i] for i in range(n)],
        ceiling=0.9,
    )


def chime(
    duration: float = 0.7, rate: int = RATE, intensity: float = 1.0
) -> list[float]:
    """Warm two-partial bell (880 Hz + 1320 Hz) with a long-ish decay."""
    duration = max(0.1, float(duration))
    intensity = _clamp01(float(intensity))
    n = int(duration * rate)
    if n == 0:
        return []
    out = [0.0] * n
    for base, amp in ((880.0, 1.0), (1320.0, 0.42), (1760.0, 0.18)):
        phase = _sweep_phase(n, rate, base, base, curve="linear")
        env = _env_ad(n, rate, attack=0.004, decay=2.2, floor=0.0003)
        for i in range(n):
            out[i] += amp * math.sin(phase[i]) * env[i] * 0.22 * intensity
    return normalize_peak(out, ceiling=0.8)


def vinyl_stop(
    duration: float = 0.55, rate: int = RATE, intensity: float = 1.0
) -> list[float]:
    """Scratch/stop: noise wash, a downward rumble, then an abrupt cut."""
    duration = max(0.1, float(duration))
    intensity = _clamp01(float(intensity))
    n = int(duration * rate)
    if n == 0:
        return []
    out = [0.0] * n
    rng_state = 0xABCD
    for i in range(n):
        rng_state ^= rng_state << 13
        rng_state ^= rng_state >> 17
        rng_state ^= rng_state << 5
        noise = ((rng_state & 0xFFFF) / 32767.0) * 2.0 - 1.0
        u = i / max(1, n - 1)
        # Noise thins out as the record stalls; rumble falls out of filter.
        band = math.sin(math.pi * min(1.0, max(0.0, u))) ** 0.7
        out[i] += noise * band * 0.35 * intensity
    rumble_n = max(1, int(0.22 * rate))
    rumble_phase = _sweep_phase(rumble_n, rate, 90.0, 38.0, curve="log")
    rumble_env = _env_ad(rumble_n, rate, attack=0.002, decay=0.10, floor=0.0002)
    for i in range(min(rumble_n, n)):
        out[i] += 0.45 * intensity * math.sin(rumble_phase[i]) * rumble_env[i]
    # Abrupt vinyl stop at 82% — the "needle lift" edit point.
    cut = int(n * 0.82)
    for i in range(cut, n):
        out[i] *= max(0.0, 1.0 - (i - cut) / max(1, n - cut))
    return normalize_peak(out, ceiling=0.85)


def synth_procedural(
    name: str,
    duration: float | None = None,
    rate: int = RATE,
    intensity: float = 1.0,
) -> list[float]:
    """Dispatch a named one-shot. Durations default per SFX."""
    key = name.strip().lower()
    if key == "sub_drop":
        return sub_drop(duration or 0.5, rate=rate, intensity=intensity)
    if key == "shepard_riser":
        return shepard_risset(duration or 3.0, rate=rate, intensity=intensity)
    if key == "whoosh":
        return whoosh(duration or 0.6, rate=rate, intensity=intensity)
    if key == "pop":
        return pop(duration or 0.14, rate=rate, intensity=intensity)
    if key == "tick":
        return tick(duration or 0.03, rate=rate, intensity=intensity)
    if key == "chime":
        return chime(duration or 0.7, rate=rate, intensity=intensity)
    if key == "vinyl_stop":
        return vinyl_stop(duration or 0.55, rate=rate, intensity=intensity)
    raise ValueError(f"unknown sfx {name!r}; expected one of {sorted(SFX_NAMES)}")


SFX_NAMES = frozenset(
    {"sub_drop", "shepard_riser", "whoosh", "pop", "tick", "chime", "vinyl_stop"}
)


def render_sfx_pack(
    out_dir: str | Path,
    rate: int = RATE,
    names: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Render a deterministic SFX pack and write ``manifest.json`` next to it."""
    out = Path(out_dir)
    selected = list(names) if names is not None else sorted(SFX_NAMES)
    unknown = [n for n in selected if n not in SFX_NAMES]
    if unknown:
        raise ValueError(f"unknown sfx names: {unknown}")
    entries: list[dict[str, Any]] = []
    for name in sorted(selected):
        if name == "whoosh":
            left, right = whoosh_stereo(rate=rate)
            path = write_wav_stereo(out / f"{name}.wav", left, right, rate=rate)
            info = analyze_stereo(left, right, rate=rate)
            channel = "stereo"
        else:
            samples = synth_procedural(name, rate=rate)
            path = write_wav_mono(out / f"{name}.wav", samples, rate=rate)
            info = analyze_samples(samples, rate)
            channel = "mono"
        entries.append(
            {
                "name": name,
                "file": path.name,
                "duration_sec": info["duration_sec"],
                "peak": info["peak"],
                "rms": info["rms"],
                "channel": channel,
            }
        )
    channels = {entry["channel"] for entry in entries}
    manifest = {
        "sample_rate": rate,
        "channel": "mixed" if "stereo" in channels else "mono",
        "bit_depth": 16,
        "sfx": entries,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


# ---------------------------------------------------------------------------
# Eye-trace continuity (George Miller / Johnny Harris rule)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Shot:
    """A picture shot with a normalized focal anchor (0..1, origin top-left)."""

    index: int
    start_sec: float
    end_sec: float
    focal_x: float
    focal_y: float


@dataclass(frozen=True)
class Jump:
    """Focal-anchor distance between two consecutive shots."""

    frm: int
    to: int
    distance_px: float
    diagonal_px: float
    distance_pct: float
    limit_pct: float
    ok: bool


def frame_diagonal(width: float, height: float) -> float:
    return math.hypot(float(width), float(height))


def _shot_focal(shot: Shot) -> tuple[float, float]:
    return (
        min(1.0, max(0.0, float(shot.focal_x))),
        min(1.0, max(0.0, float(shot.focal_y))),
    )


def eye_trace_jumps(
    shots: Sequence[Shot],
    width: float = 1920.0,
    height: float = 1080.0,
    limit_pct: float = EYE_TRACE_LIMIT_PCT,
) -> list[Jump]:
    """Measure focal-anchor jumps across every consecutive cut."""
    diagonal = frame_diagonal(width, height)
    limit = float(limit_pct) / 100.0 * diagonal
    jumps: list[Jump] = []
    for prev, cur in itertools.pairwise(shots):
        px, py = _shot_focal(prev)
        cx, cy = _shot_focal(cur)
        dx = (cx - px) * width
        dy = (cy - py) * height
        distance = math.hypot(dx, dy)
        pct = 100.0 * distance / diagonal if diagonal else 0.0
        jumps.append(
            Jump(
                frm=prev.index,
                to=cur.index,
                distance_px=round(distance, 3),
                diagonal_px=round(diagonal, 3),
                distance_pct=round(pct, 4),
                limit_pct=float(limit_pct),
                ok=distance <= limit + 1e-9,
            )
        )
    return jumps


def clamp_eye_trace(
    shots: Sequence[Shot],
    width: float = 1920.0,
    height: float = 1080.0,
    limit_pct: float = EYE_TRACE_LIMIT_PCT,
) -> tuple[list[Shot], list[Jump]]:
    """Pull focal anchors back under the limit, moving the *current* shot.

    The solver never moves the previous shot (that would re-break the cut before
    it) and never leaves the frame: the new anchor sits on the line between the
    two anchors, at exactly ``limit_pct`` of the diagonal. Returns the adjusted
    shots and the full post-solve jump report (all ``ok=True``).
    """
    diagonal = frame_diagonal(width, height)
    allowed = float(limit_pct) / 100.0 * diagonal
    adjusted: list[Shot] = []
    prev: Shot | None = None
    for shot in shots:
        px, py = _shot_focal(shot)
        if prev is None:
            adjusted.append(shot)
            prev = shot
            continue
        ppx, ppy = _shot_focal(prev)
        dx = (px - ppx) * width
        dy = (py - ppy) * height
        distance = math.hypot(dx, dy)
        if distance <= allowed or distance <= 1e-12:
            adjusted.append(shot)
            prev = shot
            continue
        # Move the current anchor toward the previous one by the excess.
        ux, uy = dx / distance, dy / distance
        new_x = min(1.0, max(0.0, ppx + ux * allowed / width))
        new_y = min(1.0, max(0.0, ppy + uy * allowed / height))
        fixed = Shot(
            index=shot.index,
            start_sec=shot.start_sec,
            end_sec=shot.end_sec,
            focal_x=new_x,
            focal_y=new_y,
        )
        adjusted.append(fixed)
        prev = fixed
    return adjusted, eye_trace_jumps(adjusted, width, height, limit_pct)


# ---------------------------------------------------------------------------
# J-cut / L-cut timeline compiler
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Clip:
    """One timeline element with a picture rail and an optional dialogue rail."""

    clip_id: str
    picture_start: float
    picture_duration: float
    audio_start: float | None = None
    audio_duration: float | None = None
    label: str = ""


def compile_edl(
    clips: Sequence[Clip],
    *,
    transition: str = "cut",
    fps: int = 30,
) -> dict[str, Any]:
    """Compile picture/audio rails into a dry-run EDL.

    J-cut: dialogue enters before the picture (``audio_start < picture_start``).
    L-cut: dialogue outlasts the picture (``audio_end > picture_end``).
    A clip with both is reported as both. Pure picture-only clips are ``cut``.
    """
    if not clips:
        raise ValueError("clips must not be empty")
    if transition not in {"cut", "dissolve", "fade"}:
        raise ValueError(f"unsupported transition {transition!r}")
    events: list[dict[str, Any]] = []
    for clip in clips:
        if clip.picture_duration <= 0:
            raise ValueError(f"{clip.clip_id}: picture_duration must be > 0")
        p_start = float(clip.picture_start)
        p_end = p_start + float(clip.picture_duration)
        if clip.audio_start is None or clip.audio_duration is None:
            a_start = a_end = None
            cut_type = "picture_only"
        else:
            a_start = float(clip.audio_start)
            a_end = a_start + float(clip.audio_duration)
            if a_start < p_start - 1e-9:
                cut_type = "J"
            elif a_end > p_end + 1e-9:
                cut_type = "L"
            else:
                cut_type = "cut"
            if a_start < p_start - 1e-9 and a_end > p_end + 1e-9:
                cut_type = "J+L"
        events.append(
            {
                "clip_id": clip.clip_id,
                "label": clip.label or clip.clip_id,
                "picture_in": round(p_start, 6),
                "picture_out": round(p_end, 6),
                "audio_in": None if a_start is None else round(a_start, 6),
                "audio_out": None if a_end is None else round(a_end, 6),
                "cut_type": cut_type,
                "transition": transition,
                "duration_frames": round(clip.picture_duration * fps),
            }
        )
    total = max(e["picture_out"] for e in events)
    j = sum(1 for e in events if e["cut_type"].startswith("J"))
    l = sum(1 for e in events if e["cut_type"].endswith("L"))
    return {
        "edl_version": "surgical-media/1",
        "fps": fps,
        "transition_default": transition,
        "total_duration_sec": round(total, 6),
        "summary": {
            "clips": len(events),
            "j_cuts": j,
            "l_cuts": l,
            "picture_only": sum(1 for e in events if e["cut_type"] == "picture_only"),
        },
        "events": events,
    }


# ---------------------------------------------------------------------------
# Kinetic ASS captions (safe-zone clamped, overshoot pop, accent colours)
# ---------------------------------------------------------------------------


def _ass_color(hex_color: str, alpha: int = 0) -> str:
    """#RRGGBB -> &HAABBGGRR (ASS order)."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"expected #RRGGBB, got {hex_color!r}")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _escape_ass(text: str) -> str:
    return (
        text.replace("{", "\\{")
        .replace("}", "\\}")
        .replace("\n", "\\N")
        .replace("\r", "")
    )


def _estimate_text_width(text: str, font_size: float, factor: float = 0.60) -> float:
    return max(1.0, len(text) * font_size * factor)


def build_kinetic_captions(
    words: Sequence[dict[str, Any]],
    safe_zone: tuple[float, float, float, float],
    *,
    font_size: float = 64.0,
    primary: str = "#FFFFFF",
    accent: str = "#FFD166",
    outline: str = "#05070C",
    max_chars: int = 42,
    bounce: bool = True,
    style_name: str = "Default",
) -> str:
    """Compile word timings into a safe-zone-clamped kinetic ASS script.

    ``words`` items need ``word``, ``start``, ``end``; optional ``emphasis``
    (bool) paints that word in ``accent``. Chunks are packed by estimated
    width, font size shrinks to fit the safe box, and every line is clamped
    inside ``safe_zone``. ``bounce`` adds the 110% -> 100% overshoot pop.
    """
    if len(words) == 0:
        raise ValueError("words must not be empty")
    x1, y1, x2, y2 = (float(v) for v in safe_zone)
    if not (0 <= x1 < x2 and 0 <= y1 < y2):
        raise ValueError(f"invalid safe zone: {safe_zone!r}")
    safe_w = x2 - x1
    safe_h = y2 - y1
    if safe_w <= 0 or safe_h <= 0:
        raise ValueError("safe zone must have positive area")

    # Pack tokens into chunks, respecting max_chars and the safe width.
    chunks: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    current_len = 0
    for word in words:
        text = str(word["word"])
        add_len = len(text) + (1 if current else 0)
        if current and (current_len + add_len > max_chars):
            chunks.append(current)
            current, current_len = [word], len(text)
            continue
        current.append(word)
        current_len += add_len
    if current:
        chunks.append(current)

    lines: list[str] = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1920",
        "PlayResY: 1080",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        (
            "Style: "
            f"{style_name},Arial,{font_size:.1f},{_ass_color(primary)},&H000000FF,"
            f"{_ass_color(outline)},&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,"
            f"{x1:.0f},{x1:.0f},{y1:.0f},1"
        ),
        "",
        "[Events]",
    ]

    for chunk in chunks:
        text = " ".join(str(w["word"]) for w in chunk)
        # Fit the font to the safe width; never grow past the requested size.
        width = _estimate_text_width(text, font_size)
        size = font_size
        if width > safe_w * 0.96:
            size = max(12.0, font_size * (safe_w * 0.96) / width)
        width = _estimate_text_width(text, size)
        # Center in the safe box, then clamp the box around the text.
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        x = cx - width / 2.0
        y = cy - size * 0.35
        x = min(max(x, x1), max(x1, x2 - width))
        y = min(max(y, y1), max(y1, y2 - size * 1.15))
        start = min(float(w["start"]) for w in chunk)
        end = max(float(w["end"]) for w in chunk)
        if end <= start:
            end = start + 0.04
        # Per-word accent segments, keeping the line readable.
        parts: list[str] = []
        for word in chunk:
            token = _escape_ass(str(word["word"]))
            if bool(word.get("emphasis", False)):
                parts.append(
                    f"{{\\1c{_ass_color(accent)}}}{token}{{\\1c{_ass_color(primary)}}}"
                )
            else:
                parts.append(token)
        body = " ".join(parts)
        # Scale the event to the fitted size; the style font is the maximum.
        scale = max(20.0, min(100.0, size / font_size * 100.0))
        if bounce:
            motion = (
                f"\\t(0,90,\\fscx{scale * 1.10:.2f}\\fscy{scale * 1.10:.2f})"
                f"\\t(90,190,\\fscx{scale:.2f}\\fscy{scale:.2f})"
            )
        else:
            motion = ""
        over = (
            f"{{\\pos({x:.1f},{y:.1f})\\fscx{scale:.2f}\\fscy{scale:.2f}"
            f"{motion}\\fad(60,140)}}"
        )
        lines.append(
            f"Dialogue: 0,{round(start * 1000)},{round(end * 1000)},"
            f"{style_name},,0,0,0,,{over}{body}"
        )
    return "\n".join(lines) + "\n"


def ass_safe_zone(
    play_res: tuple[int, int] = (1080, 1920), margin_frac: float = 0.06
) -> tuple[float, float, float, float]:
    """Recommended 9:16 safe box for a PlayRes, with a small breathing margin."""
    w, h = play_res
    mx, my = w * margin_frac, h * 0.10
    return (mx, my, w - mx, h - my)


# ---------------------------------------------------------------------------
# Beat detection (stdlib onset envelope + tempo grid)
# ---------------------------------------------------------------------------


def _onset_envelope(
    samples: Sequence[float], rate: int, frame: int = 1024, hop: int = 256
) -> tuple[list[float], list[float]]:
    if len(samples) < frame:
        return [], []
    times: list[float] = []
    lags: list[float] = []
    prev = 0.0
    for start in range(0, len(samples) - frame + 1, hop):
        chunk = samples[start : start + frame]
        rms_now = math.sqrt(sum(s * s for s in chunk) / frame)
        times.append(start / rate)
        lags.append(max(0.0, rms_now - prev))
        prev = rms_now
    return times, lags


def _autocorrelation_bpm(
    lags: Sequence[float],
    rate: int,
    hop: int,
    bpm_min: float = 60.0,
    bpm_max: float = 180.0,
) -> float:
    if len(lags) < 8:
        return 120.0
    # Normalize and autocorrelate over a lag range covering 60..180 BPM.
    mean = sum(lags) / len(lags)
    centred = [v - mean for v in lags]
    energy = sum(v * v for v in centred) or 1.0
    best_lag = 1
    best_corr = -2.0
    for lag in range(2, len(centred) - 2):
        bpm = 60.0 * rate / (lag * hop)
        if bpm < bpm_min or bpm > bpm_max:
            continue
        corr = (
            sum(centred[i] * centred[i + lag] for i in range(len(centred) - lag))
            / energy
        )
        if corr > best_corr:
            best_corr = corr
            best_lag = lag
    # A tiny parabolic refinement around the winner, then convert to BPM.
    if 0 < best_lag < len(centred) - 1:
        y0, y1, y2 = (
            sum(
                centred[i] * centred[i + best_lag - 1]
                for i in range(len(centred) - best_lag + 1)
            )
            / energy,
            sum(
                centred[i] * centred[i + best_lag]
                for i in range(len(centred) - best_lag)
            )
            / energy,
            sum(
                centred[i] * centred[i + best_lag + 1]
                for i in range(len(centred) - best_lag - 1)
            )
            / energy,
        )
        denom = y0 - 2 * y1 + y2
        shift = 0.5 * (y0 - y2) / denom if abs(denom) > 1e-12 else 0.0
        best_lag = int(max(1, min(len(centred) - 2, best_lag + shift)))
    return 60.0 * rate / (best_lag * hop)


def detect_beats(
    samples: Sequence[float],
    rate: int = RATE,
    bpm_hint: float | None = None,
    min_interval: float = 0.20,
    max_interval: float = 1.50,
) -> list[float]:
    """Detect beat times from a waveform.

    Onset envelope -> tempo estimate (or ``bpm_hint``) -> peak picking with
    non-maximum suppression -> grid snapping. Designed for click/percussive
    tracks; returns an empty list when no onsets clear the floor.
    """
    if len(samples) < 1024:
        return []
    times, lags = _onset_envelope(samples, rate)
    if not times:
        return []
    tempo = float(bpm_hint) if bpm_hint else _autocorrelation_bpm(lags, rate, 256)
    interval = 60.0 / max(1.0, tempo)
    if not (min_interval <= interval <= max_interval):
        interval = min(max(interval, min_interval), max_interval)
    # Peak picking on the onset envelope.
    floor = max(0.02, sorted(lags)[int(len(lags) * 0.6)] if len(lags) > 4 else 0.02)
    peaks: list[int] = []
    last = -(10**9)
    for i, value in enumerate(lags):
        if value < floor:
            continue
        if i > 0 and i < len(lags) - 1 and value < lags[i - 1] and value < lags[i + 1]:
            continue
        if i - last < int(min_interval * rate / 256):
            continue
        peaks.append(i)
        last = i
    if not peaks:
        return []
    # Anchor on the strongest onset, then snap peaks to the nearest grid slot.
    anchor_idx = max(peaks, key=lambda i: lags[i])
    anchor_t = times[anchor_idx]
    beat_times: list[float] = []
    # Walk both directions from the anchor on the estimated grid.
    k = 0
    while True:
        t = anchor_t - k * interval
        if t < times[0] - interval:
            break
        if t >= times[0] - 1e-9:
            beat_times.append(t)
        k += 1
    k = 1
    while True:
        t = anchor_t + k * interval
        if t > times[-1] + interval:
            break
        beat_times.append(t)
        k += 1
    # Keep only beats that have a real onset nearby; drop empty grid slots.
    kept: list[float] = []
    for t in sorted(beat_times):
        if any(
            abs(times[i] - t) <= interval * 0.45 and lags[i] >= floor * 0.6
            for i in range(len(times))
        ):
            kept.append(t)
    # De-duplicate and keep the list ordered and inside the file.
    deduped: list[float] = []
    for t in kept:
        if not deduped or t - deduped[-1] > min_interval * 0.5:
            deduped.append(t)
    return [round(t, 6) for t in deduped if 0.0 <= t <= len(samples) / rate]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="entertainment_fx — sound design + edit physics."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pack = sub.add_parser("pack", help="render a deterministic SFX pack")
    p_pack.add_argument(
        "--pack", required=True, help="output directory for WAVs + manifest.json"
    )
    p_pack.add_argument("--rate", type=int, default=RATE)
    p_pack.add_argument(
        "--names",
        nargs="*",
        default=None,
        help="subset of: " + ", ".join(sorted(SFX_NAMES)),
    )

    p_ass = sub.add_parser("ass", help="compile kinetic captions")
    p_ass.add_argument(
        "--words", required=True, help="JSON array of {word,start,end,emphasis?}"
    )
    p_ass.add_argument("--out", required=True, help="output .ass path")
    p_ass.add_argument("--safe-x1", type=float, default=60.0)
    p_ass.add_argument("--safe-y1", type=float, default=220.0)
    p_ass.add_argument("--safe-x2", type=float, default=1020.0)
    p_ass.add_argument("--safe-y2", type=float, default=1240.0)
    p_ass.add_argument("--font-size", type=float, default=64.0)
    p_ass.add_argument("--primary", default="#FFFFFF")
    p_ass.add_argument("--accent", default="#FFD166")
    p_ass.add_argument("--max-chars", type=int, default=42)
    p_ass.add_argument("--no-bounce", action="store_true")

    args = parser.parse_args(argv)
    if args.cmd == "pack":
        manifest = render_sfx_pack(args.pack, rate=args.rate, names=args.names)
        print(
            json.dumps(
                {
                    "ok": True,
                    "out": str(Path(args.pack)),
                    "count": len(manifest["sfx"]),
                },
                indent=2,
            )
        )
        return 0
    if args.cmd == "ass":
        words = json.loads(Path(args.words).read_text(encoding="utf-8"))
        if not isinstance(words, list):
            raise ValueError("--words must be a JSON array")
        safe = (args.safe_x1, args.safe_y1, args.safe_x2, args.safe_y2)
        ass = build_kinetic_captions(
            words,
            safe,
            font_size=args.font_size,
            primary=args.primary,
            accent=args.accent,
            max_chars=args.max_chars,
            bounce=not args.no_bounce,
        )
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(ass, encoding="utf-8")
        print(
            json.dumps(
                {"ok": True, "out": str(out), "events": ass.count("\nDialogue: ")},
                indent=2,
            )
        )
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
