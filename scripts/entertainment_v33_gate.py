#!/usr/bin/env python3
"""Deterministic Entertainment & Retention Gate (v3.3 compatibility).

This is the six-dimension S_ent gate from the v3.3 studio blueprint. It audits
pre-render drafts (``--script``/``--storyboard``) and/or a rendered MP4
(``--video``) across hook, causal spine, cadence/motion, audio drama, visual
proof, and ending/loop dimensions.

It is intentionally kept separate from the v3.6 storyboard tension gate
(``scripts/entertainment_gate.py``): that gate scores the beat curve and
eye-trace; this one scores script/board/video craft with the v3.3 rubric.
Both are additive, and the v3.3 API is re-exported by ``entertainment_gate``
for the legacy CLI/test.

Exit codes:
    0 -> SHIP (S_ent >= 85.0 and 0 P0 hard-fail flags)
    2 -> POLISH_REQUIRED (70.0 <= S_ent < 85.0 and 0 P0 hard-fail flags)
    1 -> BLOCKED (S_ent < 70.0 or >= 1 P0 hard-fail flag)
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Platform Safe-Zone & Cadence Presets (aligned with platform_presets.py)
# ---------------------------------------------------------------------------
PRESET_SPECS: dict[str, dict[str, Any]] = {
    "shorts_9x16": {
        "width": 1080,
        "height": 1920,
        "safe_box": (80, 300, 930, 1500),
        "max_visual_hold_s": 3.5,
        "max_unintentional_silence_s": 0.22,
        "max_hook_s": 3.0,
        "loop_expected": True,
        "target_lufs": (-15.5, -12.5),
    },
    "youtube_16x9": {
        "width": 1920,
        "height": 1080,
        "safe_box": (96, 54, 1824, 1026),
        "max_visual_hold_s": 6.0,
        "max_unintentional_silence_s": 0.35,
        "max_hook_s": 8.0,
        "loop_expected": False,
        "target_lufs": (-17.5, -13.0),
    },
    "square_1x1": {
        "width": 1080,
        "height": 1080,
        "safe_box": (80, 80, 1000, 980),
        "max_visual_hold_s": 4.0,
        "max_unintentional_silence_s": 0.25,
        "max_hook_s": 3.5,
        "loop_expected": True,
        "target_lufs": (-15.5, -12.5),
    },
}

BANNED_HOOK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bhey\s+(guys|everyone|folks|there)\b", re.IGNORECASE),
    re.compile(r"\bwelcome\s+back\b", re.IGNORECASE),
    re.compile(r"\bin\s+this\s+video\b", re.IGNORECASE),
    re.compile(r"\btoday\s+we(?:'re|\s+are)\s+going\s+to\b", re.IGNORECASE),
    re.compile(r"\blet(?:'s|\s+us)\s+talk\s+about\b", re.IGNORECASE),
    re.compile(r"\bhave\s+you\s+ever\s+wondered\b", re.IGNORECASE),
)

BANNED_OUTRO_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bin\s+conclusion\b", re.IGNORECASE),
    re.compile(r"\bto\s+summarize\b", re.IGNORECASE),
    re.compile(r"\bthanks?\s+for\s+watching\b", re.IGNORECASE),
    re.compile(r"\bdon(?:'t|\s+not)\s+forget\s+to\s+(like|subscribe)\b", re.IGNORECASE),
    re.compile(r"\bhit\s+that\s+(like|subscribe|bell)\b", re.IGNORECASE),
    re.compile(r"\bsee\s+you\s+in\s+the\s+next\s+one\b", re.IGNORECASE),
)

CAUSAL_PIVOTS: frozenset[str] = frozenset(
    {"but", "therefore", "until", "except", "meanwhile", "callback", "twist"}
)

CAUSAL_TEXT_RE = re.compile(
    r"\b(but|however|except|until|instead|therefore|so\s+that|which\s+meant|yet|meanwhile)\b",
    re.IGNORECASE,
)

VISUAL_PROOF_TOKENS: tuple[str, ...] = (
    "dataviz",
    "chart",
    "graph",
    "odometer",
    "map",
    "ui",
    "mockup",
    "terminal",
    "code",
    "svg",
    "3d",
    "threejs",
    "blender",
    "diorama",
    "broll",
    "b_roll",
    "media",
    "video",
    "photo",
    "gameplay",
    "diagram",
    "wave",
    "receipt",
)

TEXT_ONLY_TOKENS: frozenset[str] = frozenset(
    {"text", "title", "caption", "bullet", "bullets", "quote", "card", "subtitle"}
)


@dataclasses.dataclass
class Finding:
    severity: str  # "P0", "P1", "P2"
    dimension: str
    code: str
    message: str
    fix: str


@dataclasses.dataclass
class GateReport:
    preset: str
    score: float
    verdict: str
    exit_code: int
    subscores: dict[str, float]
    weights: dict[str, int]
    metrics: dict[str, Any]
    findings: list[Finding]

    def to_dict(self) -> dict[str, Any]:
        return {
            "preset": self.preset,
            "score": round(self.score, 2),
            "verdict": self.verdict,
            "exit_code": self.exit_code,
            "subscores": {k: round(v, 4) for k, v in self.subscores.items()},
            "weights": self.weights,
            "metrics": self.metrics,
            "findings": [dataclasses.asdict(f) for f in self.findings],
        }


# ---------------------------------------------------------------------------
# Helpers: JSON extraction & safe subprocess FFmpeg probes
# ---------------------------------------------------------------------------
def _load_json(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise TypeError(f"{path} must contain a top-level JSON object.")
    return data


def _extract_scenes(doc: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not doc:
        return []
    for key in ("scenes", "beats", "shots", "segments"):
        val = doc.get(key)
        if isinstance(val, list):
            return [item for item in val if isinstance(item, dict)]
    return []


def _scene_text(scene: dict[str, Any]) -> str:
    for key in ("spoken_text", "narration", "text", "voiceover", "line", "script"):
        val = scene.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _scene_duration(scene: dict[str, Any]) -> float | None:
    for key in ("duration_s", "duration", "length_s", "dur"):
        val = scene.get(key)
        if isinstance(val, (int, float)) and val > 0:
            return float(val)
    start, end = scene.get("start_s"), scene.get("end_s")
    if (
        isinstance(start, (int, float))
        and isinstance(end, (int, float))
        and end > start
    ):
        return float(end - start)
    return None


def _run_cmd(args: list[str], timeout_s: int = 90) -> tuple[int, str, str]:
    """Safe list-arg subprocess runner (shell=False, strict timeout)."""
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_s,
            shell=False,
            stdin=subprocess.DEVNULL,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return -1, "", str(exc)


def _probe_video(video_path: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Run deterministic FFprobe + FFmpeg temporal & loudness telemetry."""
    telemetry: dict[str, Any] = {"available": False}
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        telemetry["error"] = "ffmpeg/ffprobe not found on PATH"
        return telemetry

    rc, out, err = _run_cmd(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,width,height,r_frame_rate",
            "-of",
            "json",
            str(video_path),
        ]
    )
    if rc != 0:
        telemetry["error"] = f"ffprobe failed: {err.strip()}"
        return telemetry

    info = json.loads(out or "{}")
    duration = float(info.get("format", {}).get("duration", 0.0) or 0.0)
    streams = info.get("streams", [])
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    v_stream: dict[str, Any] = next(
        (s for s in streams if s.get("codec_type") == "video"), {}
    )

    telemetry.update(
        {
            "available": True,
            "duration_s": round(duration, 3),
            "width": v_stream.get("width"),
            "height": v_stream.get("height"),
            "has_audio": has_audio,
        }
    )

    freeze_cap = spec["max_visual_hold_s"]
    v_filter = (
        f"blackdetect=d=0.12:pix_th=0.10,"
        f"freezedetect=n=-60dB:d={freeze_cap:.2f},"
        f"scdet=threshold=12"
    )
    _, _, v_err = _run_cmd(
        [
            ffmpeg_bin,
            "-hide_banner",
            "-i",
            str(video_path),
            "-vf",
            v_filter,
            "-f",
            "null",
            "-",
        ]
    )

    black_starts = [float(m) for m in re.findall(r"black_start:([0-9.]+)", v_err)]
    opening_black = any(bs <= 0.35 for bs in black_starts)
    freeze_durations = [
        float(m) for m in re.findall(r"freeze_duration:\s*([0-9.]+)", v_err)
    ]
    scene_cut_times = [
        float(m) for m in re.findall(r"lavfi\.scd\.time:\s*([0-9.]+)", v_err)
    ]

    telemetry["opening_black_intro"] = opening_black
    telemetry["freeze_events"] = len(freeze_durations)
    telemetry["max_freeze_s"] = (
        round(max(freeze_durations), 3) if freeze_durations else 0.0
    )
    telemetry["detected_visual_cuts"] = len(scene_cut_times)
    telemetry["avg_cut_interval_s"] = (
        round(duration / max(1, len(scene_cut_times) + 1), 3) if duration > 0 else 0.0
    )

    if has_audio:
        sil_cap = spec["max_unintentional_silence_s"]
        a_filter = f"silencedetect=n=-42dB:d={sil_cap:.2f},ebur128=framelog=quiet"
        _, _, a_err = _run_cmd(
            [
                ffmpeg_bin,
                "-hide_banner",
                "-i",
                str(video_path),
                "-af",
                a_filter,
                "-f",
                "null",
                "-",
            ]
        )
        sil_durations = [
            float(m) for m in re.findall(r"silence_duration:\s*([0-9.]+)", a_err)
        ]
        sil_ends = [float(m) for m in re.findall(r"silence_end:\s*([0-9.]+)", a_err)]
        tail_silence = 0.0
        if sil_ends and sil_durations and abs(duration - sil_ends[-1]) <= 0.15:
            tail_silence = sil_durations[-1]

        lufs_matches = re.findall(r"I:\s*(-?[0-9.]+)\s*LUFS", a_err)
        lra_matches = re.findall(r"LRA:\s*([0-9.]+)\s*LU", a_err)

        telemetry["silence_events"] = len(sil_durations)
        telemetry["max_silence_s"] = (
            round(max(sil_durations), 3) if sil_durations else 0.0
        )
        telemetry["tail_silence_s"] = round(tail_silence, 3)
        telemetry["integrated_lufs"] = float(lufs_matches[-1]) if lufs_matches else None
        telemetry["loudness_range_lu"] = float(lra_matches[-1]) if lra_matches else None

    return telemetry


