"""Regression suite for the v3.6 entertainment / cinema-physics toolkit.

Covers:

* pure-stdlib WAV synthesis, deterministic SFX packs and WAV round-trips;
* the missing-fundamental sub drop and the rising Shepard–Risset riser;
* eye-trace clamping to the 10%-of-diagonal rule;
* J-cut/L-cut EDL compilation;
* safe-zone-clamped kinetic ASS with per-event scale/bounce/accent;
* 120 BPM beat detection on a synthetic click train;
* gate exit codes 0/2/1 for ship / revise / block boards;
* the prompt-to-blueprint director end-to-end, including schema-valid JSON
  and the optional SFX pack;
* AST hygiene: no shell=True, no third-party imports in the new modules.

Run with the repo dev environment::

    python3 -m pytest tests/test_entertainment_suite.py -q
"""

from __future__ import annotations

import ast
import itertools
import json
import math
import re
import subprocess
import sys
import wave
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
NEW_MODULES = (
    SCRIPTS / "entertainment_fx.py",
    SCRIPTS / "entertainment_gate.py",
    SCRIPTS / "entertainment_director.py",
)


def _run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _goertzel(samples: list[float], rate: int, freq: float, seconds: float) -> float:
    """One-bin DFT magnitude (no NumPy) for a quick spectral claim."""
    n = min(len(samples), int(seconds * rate))
    if n == 0:
        return 0.0
    target = samples[:n]
    w = 2.0 * math.pi * freq / rate
    coeff = 2.0 * math.cos(w)
    s1 = s2 = 0.0
    for x in target:
        s0 = x + coeff * s1 - s2
        s2 = s1
        s1 = s0
    return math.sqrt(max(0.0, s1 * s1 + s2 * s2 - coeff * s1 * s2))


def _zcr(samples: list[float]) -> float:
    if len(samples) < 2:
        return 0.0
    crossings = sum(1 for a, b in itertools.pairwise(samples) if (a < 0) != (b < 0))
    return crossings / len(samples)


def _click_train(seconds: float, bpm: int, rate: int = 48000) -> list[float]:
    n = int(seconds * rate)
    interval = 60.0 / bpm
    signal = [0.0] * n
    click_len = int(0.01 * rate)
    for beat in range(int(seconds / interval) + 1):
        start = int(beat * interval * rate)
        for i in range(click_len):
            idx = start + i
            if idx >= n:
                break
            signal[idx] = (
                0.8
                * math.sin(2.0 * math.pi * 1000.0 * i / rate)
                * math.exp(-i / (0.005 * rate))
            )
    return signal


def _scene(
    scene_id: str,
    start: float,
    duration: float,
    word_count: int,
    *,
    focal: tuple[float, float] = (0.5, 0.5),
    sfx: int = 0,
) -> dict[str, object]:
    words = []
    cursor = start + 0.2
    slot = max(0.12, (duration - 0.6) / max(1, word_count))
    for index in range(word_count):
        words.append(
            {
                "word": f"w{index}",
                "start": round(cursor, 3),
                "end": round(cursor + slot * 0.8, 3),
            }
        )
        cursor += slot
    narration = " ".join(f"w{index}" for index in range(word_count))
    return {
        "scene_id": scene_id,
        "archetype": "doc_essay",
        "start_sec": start,
        "duration_sec": duration,
        "narration": narration,
        "focal_x": focal[0],
        "focal_y": focal[1],
        "words": words,
        "sfx_events": [
            {"t_sec": 0.15, "sfx": "whoosh", "intensity": 0.7} for _ in range(sfx)
        ],
    }


def _board(
    scenes: list[dict[str, object]], width: int = 1080, height: int = 1920
) -> dict[str, object]:
    return {
        "meta": {"title": "test", "seed": 1},
        "format": {"width": width, "height": height, "fps": 30},
        "scenes": scenes,
    }


# ---------------------------------------------------------------------------
# FX: synthesis and WAV I/O
# ---------------------------------------------------------------------------


