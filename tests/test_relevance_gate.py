"""Offline tests for the plate-relevance gate.

Pins the failure this gate exists to catch: a board can pass preflight with
every scene carrying an image while showing plates fetched for an entirely
different beat (round-robin filler).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import pipeline_preflight as pf
import relevance_gate as rg


def _scene(sid: str, query: str, src: str) -> dict[str, Any]:
    return {
        "scene_id": sid,
        "archetype": "doc_essay",
        "duration_sec": 5.0,
        "narration": f"Story about {query}.",
        "visual": {"kind": "photo", "query": query},
        "elements": [{"type": "image", "src": f"assets/{src}"}],
    }


def _manifest() -> dict[str, Any]:
    return {
        "assets": [
            {
                "file": "01_rockstar_games.jpg",
                "title": "Rockstar Games office",
                "query": "Rockstar Games",
            },
            {
                "file": "02_witcher_four.jpg",
                "title": "The Witcher 4 announcement",
                "query": "The Witcher 4",
            },
        ]
    }


def test_relevant_plate_passes() -> None:
    board = {"scenes": [_scene("hook", "Rockstar Games", "01_rockstar_games.jpg")]}
    report = rg.audit(board, _manifest())
    assert report["ok"], report["issues"]
    assert report["scenes"][0]["worst_overlap"] >= rg.DEFAULT_MIN_OVERLAP


def test_off_topic_round_robin_plate_fails() -> None:
    # The exact bug: a Witcher beat wired with a Rockstar plate.
    board = {
        "scenes": [
            _scene("witcher", "The Witcher 4", "01_rockstar_games.jpg"),
        ]
    }
    report = rg.audit(board, _manifest())
    assert not report["ok"]
    assert report["issues"][0]["reason"] == "off_topic_plate"


def test_untracked_plate_fails_even_if_title_looks_relevant() -> None:
    board = {"scenes": [_scene(" witcher", "The Witcher 4", "mystery.jpg")]}
    report = rg.audit(board, _manifest())
    assert not report["ok"]
    assert report["issues"][0]["reason"] == "untracked_plate"


def test_reuse_reported_but_not_fatal() -> None:
    board = {
        "scenes": [
            _scene("a", "Rockstar Games", "01_rockstar_games.jpg"),
            _scene("b", "Rockstar Games", "01_rockstar_games.jpg"),
        ]
    }
    report = rg.audit(board, _manifest())
    assert report["ok"]
    assert report["reused_plates"][0]["scenes"] == 2


def test_fallback_to_narration_when_no_explicit_query() -> None:
    scene = _scene("a", "Rockstar Games", "01_rockstar_games.jpg")
    scene["visual"] = {"kind": "photo"}
    report = rg.audit({"scenes": [scene]}, _manifest())
    assert report["ok"], report["issues"]


def test_preflight_gate_is_optional_but_enforced_with_manifest() -> None:
    intake = pf.build_intake(60, "poetic", "youtube_long", "Test")
    brief = {
        "facts": [
            {"claim_id": f"claim-{i}", "source": "https://example.org"}
            for i in range(3)
        ]
    }
    board = {
        "meta": {"title": "Test"},
        "format": intake["format"],
        "style": {"preset": intake["style_preset"]},
        "platform": {"preset": intake["platform_preset"]},
        "scenes": [_scene("witcher", "The Witcher 4", "01_rockstar_games.jpg")],
    }
    without = pf.check_board(board, intake, brief)
    assert not any(c["check"] == "plate_relevance" for c in without["checks"])
    with_manifest = pf.check_board(board, intake, brief, _manifest())
    check = next(c for c in with_manifest["checks"] if c["check"] == "plate_relevance")
    assert check["ok"] is False


def test_malformed_visual_field_does_not_crash_and_subdir_disambiguates() -> None:
    manifest = {
        "assets": [
            {
                "file": "a/plate.jpg",
                "title": "Rockstar Games",
                "query": "Rockstar Games",
            },
            {
                "file": "b/plate.jpg",
                "title": "The Witcher 4",
                "query": "The Witcher 4",
            },
        ]
    }
    board = {
        "scenes": [
            {
                "scene_id": "s1",
                "narration": "The Witcher 4",
                "visual": "photo",
                "elements": [{"type": "image", "src": "assets/b/plate.jpg"}],
            }
        ]
    }
    rep = rg.audit(board, manifest)
    assert rep["ok"] is True

    board_bad = {
        "scenes": [
            {
                "scene_id": "s1",
                "narration": "Unrelated topic",
                "visual": "photo",
                "elements": [{"type": "image", "src": "assets/a/plate.jpg"}],
            }
        ]
    }
    rep_bad = rg.audit(board_bad, manifest)
    assert rep_bad["ok"] is False
    assert rep_bad["issues"][0]["reason"] == "off_topic_plate"


def test_cli_rejects_non_object_json(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("[]", encoding="utf-8")
    m = tmp_path / "manifest.json"
    m.write_text("{}", encoding="utf-8")
    assert rg.main(["--board", str(bad), "--manifest", str(m)]) == 2
