"""v3.3 compatibility regression suite (adapted from the studio blueprint).

Runs offline, zero network, zero FFmpeg binary. Covers the prompt-to-blueprint
director, the six-dimension gate, the motion/cadence/onset helpers, and the
pure-stdlib seven-file SFX pack.
"""

from __future__ import annotations

import ast
import json
import math
import subprocess
import sys
import wave
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import entertainment_director as director
import entertainment_fx as fx
import entertainment_gate as gate


# ---------------------------------------------------------------------------
# 1. End-to-End Prompt -> Director -> Gate SHIP Verification
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("prompt", "preset", "expected_archetype"),
    [
        ("why airplanes don't fly in straight lines", "shorts_9x16", "tactical_essay"),
        ("how git rebase actually works", "youtube_16x9", "tech_roast"),
        ("the bizarre 1904 olympic marathon mystery", "shorts_9x16", "noir_mystery"),
        ("funny cat morning routine", "square_1x1", "absurdist_comedy"),
        ("what happens inside a black hole", "youtube_16x9", "poetic_cosmos"),
    ],
)
def test_director_compiles_ship_ready_blueprint(
    tmp_path: Path, prompt: str, preset: str, expected_archetype: str
) -> None:
    blueprint = director.compile_blueprint(prompt, preset=preset)
    assert blueprint["meta"]["archetype_key"] == expected_archetype
    written = director.write_production_bundle(blueprint, tmp_path, with_sfx=False)

    assert written["script"].exists()
    assert written["storyboard"].exists()
    assert written["edl"].exists()
    assert written["captions"].exists()
    assert "[Events]" in written["captions"].read_text(encoding="utf-8")
    assert written["gate_report"].exists()
    persisted = json.loads(written["gate_report"].read_text(encoding="utf-8"))
    assert persisted["verdict"] == "SHIP"
    assert persisted["exit_code"] == 0

    report = gate.evaluate(
        script_path=written["script"],
        storyboard_path=written["storyboard"],
        video_path=None,
        preset=preset,
    )
    assert report.exit_code == 0, (
        f"Expected SHIP (0), got {report.verdict}: {report.findings}"
    )
    assert report.verdict == "SHIP"
    assert report.score >= 90.0
    assert report.metrics["cadence_motion"]["tension_sparkline"]
    assert report.metrics["visual_proof"]["max_eye_trace_jump_diag"] <= 0.10


# ---------------------------------------------------------------------------
# 2. Entertainment Gate P0 Hard-Blocks, Eye-Trace & Tension Flatline Checks
# ---------------------------------------------------------------------------
def test_gate_blocks_slop_script_with_p0_findings(tmp_path: Path) -> None:
    slop_script = {
        "scenes": [
            {
                "id": "s1",
                "duration_s": 9.5,
                "transition_logic": "hook",
                "spoken_text": "Hey guys! Welcome back! In this video we will talk about batteries.",
                "visual_elements": ["text"],
                "focal_point": [0.15, 0.20],
                "caption_box": {"x": 0, "y": 1750, "w": 1080, "h": 200},
            },
            {
                "id": "s2",
                "duration_s": 8.0,
                "transition_logic": "and_then",
                "spoken_text": "First, batteries store electrons. Next, they release them.",
                "visual_elements": ["bullets"],
                "focal_point": [0.85, 0.80],
            },
            {
                "id": "s3",
                "duration_s": 6.0,
                "transition_logic": "outro",
                "spoken_text": "In conclusion, thanks for watching and don't forget to subscribe!",
                "visual_elements": ["card"],
                "focal_point": [0.20, 0.20],
            },
        ]
    }
    path = tmp_path / "slop.json"
    path.write_text(json.dumps(slop_script), encoding="utf-8")

    report = gate.evaluate(
        script_path=path, storyboard_path=path, video_path=None, preset="shorts_9x16"
    )
    codes = {finding.code for finding in report.findings}
    assert report.exit_code == 1
    assert report.verdict == "BLOCKED"
    assert "HOOK_BANNED_GREETING" in codes
    assert "BANNED_OUTRO_CLICHE" in codes
    assert "SAFE_ZONE_BREACH" in codes
    assert "STATIC_HOLD_BREACH" in codes
    assert "EYE_TRACE_WHIPLASH" in codes


def test_gate_detects_monotone_tension_flatline(tmp_path: Path) -> None:
    flat_scenes = [
        {
            "id": f"s{i}",
            "duration_s": 3.0,
            "transition_logic": "next",
            "spoken_text": f"Here is neutral statement number {i}.",
            "visual_elements": ["dataviz_bar"],
            "sfx_cues": ["pop_ui"],
        }
        for i in range(1, 6)
    ]
    path = tmp_path / "flat.json"
    path.write_text(
        json.dumps({"visual_anchor": "Bar chart", "scenes": flat_scenes}),
        encoding="utf-8",
    )
    report = gate.evaluate(
        script_path=path, storyboard_path=path, video_path=None, preset="shorts_9x16"
    )
    codes = {finding.code for finding in report.findings}
    assert "TENSION_FLATLINE" in codes
    assert report.metrics["cadence_motion"]["flatline_runs"] >= 1