# ---------------------------------------------------------------------------
# Six Dimension Evaluators (each returns normalized score in [0.0, 1.0])
# ---------------------------------------------------------------------------
def _eval_hook(
    script_doc: dict[str, Any] | None,
    script_scenes: list[dict[str, Any]],
    board_scenes: list[dict[str, Any]],
    video_tel: dict[str, Any],
    spec: dict[str, Any],
    findings: list[Finding],
) -> tuple[float, dict[str, Any]]:
    score = 1.0
    info: dict[str, Any] = {}

    if video_tel.get("opening_black_intro"):
        score -= 0.65
        findings.append(
            Finding(
                "P0",
                "hook",
                "HOOK_BLACK_INTRO",
                "Black frames detected within the first 0.35s of the video.",
                "Remove fade-in/bumper; start Frame 0 immediately on your recurring visual anchor in motion.",
            )
        )

    first_text = _scene_text(script_scenes[0]) if script_scenes else ""
    info["opening_line"] = first_text[:120]
    for pat in BANNED_HOOK_PATTERNS:
        if pat.search(first_text):
            score -= 0.60
            findings.append(
                Finding(
                    "P0",
                    "hook",
                    "HOOK_BANNED_GREETING",
                    f"Opening line uses banned retention-killer phrasing: '{pat.pattern}'.",
                    "Delete greeting/meta-intro; open mid-paradox, concrete metric, or micro-conflict within 2.5s.",
                )
            )
            break

    has_anchor = bool(script_doc and script_doc.get("visual_anchor"))
    info["has_visual_anchor"] = has_anchor
    if script_doc is not None and not has_anchor:
        score -= 0.15
        findings.append(
            Finding(
                "P2",
                "hook",
                "HOOK_MISSING_VISUAL_ANCHOR",
                "Script lacks an explicit top-level 'visual_anchor' field.",
                "Define a concrete physical visual anchor (object, wave, map border, receipt) that recurs 2-3x.",
            )
        )

    first_dur = (
        _scene_duration(board_scenes[0])
        if board_scenes
        else (_scene_duration(script_scenes[0]) if script_scenes else None)
    )
    info["hook_duration_s"] = first_dur
    if first_dur is not None and first_dur > spec["max_hook_s"]:
        score -= 0.25
        findings.append(
            Finding(
                "P1",
                "hook",
                "HOOK_TOO_SLOW",
                f"Beat 1 lasts {first_dur:.2f}s (preset cap: {spec['max_hook_s']:.1f}s).",
                "Compress Beat 1 verbal hook to <=2.5s and trigger first visual state change immediately.",
            )
        )

    return max(0.0, min(1.0, score)), info


