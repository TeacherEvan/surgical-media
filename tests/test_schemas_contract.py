"""Schema-contract tests: runtime validator vs JSON Schema must agree.

The hand-rolled validator in storyboard.py exists for hard-fail-fast runtime
errors; schemas/*.schema.json is the normative contract. These tests pin the
two together so they cannot silently drift. jsonschema is optional (the CI
gate uses check-jsonschema); parity assertions skip cleanly without it.
"""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import storyboard

EXAMPLE = REPO / "examples" / "tri_archetype_storyboard.json"
SCHEMA = REPO / "schemas" / "storyboard.schema.json"


def _example():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def _validator():
    jsonschema = pytest.importorskip("jsonschema")
    return jsonschema.Draft202012Validator(
        json.loads(SCHEMA.read_text(encoding="utf-8"))
    )


def test_runtime_validator_accepts_example():
    assert storyboard.validate_storyboard(_example()) == []


def test_example_passes_json_schema():
    pytest.importorskip("jsonschema")
    errors = list(_validator().iter_errors(_example()))
    assert errors == []


@pytest.mark.parametrize(
    "board_path",
    sorted((REPO / "examples").glob("*.json"))
    + sorted((REPO / "projects").glob("*/storyboard.json")),
    ids=lambda p: str(p.relative_to(REPO)),
)
def test_all_boards_and_projects_pass_schema_and_runtime(board_path: Path) -> None:
    data = json.loads(board_path.read_text(encoding="utf-8"))
    assert storyboard.validate_storyboard(data) == []
    pytest.importorskip("jsonschema")
    assert list(_validator().iter_errors(data)) == []


def test_runtime_validator_rejects_duplicate_scene_id() -> None:
    data = _example()
    data["scenes"][1]["scene_id"] = data["scenes"][0]["scene_id"]
    errors = storyboard.validate_storyboard(data)
    assert any("duplicate scene_id" in e for e in errors)


MUTATIONS = {
    # (label, mutate(data)) — both validators must reject every one of these
    "scene missing scene_id": lambda d: d["scenes"][0].pop("scene_id"),
    "bad archetype enum": lambda d: d["scenes"][0].update(
        archetype="not_a_real_archetype"
    ),
    "negative duration": lambda d: d["scenes"][0].update(duration_sec=-1.0),
    "bad fps enum": lambda d: d["format"].update(fps=23),
    "elements removed": lambda d: d["scenes"][0].pop("elements"),
    "width out of bounds": lambda d: d["format"].update(width=9999),
    "scene_id traversal": lambda d: d["scenes"][0].update(scene_id="../../pwn"),
    "bad fade_color": lambda d: d["scenes"][0].update(fade_color="not-a-color"),
    "bad transition": lambda d: d["scenes"][0].update(transition="wipe"),
    "bad pad_style": lambda d: d.setdefault("audio", {}).update(pad_style="kazoo"),
    "bad music_level": lambda d: d.setdefault("audio", {}).update(music_level=1.5),
    "bad allow_synth_sfx": lambda d: d.setdefault("audio", {}).update(
        allow_synth_sfx="yes"
    ),
    "unknown audio key": lambda d: d.setdefault("audio", {}).update(bogus=1),
    "orbit missing radius": lambda d: d["scenes"][0].update(camera={"mode": "orbit"}),
    "bad visual kind": lambda d: d["scenes"][0].update(visual={"kind": "hologram"}),
    "bad visual fit": lambda d: d["scenes"][0].update(visual={"fit": "stretch"}),
    "unknown visual key": lambda d: d["scenes"][0].update(visual={"bogus": 1}),
    "visual not object": lambda d: d["scenes"][0].update(visual="photo"),
    "bad visual_intent": lambda d: d["meta"].update(visual_intent="slop"),
    "bad fade_in_sec": lambda d: d["scenes"][0].update(fade_in_sec=-0.5),
    "bad fade_out_sec": lambda d: d["scenes"][0].update(fade_out_sec=5.0),
    "bad sfx intensity too high": lambda d: d["scenes"][0]["sfx_events"].append(
        {"t_sec": 0.5, "sfx": "pop", "intensity": 1.5}
    ),
    "bad sfx intensity too low": lambda d: d["scenes"][0]["sfx_events"].append(
        {"t_sec": 0.5, "sfx": "pop", "intensity": 0.0}
    ),
    "bool word start": lambda d: d["scenes"][0].update(
        words=[{"word": "hi", "start": True, "end": 1.5}]
    ),
    "negative word start": lambda d: d["scenes"][0].update(
        words=[{"word": "hi", "start": -0.2, "end": 0.5}]
    ),
}