# ---------------------------------------------------------------------------
# 3. Motion Physics, Eye-Trace, Kokoro Cadence & Optical Filtergraphs
# ---------------------------------------------------------------------------
def test_motion_physics_and_determinism() -> None:
    # Log zoom is strictly monotonic and matches exact endpoints
    assert fx.log_zoom(1.0, 2.0, 0.0) == pytest.approx(1.0)
    assert fx.log_zoom(1.0, 2.0, 1.0) == pytest.approx(2.0)
    mid = fx.log_zoom(1.0, 2.0, 0.25)
    assert 1.5 < mid < 2.0  # expo_out arrives fast!

    # Spring overshoots > 1.0 then settles near 1.0
    peak_spring = max(fx.spring_overshoot(index / 100.0) for index in range(1, 40))
    assert peak_spring > 1.02
    assert fx.spring_overshoot(0.60) == pytest.approx(1.0, abs=0.02)

    # Boil offset is bit-exact deterministic and holds for 3 frames
    assert fx.boil_offset(0, hold_frames=3) == fx.boil_offset(2, hold_frames=3)
    assert fx.boil_offset(0, hold_frames=3) != fx.boil_offset(3, hold_frames=3)

    # Eye-trace solver clamps extreme jump within limit
    clamped = fx.solve_eye_trace_anchor((0.50, 0.50), (0.95, 0.95), max_jump_norm=0.09)
    assert fx.eye_trace_distance_norm((0.50, 0.50), clamped) <= 0.0905


def test_kokoro_chunker_and_carrier_phrase() -> None:
    short_punch = "Big mistake."
    chunks = fx.chunk_for_kokoro(short_punch)
    assert len(chunks) == 1
    assert chunks[0]["needs_carrier"] is True

    wrapped = fx.wrap_carrier_punchline(short_punch)
    assert wrapped["target_words"] == ["big", "mistake"]
    assert len(str(wrapped["carrier_text"]).split()) >= 14


def test_cli_kokoro_commands() -> None:
    script = SCRIPTS_DIR / "entertainment_fx.py"
    chunk = subprocess.run(
        [sys.executable, str(script), "chunk-kokoro", "Big mistake."],
        capture_output=True,
        text=True,
        check=True,
        shell=False,
        stdin=subprocess.DEVNULL,
    )
    chunk_data = json.loads(chunk.stdout)
    assert chunk_data["chunks"][0]["needs_carrier"] is True

    wrapped = subprocess.run(
        [sys.executable, str(script), "wrap-punchline", "Big mistake."],
        capture_output=True,
        text=True,
        check=True,
        shell=False,
        stdin=subprocess.DEVNULL,
    )
    assert json.loads(wrapped.stdout)["target_words"] == ["big", "mistake"]


def test_optical_and_audio_filtergraphs_obey_studio_laws() -> None:
    halation = fx.build_halation_filter()
    # YUV eq/vignette BEFORE gbrp blend, returning to yuv420p
    assert halation.index("vignette") < halation.index("format=gbrp")
    assert "format=yuv420p" in halation

    mix = fx.build_dramatic_audio_mix_filter(
        voice_mean_db=-20.0,
        lowpass_windows=[(4.0, 8.0)],
        vacuum_windows=[(9.8, 10.02)],
        sfx_delays_ms=[1200, 4100],
    )
    assert "asplit=2[sc][vox]" in mix
    assert "release=700" in mix
    assert "normalize=0" in mix
    assert "lowpass=f=450" in mix
    assert "volume=0:enable='between(t,9.800,10.020)'" in mix


# ---------------------------------------------------------------------------
# 4. Pure-Stdlib WAV Synthesizer & Beat-Detection Round-Trip
# ---------------------------------------------------------------------------
def test_stdlib_sfx_pack_and_beat_detection_roundtrip(tmp_path: Path) -> None:
    sfx_dir = tmp_path / "sfx"
    generated = fx.synthesize_sfx_pack_stdlib(sfx_dir)
    names = {path.name for path in generated}
    assert {
        "sub_drop.wav",
        "shepard_riser.wav",
        "whoosh_whip.wav",
        "pop_ui.wav",
        "chime_payoff.wav",
        "tick_type.wav",
        "record_stop.wav",
    } <= names

    for wav_path in generated:
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getnchannels() == 2
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 48000
            assert wf.getnframes() > 500

    # Synthesize a deterministic 120 BPM (0.50s period) kick track and verify beat detector!
    sample_rate = 16000
    duration_s = 4.0
    n = int(sample_rate * duration_s)
    track = [
        0.02 * math.sin(2.0 * math.pi * 220.0 * index / sample_rate)
        for index in range(n)
    ]
    beat_times = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]
    for beat_time in beat_times:
        start = int(beat_time * sample_rate)
        for offset in range(int(0.08 * sample_rate)):
            if start + offset < n:
                t = offset / sample_rate
                track[start + offset] += (
                    0.85 * math.sin(2.0 * math.pi * 90.0 * t) * math.exp(-35.0 * t)
                )

    kick_wav = fx.write_stereo_wav_16bit(
        tmp_path / "kick_120bpm.wav", track, track, sample_rate=sample_rate
    )
    onsets = fx.detect_bgm_onsets(kick_wav, sensitivity=1.35)
    assert len(onsets) >= 5
    snapped = fx.snap_cuts_to_beats(
        [1.06, 2.05], onsets, max_shift_s=0.12, lead_frames=1, fps=30.0
    )
    assert abs(snapped[0] - (1.0 - 1 / 30.0)) < 0.05


# ---------------------------------------------------------------------------
# 5. Subprocess Hygiene Contract (matches tests/test_subprocess_hygiene.py)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "script_name",
    [
        "entertainment_gate.py",
        "entertainment_fx.py",
        "entertainment_director.py",
        "entertainment_v33_gate.py",
        "entertainment_v33_director.py",
    ],
)
def test_no_shell_true_in_entertainment_modules(script_name: str) -> None:
    source = (SCRIPTS_DIR / script_name).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=script_name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if (
                    keyword.arg == "shell"
                    and isinstance(keyword.value, ast.Constant)
                    and keyword.value.value is True
                ):
                    pytest.fail(
                        f"Forbidden shell=True found in {script_name} line {node.lineno}"
                    )