def _eval_causal_spine(
    script_scenes: list[dict[str, Any]],
    findings: list[Finding],
) -> tuple[float, dict[str, Any]]:
    if len(script_scenes) < 2:
        return 0.75, {
            "scene_count": len(script_scenes),
            "note": "Insufficient scenes for spine audit",
        }

    body = script_scenes[1:]
    causal_hits = 0
    open_loops = 0
    kokoro_outliers = 0
    contrast_hits = 0

    for sc in script_scenes:
        if sc.get("open_loop") or sc.get("open_loop_action"):
            open_loops += 1
        if sc.get("contrast_device") or sc.get("comedy_device"):
            contrast_hits += 1
        txt = _scene_text(sc)
        word_count = len(txt.split())
        if word_count > 65:
            kokoro_outliers += 1

    for sc in body:
        logic = str(sc.get("transition_logic", "")).strip().lower()
        txt = _scene_text(sc)
        if logic in CAUSAL_PIVOTS or CAUSAL_TEXT_RE.search(txt):
            causal_hits += 1

    causal_ratio = causal_hits / max(1, len(body))
    score = min(1.0, causal_ratio / 0.45) * 0.70

    if open_loops >= 1:
        score += 0.15
    else:
        findings.append(
            Finding(
                "P1",
                "causal_spine",
                "NO_OPEN_LOOP",
                "No open curiosity loops declared in script beats.",
                "Open a Master Curiosity Loop in Beat 1 and defer full resolution until the final 15%.",
            )
        )

    if contrast_hits >= 1:
        score += 0.15
    else:
        findings.append(
            Finding(
                "P2",
                "causal_spine",
                "NO_CONTRAST_OR_COMEDY_BEAT",
                "No explicit contrast_device or comedy_device beats found.",
                "Inject at least one Audio-Visual Contradiction, Rule-of-Three escalation, or Skeptic interjection.",
            )
        )

    if causal_ratio < 0.45:
        findings.append(
            Finding(
                "P1",
                "causal_spine",
                "WEAK_CAUSAL_SPINE",
                f"Only {causal_ratio:.0%} of body beats use causal pivots (target >=45% 'but/therefore/until').",
                "Rewrite sequential 'and then' beats into complications, counterexamples, or stakes reversals.",
            )
        )

    if kokoro_outliers > 0:
        score -= min(0.20, 0.08 * kokoro_outliers)
        findings.append(
            Finding(
                "P1",
                "causal_spine",
                "KOKORO_CHUNK_TOO_LONG",
                f"{kokoro_outliers} beat(s) exceed 65 words, risking Kokoro-82M intonation rush.",
                "Split long narration blocks via `scripts/entertainment_fx.py chunk-kokoro` into 18-35 word chunks.",
            )
        )

    return max(0.0, min(1.0, score)), {
        "causal_ratio": round(causal_ratio, 3),
        "open_loops": open_loops,
        "contrast_hits": contrast_hits,
        "kokoro_long_beats": kokoro_outliers,
    }