@pytest.mark.parametrize("label", sorted(MUTATIONS))
def test_runtime_validator_rejects_mutation(label):
    data = _example()
    MUTATIONS[label](data)
    assert storyboard.validate_storyboard(data) != []


@pytest.mark.parametrize("label", sorted(MUTATIONS))
def test_schema_and_runtime_validator_agree(label):
    pytest.importorskip("jsonschema")
    data = _example()
    MUTATIONS[label](data)
    schema_rejects = bool(list(_validator().iter_errors(data)))
    runtime_rejects = bool(storyboard.validate_storyboard(data))
    assert schema_rejects == runtime_rejects, (
        f"validators disagree on mutation {label!r}: "
        f"schema_rejects={schema_rejects} runtime_rejects={runtime_rejects}"
    )


def test_room_tone_music_wav_and_thud_pass_both_validators():
    data = _example()
    data["audio"] = {
        "pad": True,
        "pad_style": "room_tone",
        "pad_level": 0.035,
        "music_wav": "assets/bg.wav",
        "music_level": 0.14,
        "allow_synth_sfx": False,
        "allow_synth_pad": False,
        "duck_depth": 0.72,
        "sample_rate": 48000,
    }
    data["scenes"][0]["sfx_events"].append(
        {"t_sec": 0.5, "sfx": "thud", "wav": "assets/hit.wav", "intensity": 0.7}
    )
    assert storyboard.validate_storyboard(data) == []
    pytest.importorskip("jsonschema")
    assert list(_validator().iter_errors(data)) == []


def test_valid_visual_and_visual_intent_pass_both_validators():
    data = _example()
    data["meta"]["visual_intent"] = "procedural_showcase"
    data["scenes"][0]["visual"] = {
        "kind": "photo",
        "image": "assets/plate.jpg",
        "query": "emperor penguin",
        "fit": "backdrop_blur",
        "note": "hero plate",
        "attribution": "A — Plate · CC BY 4.0 · https://example.org",
    }
    assert storyboard.validate_storyboard(data) == []
    pytest.importorskip("jsonschema")
    assert list(_validator().iter_errors(data)) == []


def test_script_schema_accepts_visual_art_direction():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(
        (REPO / "schemas" / "script.schema.json").read_text(encoding="utf-8")
    )
    validator = jsonschema.Draft202012Validator(schema)
    script = {
        "title": "penguin",
        "subject": "emperor penguin",
        "scenes": [
            {
                "scene_id": "s1",
                "narration": "The emperor penguin endures.",
                "visual": {"kind": "photo", "query": "emperor penguin"},
            },
            {
                "scene_id": "s2",
                "narration": "An abstract beat.",
                "visual": {"kind": "procedural"},
            },
        ],
    }
    assert list(validator.iter_errors(script)) == []
    script["scenes"][0]["visual"]["kind"] = "hologram"
    assert list(validator.iter_errors(script))


def test_script_schema_accepts_kokoro_and_scene_voices():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(
        (REPO / "schemas" / "script.schema.json").read_text(encoding="utf-8")
    )
    validator = jsonschema.Draft202012Validator(schema)
    script = {
        "title": "voice test",
        "kokoro_voice": "af_heart",
        "scenes": [
            {
                "scene_id": "s1",
                "narration": "Line one.",
                "voice": "en-US-AriaNeural",
                "kokoro_voice": "af_bella",
            }
        ],
    }
    assert list(validator.iter_errors(script)) == []
