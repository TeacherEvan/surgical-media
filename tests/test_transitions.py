"""Scene transitions — blend helpers used by render_engine for scene-in effects."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import render_engine as re_engine


def _solid(
    color: tuple[int, int, int], size: tuple[int, int] = (40, 24)
) -> Image.Image:
    return Image.new("RGB", size, color)


RED = (200, 30, 30)
BLUE = (30, 30, 200)


def test_dissolve_endpoints_and_midpoint() -> None:
    prev, cur = _solid(RED), _solid(BLUE)
    assert (
        re_engine._blend_transition(prev, cur, 0.0, "dissolve").getpixel((5, 5)) == RED
    )
    assert (
        re_engine._blend_transition(prev, cur, 1.0, "dissolve").getpixel((5, 5)) == BLUE
    )
    mid = re_engine._blend_transition(prev, cur, 0.5, "dissolve").getpixel((5, 5))
    assert 30 < mid[0] < 200 and 30 < mid[2] < 200


def test_unknown_mode_falls_back_to_dissolve() -> None:
    prev, cur = _solid(RED), _solid(BLUE)
    out = re_engine._blend_transition(prev, cur, 0.5, "bogus_mode")
    assert out.getpixel((5, 5)) == re_engine._blend_transition(
        prev, cur, 0.5, "dissolve"
    ).getpixel((5, 5))


def test_slide_left_pushes_the_new_scene_in_from_the_right() -> None:
    prev, cur = _solid(RED), _solid(BLUE)
    out = re_engine._blend_transition(prev, cur, 0.5, "slide_left")
    w, h = out.size
    assert out.getpixel((5, h // 2)) == RED  # old scene slides out to the left
    assert out.getpixel((w - 5, h // 2)) == BLUE  # the new scene enters from the right


def test_slide_up_pushes_the_new_scene_in_from_the_bottom() -> None:
    prev, cur = _solid(RED), _solid(BLUE)
    out = re_engine._blend_transition(prev, cur, 0.5, "slide_up")
    w, h = out.size
    assert out.getpixel((w // 2, 5)) == RED  # old scene slides out at the top
    assert out.getpixel((w // 2, h - 5)) == BLUE  # the new scene enters from below


def test_flash_goes_through_white() -> None:
    prev, cur = _solid(RED), _solid(BLUE)
    assert re_engine._blend_transition(prev, cur, 0.0, "flash").getpixel((5, 5)) == RED
    assert re_engine._blend_transition(prev, cur, 0.35, "flash").getpixel((5, 5)) == (
        255,
        255,
        255,
    )
    assert re_engine._blend_transition(prev, cur, 1.0, "flash").getpixel((5, 5)) == BLUE


def test_dip_black_goes_through_black() -> None:
    prev, cur = _solid(RED), _solid(BLUE)
    assert (
        re_engine._blend_transition(prev, cur, 0.0, "dip_black").getpixel((5, 5)) == RED
    )
    assert re_engine._blend_transition(prev, cur, 0.5, "dip_black").getpixel(
        (5, 5)
    ) == (0, 0, 0)
    assert (
        re_engine._blend_transition(prev, cur, 1.0, "dip_black").getpixel((5, 5))
        == BLUE
    )


def test_zoom_punch_lands_on_the_exact_frame() -> None:
    prev, cur = _solid(RED), _solid(BLUE)
    landed = re_engine._blend_transition(prev, cur, 1.0, "zoom_punch")
    assert landed.getpixel((5, 5)) == BLUE
    mid = re_engine._blend_transition(prev, cur, 0.5, "zoom_punch")
    assert mid.getpixel((20, 12)) != RED  # zoomed frame is blended over the old one


def test_all_transition_modes_are_declared_in_schema_and_validator() -> None:
    import json

    import storyboard

    expected = {
        "cut",
        "dissolve",
        "dip_black",
        "flash",
        "slide_left",
        "slide_right",
        "slide_up",
        "slide_down",
        "zoom_punch",
    }
    assert expected <= storyboard.VALID_TRANSITIONS
    schema_text = (REPO / "schemas" / "storyboard.schema.json").read_text(
        encoding="utf-8"
    )
    schema = json.loads(schema_text)
    assert '"transition"' in schema_text
    for mode in expected - {"cut", "dissolve"}:
        assert f'"{mode}"' in schema_text, mode
    assert isinstance(schema, dict)


def test_slide_right_and_slide_down_push_directions() -> None:
    prev, cur = _solid(RED), _solid(BLUE)
    out_r = re_engine._blend_transition(prev, cur, 0.5, "slide_right")
    w, h = out_r.size
    assert out_r.getpixel((5, h // 2)) == BLUE  # new scene enters from the left
    assert out_r.getpixel((w - 5, h // 2)) == RED  # old scene slides out to the right

    out_d = re_engine._blend_transition(prev, cur, 0.5, "slide_down")
    assert out_d.getpixel((w // 2, 5)) == BLUE  # new scene enters from the top
    assert out_d.getpixel((w // 2, h - 5)) == RED  # old scene slides out at the bottom


def test_all_transition_modes_return_exact_endpoints() -> None:
    prev, cur = _solid(RED), _solid(BLUE)
    for mode in (
        "dissolve",
        "dip_black",
        "flash",
        "slide_left",
        "slide_right",
        "slide_up",
        "slide_down",
        "zoom_punch",
    ):
        assert re_engine._blend_transition(prev, cur, 0.0, mode).getpixel((5, 5)) == RED
        assert (
            re_engine._blend_transition(prev, cur, 1.0, mode).getpixel((5, 5)) == BLUE
        )