def _eval_cadence(
    board_scenes: list[dict[str, Any]],
    video_tel: dict[str, Any],
    spec: dict[str, Any],
    findings: list[Finding],
) -> tuple[float, dict[str, Any]]:
    score = 1.0
    cap = spec["max_visual_hold_s"]
    durations = [d for sc in board_scenes if (d := _scene_duration(sc)) is not None]
    over_cap = [d for d in durations if d > cap]
    max_hold = max(durations) if durations else 0.0

    if over_cap:
        penalty = min(0.60, 0.18 * len(over_cap))
        score -= penalty
        severity = "P0" if max_hold > cap * 2.0 else "P1"
        findings.append(
            Finding(
                severity,
                "cadence_motion",
                "STATIC_HOLD_BREACH",
                f"{len(over_cap)} scene(s) exceed {cap:.1f}s hold cap (max={max_hold:.2f}s).",
                "Split long holds with a log-space punch-in, B-roll cutaway, dataviz reveal, or UI popup.",
            )
        )

    if video_tel.get("available"):
        freezes = int(video_tel.get("freeze_events", 0))
        max_freeze = float(video_tel.get("max_freeze_s", 0.0))
        if freezes > 0:
            score -= min(0.50, 0.25 * freezes)
            findings.append(
                Finding(
                    "P0" if max_freeze > cap * 1.5 else "P1",
                    "cadence_motion",
                    "FROZEN_FRAMES_DETECTED",
                    f"FFmpeg freezedetect flagged {freezes} static hold(s) (max={max_freeze:.2f}s).",
                    "Apply Living-Canvas secondary motion (camera drift, animated particles, or 8-fps boil).",
                )
            )

        avg_cut = float(video_tel.get("avg_cut_interval_s", 0.0))
        if avg_cut > cap * 1.35:
            score -= 0.20
            findings.append(
                Finding(
                    "P1",
                    "cadence_motion",
                    "LOW_CUT_CADENCE",
                    f"Average detected visual cut interval is {avg_cut:.2f}s (target <={cap * 1.2:.1f}s).",
                    "Increase pattern-interrupt frequency and snap montage cuts to BGM onsets.",
                )
            )

    return max(0.0, min(1.0, score)), {
        "max_storyboard_hold_s": round(max_hold, 3),
        "over_cap_scenes": len(over_cap),
        "video_freeze_events": video_tel.get("freeze_events", 0),
        "video_avg_cut_s": video_tel.get("avg_cut_interval_s", None),
    }


