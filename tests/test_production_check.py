"""Tests for production_check — the production-protocol gate."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import production_check as pc


def _board(scene_images: int = 2) -> dict:
    """A two-scene board: one long narrated scene + a short hook."""
    words = [
        {"word": f"w{i}", "start": i * 0.3, "end": i * 0.3 + 0.25} for i in range(20)
    ]
    elements = [{"type": "background", "color": "#050811"}]
    for i in range(scene_images):
        elements.append(
            {
                "type": "image",
                "src": f"assets/plate_{i}.jpg",
                "start_sec": round(i * 4.0, 3),
                "fade_in_sec": 0.45,
            }
        )
    elements.append({"type": "kinetic_captions"})
    return {
        "scenes": [
            {
                "scene_id": "long_scene",
                "duration_sec": 9.0,
                "words": words,
                "elements": elements,
            },
            {
                "scene_id": "hook",
                "duration_sec": 2.0,
                "words": words[:4],
                "elements": [
                    {"type": "image", "src": "assets/plate_0.jpg", "start_sec": 0.0}
                ],
            },
        ]
    }


def _make_project(tmp_path: Path, *, images: int = 2, with_qc: bool = True) -> Path:
    (tmp_path / "board.synced.json").write_text(json.dumps(_board(images)))
    (tmp_path / "preflight.json").write_text(json.dumps({"ok": True}))
    (tmp_path / "relevance.json").write_text(json.dumps({"ok": True}))
    if with_qc:
        (tmp_path / "qc_report.json").write_text(json.dumps({"ok": True}))
    (tmp_path / "CREDITS.md").write_text("# Credits\nplate_0 — CC BY\n")
    (tmp_path / "contact_sheet.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    (tmp_path / "final.mp4").write_bytes(b"\0" * 150_000)
    return tmp_path


def test_minimal_project_passes(tmp_path: Path) -> None:
    result = pc.check_project(_make_project(tmp_path))
    assert result["ok"] is True, [c for c in result["checks"] if not c["ok"]]
    names = [c["check"] for c in result["checks"]]
    assert names == [
        "preflight",
        "relevance",
        "qc",
        "beat_sync",
        "delivery",
        "review",
        "credits",
    ]


def test_long_scene_with_single_plate_fails(tmp_path: Path) -> None:
    result = pc.check_project(_make_project(tmp_path, images=1))
    beat = next(c for c in result["checks"] if c["check"] == "beat_sync")
    assert beat["ok"] is False
    assert "long_scene" in beat["detail"]


def test_missing_qc_fails(tmp_path: Path) -> None:
    result = pc.check_project(_make_project(tmp_path, with_qc=False))
    qc = next(c for c in result["checks"] if c["check"] == "qc")
    assert qc["ok"] is False
    assert result["ok"] is False


def test_qc_report_not_ok_fails(tmp_path: Path) -> None:
    proj = _make_project(tmp_path)
    (proj / "qc_report.json").write_text(json.dumps({"ok": False}))
    result = pc.check_project(proj)
    assert result["ok"] is False


def test_min_formats_requires_multiple_exports(tmp_path: Path) -> None:
    proj = _make_project(tmp_path)
    assert pc.check_project(proj, min_formats=2)["ok"] is False
    (proj / "final_16x9.mp4").write_bytes(b"\0" * 150_000)
    result = pc.check_project(proj, min_formats=2)
    delivery = next(c for c in result["checks"] if c["check"] == "delivery")
    assert delivery["ok"] is True


def test_missing_contact_sheet_fails(tmp_path: Path) -> None:
    proj = _make_project(tmp_path)
    (proj / "contact_sheet.jpg").unlink()
    review = next(c for c in pc.check_project(proj)["checks"] if c["check"] == "review")
    assert review["ok"] is False


def test_cli_exit_codes(tmp_path: Path) -> None:
    proj = _make_project(tmp_path)
    out = tmp_path / "report.json"
    assert pc.main(["--project", str(proj), "--json", str(out)]) == 0
    assert json.loads(out.read_text())["ok"] is True

    (proj / "qc_report.json").unlink()
    assert pc.main(["--project", str(proj)]) == 3


def test_short_only_plated_board_passes_beat_sync(tmp_path: Path) -> None:
    proj = _make_project(tmp_path)
    short_board = {
        "scenes": [
            {
                "scene_id": "s1",
                "duration_sec": 3.5,
                "words": [{"word": "hi", "start": 0.0, "end": 0.5}],
                "elements": [
                    {"type": "image", "src": "assets/plate_0.jpg", "start_sec": 0.0}
                ],
            }
        ]
    }
    (proj / "board.synced.json").write_text(json.dumps(short_board))
    result = pc.check_project(proj)
    beat = next(c for c in result["checks"] if c["check"] == "beat_sync")
    assert beat["ok"] is True


def test_null_elements_and_dangling_mp4_symlink_do_not_crash(tmp_path: Path) -> None:
    proj = _make_project(tmp_path)
    bad_board = {
        "scenes": [
            {
                "scene_id": "s1",
                "duration_sec": 9.0,
                "words": [
                    {"word": f"w{i}", "start": i * 0.2, "end": i * 0.2 + 0.1}
                    for i in range(15)
                ],
                "elements": None,
            }
        ]
    }
    (proj / "board.synced.json").write_text(json.dumps(bad_board))
    (proj / "dangling.mp4").symlink_to(tmp_path / "does_not_exist.mp4")
    result = pc.check_project(proj)
    beat = next(c for c in result["checks"] if c["check"] == "beat_sync")
    assert beat["ok"] is False


def test_credits_qc_md_is_accepted_and_json_out_creates_parent_dirs(
    tmp_path: Path,
) -> None:
    proj = _make_project(tmp_path)
    (proj / "CREDITS.md").unlink()
    (proj / "CREDITS_QC.md").write_text("plate_0.jpg — CC BY\n")
    out = tmp_path / "nested" / "dir" / "report.json"
    assert pc.main(["--project", str(proj), "--json", str(out)]) == 0
    assert out.is_file()


def test_review_sheet_ignores_scripts_and_empty_images(tmp_path: Path) -> None:
    proj = _make_project(tmp_path)
    (proj / "contact_sheet.jpg").unlink()
    (proj / "make_contact_sheet.py").write_text("# helper\n", encoding="utf-8")
    review = next(c for c in pc.check_project(proj)["checks"] if c["check"] == "review")
    assert review["ok"] is False

    (proj / "contact_sheet.png").write_bytes(b"")
    review = next(c for c in pc.check_project(proj)["checks"] if c["check"] == "review")
    assert review["ok"] is False


def test_find_board_prefers_canonical_synced_over_backup(tmp_path: Path) -> None:
    proj = _make_project(tmp_path)
    (proj / "board.synced.json").unlink()
    (proj / "storyboard.synced.json").write_text(json.dumps(_board(2)))
    (proj / "storyboard.synced.pre.json").write_text(json.dumps(_board(1)))
    assert pc._find_board(proj) == proj / "storyboard.synced.json"
    beat = next(
        c for c in pc.check_project(proj)["checks"] if c["check"] == "beat_sync"
    )
    assert beat["ok"] is True