def test_sfx_pack_is_deterministic_and_writable(tmp_path: Path) -> None:
    import entertainment_fx as fx

    first = tmp_path / "pack_a"
    second = tmp_path / "pack_b"
    manifest_a = fx.render_sfx_pack(first)
    manifest_b = fx.render_sfx_pack(second)
    assert [entry["name"] for entry in manifest_a["sfx"]] == [
        entry["name"] for entry in manifest_b["sfx"]
    ]
    assert len(manifest_a["sfx"]) == 7
    for entry in manifest_a["sfx"]:
        assert (first / entry["file"]).read_bytes() == (
            second / entry["file"]
        ).read_bytes()
        samples, rate = fx.read_wav_mono(first / entry["file"])
        assert rate == fx.RATE
        assert len(samples) == int(entry["duration_sec"] * rate)
        assert fx._peak(samples) <= 1.0 + 1e-6


def test_whoosh_pack_entry_is_stereo_panned(tmp_path: Path) -> None:
    import entertainment_fx as fx

    manifest = fx.render_sfx_pack(tmp_path)
    entry = next(e for e in manifest["sfx"] if e["name"] == "whoosh")
    assert entry["channel"] == "stereo"
    assert entry["peak"] > 0.8
    assert manifest["channel"] == "mixed"
    with wave.open(str(tmp_path / entry["file"]), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getframerate() == fx.RATE
        assert wf.getnframes() == int(entry["duration_sec"] * fx.RATE)
    left, right = fx.whoosh_stereo(0.6)
    assert len(left) == len(right)
    assert fx._peak(left) > 0.0
    assert fx._peak(right) > 0.0


def test_sub_drop_has_strong_upper_harmonics_for_phone_speakers() -> None:
    import entertainment_fx as fx

    samples = fx.sub_drop(0.5)
    fundamental = _goertzel(samples, fx.RATE, 55.0, 0.35)
    second = _goertzel(samples, fx.RATE, 110.0, 0.35)
    third = _goertzel(samples, fx.RATE, 220.0, 0.35)
    # The 110 Hz harmonic must be at least as strong as the 55 Hz fundamental so
    # small speakers still perceive the pitch; 220 Hz adds definition.
    assert second >= fundamental * 1.2
    assert third > fundamental * 0.5


def test_shepard_riser_rises_in_pitch() -> None:
    import entertainment_fx as fx

    samples = fx.shepard_risset(4.0)
    midpoint = len(samples) // 2
    assert _zcr(samples[midpoint:]) > _zcr(samples[:midpoint]) * 1.1


def test_wav_roundtrip_preserves_duration_and_level(tmp_path: Path) -> None:
    import entertainment_fx as fx

    source = fx.synth_procedural("pop")
    path = fx.write_wav_mono(tmp_path / "pop.wav", source)
    loaded, rate = fx.read_wav_mono(path)
    assert rate == fx.RATE
    assert len(loaded) == len(source)
    assert fx.rms(loaded) == pytest.approx(fx.rms(source), abs=1e-4)


# ---------------------------------------------------------------------------
# Edit physics: eye trace and EDL
# ---------------------------------------------------------------------------


def test_eye_trace_clamp_keeps_jumps_under_limit() -> None:
    import entertainment_fx as fx

    shots = [
        fx.Shot(0, 0.0, 3.0, 0.10, 0.50),
        fx.Shot(1, 3.0, 6.0, 0.90, 0.50),
        fx.Shot(2, 6.0, 9.0, 0.10, 0.50),
    ]
    assert all(not jump.ok for jump in fx.eye_trace_jumps(shots, 1920, 1080))
    adjusted, jumps = fx.clamp_eye_trace(shots, 1920, 1080)
    assert all(jump.ok for jump in jumps)
    assert all(jump.distance_pct <= 10.0 + 1e-6 for jump in jumps)
    assert all(
        0.0 <= shot.focal_x <= 1.0 and 0.0 <= shot.focal_y <= 1.0 for shot in adjusted
    )


def test_edl_compiles_j_and_l_cuts() -> None:
    import entertainment_fx as fx

    clips = [
        fx.Clip("a", 0.0, 5.0, 0.0, 5.3),  # L: audio outlasts picture
        fx.Clip("b", 5.0, 4.0, 4.75, 4.25),  # J: audio leads picture
        fx.Clip("c", 9.0, 3.0, None, None),  # picture only
    ]
    edl = fx.compile_edl(clips, fps=30)
    assert edl["summary"] == {"clips": 3, "j_cuts": 1, "l_cuts": 1, "picture_only": 1}
    kinds = [event["cut_type"] for event in edl["events"]]
    assert kinds == ["L", "J", "picture_only"]
    assert edl["events"][0]["audio_out"] > edl["events"][0]["picture_out"]
    assert edl["events"][1]["audio_in"] < edl["events"][1]["picture_in"]


# ---------------------------------------------------------------------------
# ASS captions
# ---------------------------------------------------------------------------


def test_ass_safe_zone_scale_bounce_and_accent() -> None:
    import entertainment_fx as fx

    words = [
        {"word": "supercalifragilistic", "start": 0.0, "end": 1.2},
        {"word": "expialidocious", "start": 1.2, "end": 2.4, "emphasis": True},
        {"word": "the", "start": 2.4, "end": 2.7},
    ]
    safe = (60.0, 220.0, 1020.0, 1240.0)
    ass = fx.build_kinetic_captions(words, safe, font_size=64.0)
    assert "[Events]" in ass
    assert "&H0066D1FF" in ass  # #FFD166 as &HAABBGGRR
    assert "\\fad(60,140)" in ass
    for line in ass.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        pos = re.search(r"\\pos\(([\d.]+),([\d.]+)\)", line)
        assert pos, line
        x, y = float(pos.group(1)), float(pos.group(2))
        assert safe[0] <= x <= safe[2]
        assert safe[1] <= y <= safe[3]
        # Long text must be scaled down, not let the style font run loose.
        scale = float(re.search(r"\\fscx([\d.]+)", line).group(1))
        assert scale <= 100.0 + 1e-9


def test_ass_cli_writes_valid_script(tmp_path: Path) -> None:
    words = [
        {"word": "alpha beta gamma", "start": 0.0, "end": 0.7},
        {"word": "delta epsilon zeta", "start": 0.7, "end": 1.4},
        {"word": "eta theta iota kappa", "start": 1.4, "end": 2.8},
    ]
    words_path = tmp_path / "words.json"
    words_path.write_text(json.dumps(words), encoding="utf-8")
    out = tmp_path / "captions.ass"
    result = _run(
        "entertainment_fx.py",
        "ass",
        "--words",
        str(words_path),
        "--out",
        str(out),
        "--safe-x1",
        "60",
        "--safe-y1",
        "220",
        "--safe-x2",
        "1020",
        "--safe-y2",
        "1240",
    )
    assert result.returncode == 0, result.stderr
    assert out.is_file()
    text = out.read_text(encoding="utf-8")
    assert text.count("\nDialogue: ") == 2
    assert "\\fscx" in text


# ---------------------------------------------------------------------------
# Beat detection
# ---------------------------------------------------------------------------


def test_beat_detection_finds_120_bpm_click_train() -> None:
    import entertainment_fx as fx

    signal = _click_train(10.0, 120)
    beats = fx.detect_beats(signal, fx.RATE)
    assert 18 <= len(beats) <= 22
    assert abs(beats[0]) <= 0.20
    assert abs(beats[-1] - 9.5) <= 0.25


# ---------------------------------------------------------------------------
# Gate exit codes
# ---------------------------------------------------------------------------


def test_gate_exit_codes_ship_revise_block(tmp_path: Path) -> None:
    good = _board(
        [
            _scene("hook", 0.0, 4.0, 20, focal=(0.50, 0.50), sfx=1),
            _scene("mid", 4.0, 4.0, 20, focal=(0.52, 0.48), sfx=1),
            _scene("turn", 8.0, 4.0, 20, focal=(0.48, 0.52), sfx=1),
            _scene("payoff", 12.0, 4.0, 20, focal=(0.50, 0.50), sfx=1),
        ]
    )
    flat = _board(
        [
            _scene("long_a", 0.0, 8.0, 2, sfx=0),
            _scene("long_b", 8.0, 8.0, 2, sfx=0),
        ]
    )
    whip = _board(
        [
            _scene("a", 0.0, 4.0, 20, focal=(0.10, 0.50), sfx=0),
            _scene("b", 4.0, 4.0, 20, focal=(0.90, 0.50), sfx=0),
            _scene("c", 8.0, 4.0, 20, focal=(0.10, 0.50), sfx=0),
        ],
        width=1920,
        height=1080,
    )

    good_path = tmp_path / "good.json"
    good_path.write_text(json.dumps(good), encoding="utf-8")
    flat_path = tmp_path / "flat.json"
    flat_path.write_text(json.dumps(flat), encoding="utf-8")
    whip_path = tmp_path / "whip.json"
    whip_path.write_text(json.dumps(whip), encoding="utf-8")

    good_run = _run("entertainment_gate.py", "--storyboard", str(good_path))
    flat_run = _run("entertainment_gate.py", "--storyboard", str(flat_path))
    whip_run = _run("entertainment_gate.py", "--storyboard", str(whip_path))

    assert good_run.returncode == 0, good_run.stdout + good_run.stderr
    assert "SHIP" in good_run.stdout
    assert flat_run.returncode == 2, flat_run.stdout + flat_run.stderr
    assert "REVISE" in flat_run.stdout
    assert whip_run.returncode == 1, whip_run.stdout + whip_run.stderr
    assert "BLOCK" in whip_run.stdout


def test_gate_json_report_is_serializable(tmp_path: Path) -> None:
    import entertainment_gate as gate

    board = _board([_scene("a", 0.0, 4.0, 12), _scene("b", 4.0, 4.0, 12)])
    result = gate.evaluate_storyboard(board, min_score=92.0)
    payload = gate.result_to_json(
        result, spark=gate.sparkline([point.tension for point in result.curve])
    )
    encoded = json.dumps(payload)
    assert json.loads(encoded)["exit_code"] == result.exit_code
    assert len(payload["beats"]) == 2
    assert payload["sparkline"]


# ---------------------------------------------------------------------------
# Director end-to-end
# ---------------------------------------------------------------------------


def test_director_builds_schema_valid_blueprint(tmp_path: Path) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    out = tmp_path / "blueprint"
    result = _run(
        "entertainment_director.py",
        "why octopuses change color",
        "--out",
        str(out),
        "--seconds",
        "20",
        "--json",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    summary = json.loads(result.stdout)
    assert summary["status"] == "ship"
    assert summary["exit_code"] == 0

    script = json.loads((out / "script.json").read_text(encoding="utf-8"))
    storyboard = json.loads((out / "storyboard.json").read_text(encoding="utf-8"))
    edl = json.loads((out / "timeline_edl.json").read_text(encoding="utf-8"))
    gate_report = json.loads((out / "gate_report.json").read_text(encoding="utf-8"))

    script_schema = json.loads(
        (ROOT / "schemas/script.schema.json").read_text(encoding="utf-8")
    )
    storyboard_schema = json.loads(
        (ROOT / "schemas/storyboard.schema.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(script, script_schema)
    jsonschema.validate(storyboard, storyboard_schema)

    assert (out / "captions.ass").is_file()
    assert (out / "production_treatment.md").is_file()
    assert edl["summary"]["clips"] == len(storyboard["scenes"])
    assert gate_report["exit_code"] == 0
    assert gate_report["score"] >= 92.0


def test_director_sfx_pack_maps_wavs(tmp_path: Path) -> None:
    out = tmp_path / "blueprint_sfx"
    result = _run(
        "entertainment_director.py",
        "why octopuses change color",
        "--out",
        str(out),
        "--seconds",
        "12",
        "--sfx",
        "--json",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (out / "sfx" / "manifest.json").is_file()
    storyboard = json.loads((out / "storyboard.json").read_text(encoding="utf-8"))
    assert storyboard["audio"]["allow_synth_sfx"] is True
    wavs = [
        event["wav"]
        for scene in storyboard["scenes"]
        for event in scene["sfx_events"]
        if event.get("wav")
    ]
    assert wavs
    for wav in wavs:
        assert (out / wav).is_file()


def test_director_rejects_bad_runtime(tmp_path: Path) -> None:
    result = _run(
        "entertainment_director.py",
        "too short",
        "--out",
        str(tmp_path / "bad"),
        "--seconds",
        "1",
    )
    assert result.returncode == 2
    assert "seconds must be between 5 and 600" in result.stderr


# ---------------------------------------------------------------------------
# Hygiene
# ---------------------------------------------------------------------------


def test_new_modules_are_stdlib_only_and_have_no_shell_true() -> None:
    forbidden_imports = {"subprocess", "numpy", "scipy", "PIL"}
    for path in NEW_MODULES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden_imports, (
                        f"{path.name}: forbidden import {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] not in forbidden_imports, (
                    f"{path.name}: forbidden import from {node.module}"
                )
            elif isinstance(node, ast.Call):
                for keyword in node.keywords:
                    if keyword.arg == "shell":
                        assert not (
                            isinstance(keyword.value, ast.Constant)
                            and keyword.value.value is True
                        ), f"{path.name}:{node.lineno}: shell=True"