def _compute_tension_curve(
    script_scenes: list[dict[str, Any]],
    board_scenes: list[dict[str, Any]],
) -> tuple[list[float], str, int]:
    """Compute per-beat tension [0..1], an ASCII sparkline, and flatline runs."""
    scenes = board_scenes or script_scenes
    if not scenes:
        return [], "", 0

    levels: list[float] = []
    for idx, sc in enumerate(scenes):
        energy = 0.42
        logic = str(sc.get("transition_logic", "")).lower()
        if logic in ("hook", "payoff", "twist"):
            energy += 0.34
        elif logic in CAUSAL_PIVOTS:
            energy += 0.22
        elif logic == "loop_bridge":
            energy += 0.26

        dur = _scene_duration(sc)
        if dur is not None:
            if dur <= 2.2:
                energy += 0.14
            elif dur >= 4.5:
                energy -= 0.16

        if sc.get("contrast_device") or sc.get("comedy_device"):
            energy += 0.12
        if sc.get("vacuum_ms") or sc.get("pre_punchline_silence_ms"):
            energy -= 0.18
        cues = sc.get("sfx_cues") or sc.get("sfx") or []
        if isinstance(cues, list) and len(cues) >= 2:
            energy += 0.08
        if len(scenes) >= 4 and idx >= len(scenes) - 2:
            energy += 0.06
        levels.append(round(max(0.05, min(1.0, energy)), 3))

    blocks = "▁▂▃▄▅▆▇█"
    spark = "".join(blocks[min(7, int(v * 7.99))] for v in levels)

    flat_runs = 0
    for i in range(len(levels) - 2):
        tri = levels[i : i + 3]
        if (max(tri) - min(tri)) < 0.055:
            flat_runs += 1
    return levels, spark, flat_runs


def _eval_audio_drama(
    script_scenes: list[dict[str, Any]],
    board_scenes: list[dict[str, Any]],
    video_tel: dict[str, Any],
    spec: dict[str, Any],
    findings: list[Finding],
) -> tuple[float, dict[str, Any]]:
    score = 1.0
    scenes = board_scenes or script_scenes
    sfx_count = 0
    intentional_pauses = 0
    dynamic_shifts = 0

    for sc in scenes:
        cues = sc.get("sfx_cues") or sc.get("sfx") or []
        if isinstance(cues, list):
            sfx_count += len(cues)
        elif isinstance(cues, str) and cues.strip():
            sfx_count += 1
        if sc.get("pre_punchline_silence_ms") or sc.get("vacuum_ms"):
            intentional_pauses += 1
            dynamic_shifts += 1
        if sc.get("bgm_filter") or sc.get("voice_id") or sc.get("speaker"):
            dynamic_shifts += 1

    sfx_density = sfx_count / max(1, len(scenes)) if scenes else 0.0
    if scenes and sfx_density < 0.5:
        score -= 0.25
        findings.append(
            Finding(
                "P1",
                "audio_drama",
                "LOW_SFX_DENSITY",
                f"SFX cue density is {sfx_density:.2f}/scene (target >=0.50).",
                "Generate missing foley with `scripts/entertainment_fx.py gen-sfx` and lead cuts by -90ms (J-cut).",
            )
        )

    if scenes and dynamic_shifts == 0:
        score -= 0.20
        findings.append(
            Finding(
                "P2",
                "audio_drama",
                "FLAT_AUDIO_DYNAMICS",
                "No BGM filter sweeps, 220ms pre-punchline vacuum mutes, or dual-voice shifts declared.",
                "Add at least one BGM lowpass suspense drop or 220ms pre-punchline mute via `entertainment_fx.py`.",
            )
        )

    if video_tel.get("available"):
        if not video_tel.get("has_audio"):
            score = 0.0
            findings.append(
                Finding(
                    "P0",
                    "audio_drama",
                    "MISSING_AUDIO_STREAM",
                    "Rendered MP4 contains no audio stream.",
                    "Master 3-layer VO + sidechain-ducked BGM + SFX track before delivery.",
                )
            )
        else:
            lufs = video_tel.get("integrated_lufs")
            lo, hi = spec["target_lufs"]
            if lufs is not None and not (lo <= lufs <= hi):
                score -= 0.25
                findings.append(
                    Finding(
                        "P1",
                        "audio_drama",
                        "LUFS_OUT_OF_RANGE",
                        f"Integrated loudness is {lufs:.1f} LUFS (target [{lo:.1f}, {hi:.1f}] LUFS).",
                        "Run EBU R128 `loudnorm=I=-14:TP=-1.5:LRA=11` with `amix=normalize=0`.",
                    )
                )
            sil_events = int(video_tel.get("silence_events", 0))
            unexplained_silences = max(0, sil_events - intentional_pauses)
            if unexplained_silences >= 2:
                score -= min(0.30, 0.10 * unexplained_silences)
                findings.append(
                    Finding(
                        "P1",
                        "audio_drama",
                        "DEAD_AIR_LEAKS",
                        f"Detected {unexplained_silences} unintentional dead-air pocket(s) >{spec['max_unintentional_silence_s']}s.",
                        "Tighten inter-beat silence trims in `tts_align.py` / `audio_dsp.py` to 45-90ms.",
                    )
                )

    return max(0.0, min(1.0, score)), {
        "sfx_density": round(sfx_density, 3),
        "dynamic_shifts": dynamic_shifts,
        "integrated_lufs": video_tel.get("integrated_lufs"),
        "silence_events": video_tel.get("silence_events", 0),
    }


def _eval_visual_proof(
    board_scenes: list[dict[str, Any]],
    spec: dict[str, Any],
    findings: list[Finding],
) -> tuple[float, dict[str, Any]]:
    if not board_scenes:
        return 0.80, {"note": "No storyboard provided; visual proof skipped"}

    proof_scenes = 0
    safe_breaches = 0
    linear_zooms = 0
    eye_jumps: list[float] = []
    prev_focal: tuple[float, float] | None = None
    sx0, sy0, sx1, sy1 = spec["safe_box"]
    diag = math.hypot(float(spec["width"]), float(spec["height"]))

    for sc in board_scenes:
        raw_els = (
            sc.get("visual_elements") or sc.get("elements") or sc.get("layers") or []
        )
        el_names: list[str] = []
        if isinstance(raw_els, list):
            for el in raw_els:
                if isinstance(el, str):
                    el_names.append(el.lower())
                elif isinstance(el, dict):
                    el_names.append(str(el.get("type") or el.get("kind") or "").lower())

        has_proof = any(
            any(tok in name for tok in VISUAL_PROOF_TOKENS) for name in el_names
        ) or bool(
            sc.get("visual_proof_type") or sc.get("backend_3d") or sc.get("b_roll")
        )

        only_text = bool(el_names) and all(
            name in TEXT_ONLY_TOKENS for name in el_names
        )
        if has_proof and not only_text:
            proof_scenes += 1

        cam = str(sc.get("camera_motion", "")).lower()
        if "linear_zoom" in cam or cam == "zoom_linear":
            linear_zooms += 1

        fp = sc.get("focal_point")
        if isinstance(fp, (list, tuple)) and len(fp) == 2:
            fx, fy = float(fp[0]), float(fp[1])
            cur = (
                (fx / spec["width"], fy / spec["height"])
                if (fx > 1.0 or fy > 1.0)
                else (fx, fy)
            )
            if prev_focal is not None:
                jump = math.hypot(
                    cur[0] - prev_focal[0], cur[1] - prev_focal[1]
                ) / math.sqrt(2.0)
                trans = str(sc.get("transition_in", "")).lower()
                if "whip" not in trans and "match" not in trans:
                    eye_jumps.append(round(jump, 4))
            prev_focal = cur

        box = sc.get("caption_box")
        if isinstance(box, dict):
            x, y = float(box.get("x", sx0)), float(box.get("y", sy0))
            w, h = float(box.get("w", 0)), float(box.get("h", 0))
            if x < sx0 or y < sy0 or (x + w) > sx1 or (y + h) > sy1:
                safe_breaches += 1

    proof_ratio = proof_scenes / max(1, len(board_scenes))
    score = min(1.0, proof_ratio / 0.75)

    if proof_ratio < 0.75:
        findings.append(
            Finding(
                "P1",
                "visual_proof",
                "SLIDE_DECK_OVERUSE",
                f"Only {proof_ratio:.0%} of beats feature visual proof (target >=75% non-text elements).",
                "Replace text-only cards with `dataviz.py`, `maps.py`, `ui_mockups.py`, `svg.py`, 3D, or B-roll.",
            )
        )

    if linear_zooms > 0:
        score -= min(0.20, 0.10 * linear_zooms)
        findings.append(
            Finding(
                "P2",
                "visual_proof",
                "LINEAR_ZOOM_DETECTED",
                f"{linear_zooms} beat(s) specify linear zoom instead of log-space exponential zoom.",
                "Use `entertainment_fx.log_zoom(s0, s1, expo_out(t))` in `camera.py`.",
            )
        )

    if safe_breaches > 0:
        score -= 0.45
        findings.append(
            Finding(
                "P0",
                "visual_proof",
                "SAFE_ZONE_BREACH",
                f"{safe_breaches} caption box(es) fall outside {spec['safe_box']} platform safe zone.",
                "Clamp caption/UI overlays inside safe bounds and inspect pre-render beat contact sheet.",
            )
        )

    max_eye_jump = max(eye_jumps) if eye_jumps else 0.0
    if max_eye_jump > 0.22:
        score -= 0.15
        findings.append(
            Finding(
                "P2",
                "visual_proof",
                "EYE_TRACE_WHIPLASH",
                f"Hard cut shifts focal anchor by {max_eye_jump:.0%} of frame diagonal (ideal <=10%, cap 22%).",
                "Align consecutive `focal_point` centroids via `entertainment_fx.solve_eye_trace_anchor` or bridge with a whip-pan.",
            )
        )

    return max(0.0, min(1.0, score)), {
        "visual_proof_ratio": round(proof_ratio, 3),
        "safe_zone_breaches": safe_breaches,
        "linear_zooms": linear_zooms,
        "max_eye_trace_jump_diag": max_eye_jump,
        "frame_diag_px": round(diag, 1),
    }


def _eval_ending(
    script_scenes: list[dict[str, Any]],
    video_tel: dict[str, Any],
    spec: dict[str, Any],
    findings: list[Finding],
) -> tuple[float, dict[str, Any]]:
    score = 1.0
    last_scene = script_scenes[-1] if script_scenes else {}
    last_text = _scene_text(last_scene)

    for pat in BANNED_OUTRO_PATTERNS:
        if pat.search(last_text):
            score -= 0.70
            findings.append(
                Finding(
                    "P0",
                    "ending_loop",
                    "BANNED_OUTRO_CLICHE",
                    f"Closing line contains retention-cliff outro cliché: '{pat.pattern}'.",
                    "Cut outro chatter; end on peak payoff or grammatically bridge straight into Word 1 of Beat 1.",
                )
            )
            break

    has_loop_tag = str(last_scene.get("transition_logic", "")).lower() == "loop_bridge"
    if spec["loop_expected"] and script_scenes and not has_loop_tag:
        score -= 0.25
        findings.append(
            Finding(
                "P2",
                "ending_loop",
                "MISSING_LOOP_BRIDGE",
                "Short-form closing beat does not declare 'loop_bridge' for an infinite loop seam.",
                "End with a bridging clause feeding directly into Frame 0's first word with <=50ms tail gap.",
            )
        )

    tail_sil = float(video_tel.get("tail_silence_s", 0.0) or 0.0)
    if spec["loop_expected"] and video_tel.get("available") and tail_sil > 0.12:
        score -= 0.25
        findings.append(
            Finding(
                "P1",
                "ending_loop",
                "TRAILING_DEAD_AIR",
                f"Trailing silence of {tail_sil:.2f}s breaks seamless Short loop playback.",
                "Trim trailing silence to <=50ms in `conform.py`.",
            )
        )

    return max(0.0, min(1.0, score)), {
        "has_loop_bridge": has_loop_tag,
        "tail_silence_s": tail_sil,
    }


# ---------------------------------------------------------------------------
# Master Scorer & CLI Formatters
# ---------------------------------------------------------------------------
def evaluate(
    *,
    script_path: Path | None,
    storyboard_path: Path | None,
    video_path: Path | None,
    preset: str,
) -> GateReport:
    if preset not in PRESET_SPECS:
        raise ValueError(
            f"Unknown preset '{preset}'. Choose from: {', '.join(PRESET_SPECS)}"
        )
    spec = PRESET_SPECS[preset]

    script_doc = _load_json(script_path)
    board_doc = _load_json(storyboard_path)
    script_scenes = _extract_scenes(script_doc)
    board_scenes = _extract_scenes(board_doc) or script_scenes
    video_tel = _probe_video(video_path, spec) if video_path else {"available": False}

    findings: list[Finding] = []
    weights = {
        "hook": 20,
        "causal_spine": 15,
        "cadence_motion": 20,
        "audio_drama": 20,
        "visual_proof": 15,
        "ending_loop": 10,
    }

    h_val, h_meta = _eval_hook(
        script_doc, script_scenes, board_scenes, video_tel, spec, findings
    )
    n_val, n_meta = _eval_causal_spine(script_scenes, findings)
    p_val, p_meta = _eval_cadence(board_scenes, video_tel, spec, findings)
    a_val, a_meta = _eval_audio_drama(
        script_scenes, board_scenes, video_tel, spec, findings
    )
    v_val, v_meta = _eval_visual_proof(board_scenes, spec, findings)
    e_val, e_meta = _eval_ending(script_scenes, video_tel, spec, findings)

    tension_levels, tension_spark, flat_runs = _compute_tension_curve(
        script_scenes, board_scenes
    )
    if flat_runs > 0 and len(tension_levels) >= 4:
        p_val = max(0.0, p_val - min(0.18, 0.08 * flat_runs))
        findings.append(
            Finding(
                "P2",
                "cadence_motion",
                "TENSION_FLATLINE",
                f"Detected {flat_runs} monotone energy flatline run(s) across tension curve [{tension_spark}].",
                "Sculpt sawtooth waves: alternate rapid escalation cuts with a 220ms silent trough or deadpan twist.",
            )
        )
    p_meta["tension_curve"] = tension_levels
    p_meta["tension_sparkline"] = tension_spark
    p_meta["flatline_runs"] = flat_runs

    subscores = {
        "hook": h_val,
        "causal_spine": n_val,
        "cadence_motion": p_val,
        "audio_drama": a_val,
        "visual_proof": v_val,
        "ending_loop": e_val,
    }
    total_score = sum(weights[k] * subscores[k] for k in weights)
    has_p0 = any(f.severity == "P0" for f in findings)

    if has_p0 or total_score < 70.0:
        verdict, exit_code = "BLOCKED", 1
    elif total_score < 85.0:
        verdict, exit_code = "POLISH_REQUIRED", 2
    else:
        verdict, exit_code = "SHIP", 0

    return GateReport(
        preset=preset,
        score=total_score,
        verdict=verdict,
        exit_code=exit_code,
        subscores=subscores,
        weights=weights,
        metrics={
            "hook": h_meta,
            "causal_spine": n_meta,
            "cadence_motion": p_meta,
            "audio_drama": a_meta,
            "visual_proof": v_meta,
            "ending_loop": e_meta,
            "video_probe": video_tel,
        },
        findings=findings,
    )


def format_markdown(report: GateReport) -> str:
    spark = report.metrics.get("cadence_motion", {}).get("tension_sparkline", "")
    lines = [
        f"# Surgical Media Entertainment Gate — **{report.verdict}** (`{report.score:.1f} / 100`)",
        f"- **Preset:** `{report.preset}` | **Exit Code:** `{report.exit_code}`"
        + (f" | **Tension Curve:** `{spark}`" if spark else ""),
        "",
        "| Dimension | Weight | Normalized | Points |",
        "| :--- | :---: | :---: | :---: |",
    ]
    for dim, weight in report.weights.items():
        val = report.subscores[dim]
        lines.append(f"| `{dim}` | {weight} | {val:.2f} | **{weight * val:.1f}** |")

    if report.findings:
        lines.extend(["", "## Findings & Auto-Fix Directives"])
        for f in sorted(report.findings, key=lambda item: item.severity):
            lines.append(
                f"- **[{f.severity}] `{f.code}` (`{f.dimension}`):** {f.message}  \n"
                f"  *Fix:* {f.fix}"
            )
    else:
        lines.extend(["", "Zero defects detected. Cleared for publish."])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic Entertainment & Retention Gate (v3.3 compatibility)."
    )
    parser.add_argument("--script", type=Path, help="Path to script.json")
    parser.add_argument("--storyboard", type=Path, help="Path to storyboard.json")
    parser.add_argument(
        "--video", type=Path, help="Path to rendered MP4 for FFmpeg probes"
    )
    parser.add_argument(
        "--preset",
        choices=sorted(PRESET_SPECS.keys()),
        default="shorts_9x16",
        help="Target platform preset (default: shorts_9x16)",
    )
    parser.add_argument(
        "--json", action="store_true", dest="as_json", help="Emit JSON output"
    )
    parser.add_argument("--markdown", action="store_true", help="Emit Markdown report")
    args = parser.parse_args(argv)

    if not any((args.script, args.storyboard, args.video)):
        parser.error("Provide at least one of --script, --storyboard, or --video.")

    report = evaluate(
        script_path=args.script,
        storyboard_path=args.storyboard,
        video_path=args.video,
        preset=args.preset,
    )

    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_markdown(report))
    return report.exit_code


if __name__ == "__main__":
    sys.exit(main())
