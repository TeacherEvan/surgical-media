#!/usr/bin/env python3
"""storyboard.py — stdlib storyboard validation & timing helpers.

Hand-rolled (no jsonschema dependency) so the renderer can hard-fail fast on
malformed boards with precise, line-addressable messages. The JSON Schema in
schemas/storyboard.schema.json is the normative contract; this validator
mirrors it for runtime use and error reporting.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

from platform_presets import apply_platform, validate_platform
from style import apply_style, find_board_unresolved_refs, validate_style

VALID_ARCHETYPES = {"geometry_rig", "doc_essay", "code_report", "mixed"}
VALID_FPS = {24, 25, 30, 50, 60}
VALID_EASINGS = {
    "linear",
    "ease_out_expo",
    "ease_in_out_cubic",
    "ease_in_out_sine",
    "ease_out_back",
    "spring_pop",
}
VALID_SFX = {
    "pop",
    "whoosh",
    "chime",
    "type_click",
    "error_buzz",
    "confirm",
    "trauma",
    "soft_chime",
    "thud",
}
VALID_TRANSITIONS = {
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
VALID_PAD_STYLES = {"room_tone", "drone", "pastel_harp"}
KNOWN_ELEMENTS = {
    "background",
    "grid",
    "hud_badge",
    "scaling_chart",
    "phi_divider",
    "tesseract",
    "system_architecture",
    "code_terminal",
    "quote_card",
    "kinetic_captions",
    "stick_rig",
    "image",
    "svg",
    "source_tag",
    # comedy mockups (scripts/elements/ui_mockups.py)
    "phone_frame",
    "swipe_card",
    "social_post",
    "chat_bubble",
    "app_toast",
    # political maps (scripts/elements/maps.py)
    "map",
    "map_arrow",
    "map_callout",
    # personality painters (scripts/elements/visual.py)
    "orb_pulse",
    "dot_field",
    "orbit_ring",
    "equalizer",
    "typewriter_text",
    "leader_arrow",
}
MIN_DIM, MAX_DIM = 160, 3840

# Image-first contract (v3.2.0): a production board must put the subject on
# screen. These element types count as subject visuals; pure procedural
# filler (stick_rig, tesseract, default COMPUTE charts, EXCHANGE diagrams)
# does not. scene_spec (3D) counts — it is an explicit authored choice.
SUBJECT_VISUAL_TYPES = {
    "image",
    "svg",
    "map",
    "map_callout",
    "phone_frame",
    "swipe_card",
    "social_post",
    "chat_bubble",
    "app_toast",
}
# Explicit board-level opt-outs for genuinely non-photographic work
# (archetype showcases, style references, abstract art). Never use these
# to silence the gate on a real subject production.
VISUAL_INTENTS = {"procedural_showcase", "style_reference", "abstract_art"}
# A real subject production cannot pass on a single hero photo. At least this
# share of scenes must carry authored subject imagery, and no scene may show
# generic archetype filler (placeholder:true) without its own subject visual.
MIN_VISUAL_COVERAGE = 0.6
VALID_VISUAL_KINDS = {"photo", "svg", "3d", "procedural"}
VALID_IMAGE_FITS = {"cover", "contain", "backdrop_blur"}


def scene_has_subject_visual(scene: Any) -> bool:
    """True when a scene carries authored subject imagery (photo/SVG/map/
    comedy mockup) or an explicit 3D scene_spec — not generic filler."""
    if not isinstance(scene, dict):
        return False
    if isinstance(scene.get("scene_spec"), dict) and scene.get("scene_spec"):
        return True
    for el in scene.get("elements") or []:
        if isinstance(el, dict) and el.get("type") in SUBJECT_VISUAL_TYPES:
            return True
    return False


VALID_BACKENDS = {
    "auto",
    "blender_hybrid",
    "blender_3d",
    "threejs_hybrid",
    "threejs_3d",
    "canvas_2d",
    "manim_math",
}
VALID_3D_CATEGORIES = {
    "exploded_hardware_3d",
    "orbital_or_field_3d",
    "organic_serpent_3d",
    "network_topology_3d",
    "rigid_body_physics_3d",
    "mathematical_manifold_3d",
    "external_asset_3d",
}
IMPLEMENTED_3D_CATEGORIES = {
    "exploded_hardware_3d",
    "orbital_or_field_3d",
    "organic_serpent_3d",
    "network_topology_3d",
    "external_asset_3d",
}
VALID_BLENDER_ENGINES = {"AUTO_EEVEE", "CYCLES"}
VALID_LIGHTING_PRESETS = {"cyber_studio_volumetric", "clean_product_softbox"}
VALID_CAMERA_MODES = {"orbit", "dolly", "crane", "static"}
ANCHOR_ID_RE = re.compile(r"^[a-z0-9_-]{1,64}$")
SCENE_ID_RE = re.compile(r"^[a-z0-9_-]{1,64}$")
ACCENT_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

# (key, lo, hi) numeric ranges for scene_spec.camera_3d — mirrors the schema.
_CAMERA_3D_RANGES = (
    ("focal_length_mm", 10.0, 200.0),
    ("fstop", 1.0, 32.0),
    ("radius_start", 0.5, 100.0),
    ("radius_end", 0.5, 100.0),
    ("azimuth_start_deg", -360.0, 360.0),
    ("azimuth_end_deg", -360.0, 360.0),
    ("elevation_deg", -90.0, 90.0),
)


def _is_num(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def lint_storyboard(data: Any, board_dir: Path | None = None) -> list[str]:
    """Non-fatal advisories: unknown elements, missing VO stems, risky boxes."""
    warnings: list[str] = []
    if not isinstance(data, dict):
        return warnings
    fmt = data.get("format", {})
    w = fmt.get("width") if isinstance(fmt, dict) else None
    h = fmt.get("height") if isinstance(fmt, dict) else None
    for i, scene in enumerate(data.get("scenes", []) or []):
        if not isinstance(scene, dict):
            continue
        sid = scene.get("scene_id", f"#{i}")
        for el in scene.get("elements", []) or []:
            if not isinstance(el, dict):
                continue
            etype = el.get("type")
            if etype and etype not in KNOWN_ELEMENTS:
                warnings.append(
                    f"scene {sid!r}: unknown element type {etype!r} (will render as no-op)"
                )
            box = el.get("box")
            if (
                isinstance(box, list)
                and len(box) == 4
                and isinstance(w, int)
                and isinstance(h, int)
            ):
                x0, y0, x1, y1 = [float(v) for v in box]
                if x1 < 0 or y1 < 0 or x0 > w or y0 > h:
                    warnings.append(
                        f"scene {sid!r}: element {etype!r} box lies fully outside the canvas"
                    )
        if scene.get("backend") == "manim_math":
            warnings.append(
                f"scene {sid!r}: backend 'manim_math' routes to canvas_2d fallback "
                "(manim deliberately out of scope)"
            )
        vo = scene.get("vo_wav")
        if vo:
            path = Path(vo)
            if not path.is_absolute() and board_dir is not None:
                path = board_dir / vo
            if not path.is_file():
                warnings.append(f"scene {sid!r}: vo_wav not found: {path}")

        for ev in scene.get("sfx_events") or []:
            if not isinstance(ev, dict):
                continue
            if ev.get("sfx") != "trauma":
                swav = ev.get("wav")
                if not isinstance(swav, str) or not swav.strip():
                    warnings.append(
                        f"scene {sid!r}: sfx_events {ev.get('sfx')!r} has no wav file "
                        "(synthesized SFX are muted by default)"
                    )
                else:
                    spath = Path(swav)
                    if not spath.is_absolute() and board_dir is not None:
                        spath = board_dir / swav
                    if not spath.is_file():
                        warnings.append(
                            f"scene {sid!r}: sfx_events wav not found: {spath}"
                        )

        elements = [e for e in (scene.get("elements") or []) if isinstance(e, dict)]
        image_boxes: list[tuple[float, float, float, float]] = []
        for el in elements:
            etype = el.get("type")
            if etype == "image":
                raw_b = el.get("box")
                if (
                    isinstance(raw_b, list)
                    and len(raw_b) == 4
                    and all(_is_num(v) for v in raw_b)
                ):
                    image_boxes.append(tuple(float(v) for v in raw_b))  # type: ignore[arg-type]
                elif isinstance(w, int) and isinstance(h, int):
                    image_boxes.append((0.0, 0.0, float(w), float(h)))
        for el in elements:
            etype = el.get("type")
            if etype == "quote_card":
                fill = el.get("fill")
                if (
                    fill not in (None, "", "none")
                    and float(el.get("alpha", 0.58)) >= 0.85
                ):
                    warnings.append(
                        f"scene {sid!r}: quote_card has opaque fill (alpha >= 0.85)"
                    )
                raw_qb = el.get("box")
                if (
                    isinstance(raw_qb, list)
                    and len(raw_qb) == 4
                    and all(_is_num(v) for v in raw_qb)
                ):
                    qx0, qy0, qx1, qy1 = (float(v) for v in raw_qb)
                elif isinstance(w, int) and isinstance(h, int):
                    qx0, qy0, qx1, qy1 = w * 0.16, h * 0.52, w * 0.84, h * 0.78
                else:
                    qx0 = qy0 = qx1 = qy1 = 0.0
                q_area = max(0.0, qx1 - qx0) * max(0.0, qy1 - qy0)
                if q_area > 0.0:
                    for ix0, iy0, ix1, iy1 in image_boxes:
                        inter = max(0.0, min(qx1, ix1) - max(qx0, ix0)) * max(
                            0.0, min(qy1, iy1) - max(qy0, iy0)
                        )
                        if inter / q_area >= 0.25:
                            warnings.append(
                                f"scene {sid!r}: quote_card overlaps image (>= 25%)"
                            )
                            break
            elif etype == "kinetic_captions":
                bg_c = el.get("bg_color")
                if (
                    bg_c not in (None, "", "none")
                    and float(el.get("bg_alpha", 0.52)) >= 0.85
                ):
                    warnings.append(
                        f"scene {sid!r}: kinetic_captions has opaque bg_color (bg_alpha >= 0.85)"
                    )

    audio = data.get("audio")
    if isinstance(audio, dict):
        if audio.get("pad") is True and audio.get("pad_style", "room_tone") in (
            "drone",
            "pastel_harp",
        ):
            warnings.append(
                f"audio: synthetic tonal pad_style {audio.get('pad_style')!r} enabled"
            )
        mw = audio.get("music_wav")
        if isinstance(mw, str) and mw.strip():
            mpath = Path(mw)
            if not mpath.is_absolute() and board_dir is not None:
                mpath = board_dir / mw
            if not mpath.is_file():
                warnings.append(f"audio: music_wav not found: {mpath}")
    return warnings


def _validate_meta(meta: Any, errors: list[str]) -> None:
    if not isinstance(meta, dict) or not str(meta.get("title", "")).strip():
        errors.append("meta.title is required (non-empty string)")
        return
    intent = meta.get("visual_intent")
    if intent is not None and intent not in VISUAL_INTENTS:
        errors.append(f"meta.visual_intent must be one of {sorted(VISUAL_INTENTS)}")


def _validate_visual(visual: Any, where: str, errors: list[str]) -> None:
    """Optional per-scene art direction (image-first wiring contract)."""
    if visual is None:
        return
    if not isinstance(visual, dict):
        errors.append(f"{where}: visual must be an object")
        return
    unknown = set(visual) - {"kind", "image", "query", "fit", "note", "attribution"}
    if unknown:
        errors.append(f"{where}: visual has unknown keys: {sorted(unknown)}")
    kind = visual.get("kind")
    if kind is not None and kind not in VALID_VISUAL_KINDS:
        errors.append(
            f"{where}: visual.kind must be one of {sorted(VALID_VISUAL_KINDS)}"
        )
    fit = visual.get("fit")
    if fit is not None and fit not in VALID_IMAGE_FITS:
        errors.append(f"{where}: visual.fit must be one of {sorted(VALID_IMAGE_FITS)}")
    for key, limit in (
        ("image", 512),
        ("query", 200),
        ("note", 400),
        ("attribution", 500),
    ):
        value = visual.get(key)
        if value is not None and (not isinstance(value, str) or len(value) > limit):
            errors.append(f"{where}: visual.{key} must be a string of <= {limit} chars")


def _validate_format(fmt: Any, errors: list[str]) -> None:
    if not isinstance(fmt, dict):
        errors.append("format object is required (width, height, fps)")
        return
    w, h, fps = fmt.get("width"), fmt.get("height"), fmt.get("fps")
    if not _is_int(w) or not isinstance(w, int) or not MIN_DIM <= w <= MAX_DIM:
        errors.append(f"format.width must be an integer in [{MIN_DIM}, {MAX_DIM}]")
    if not _is_int(h) or not isinstance(h, int) or not MIN_DIM <= h <= MAX_DIM:
        errors.append(f"format.height must be an integer in [{MIN_DIM}, {MAX_DIM}]")
    if not _is_int(fps) or fps not in VALID_FPS:
        errors.append(f"format.fps must be one of {sorted(VALID_FPS)}")


def _validate_camera(cam: Any, where: str, errors: list[str]) -> None:
    if cam is None:
        return
    if not isinstance(cam, dict):
        errors.append(f"{where}: camera must be an object")
        return
    for key in ("zoom_start", "zoom_end"):
        if key in cam and (
            not _is_num(cam[key]) or not (1.0 <= float(cam[key]) <= 10.0)
        ):
            errors.append(f"{where}: camera.{key} must be in [1.0, 10.0]")
    for key in ("pan_x", "pan_y"):
        if key in cam and (
            not _is_num(cam[key]) or not (0.0 <= float(cam[key]) <= 1.0)
        ):
            errors.append(f"{where}: camera.{key} must be normalized to [0, 1]")
    if cam.get("easing", "ease_out_expo") not in VALID_EASINGS:
        errors.append(f"{where}: camera.easing must be one of {sorted(VALID_EASINGS)}")
    amp = cam.get("shake_amplitude_px", 0.0)
    if not (_is_num(amp) and 0.0 <= float(amp) <= 80.0):
        errors.append(f"{where}: camera.shake_amplitude_px must be in [0, 80]")
    mode = cam.get("mode", "zoom")
    if mode not in {"zoom", "orbit", "static"}:
        errors.append(
            f"{where}: camera.mode must be one of ['orbit', 'static', 'zoom']"
        )
    for key in ("pivot_x", "pivot_y"):
        if (
            key in cam
            and cam[key] is not None
            and (not _is_num(cam[key]) or not (0.0 <= float(cam[key]) <= 1.0))
        ):
            errors.append(f"{where}: camera.{key} must be normalized to [0, 1]")
    for key in ("orbit_radius_start", "orbit_radius_end"):
        if (
            key in cam
            and cam[key] is not None
            and (not _is_num(cam[key]) or not (0.5 <= float(cam[key]) <= 100.0))
        ):
            errors.append(f"{where}: camera.{key} must be in [0.5, 100.0]")
    if mode == "orbit":
        ors = cam.get("orbit_radius_start")
        if ors is None or not _is_num(ors) or not (0.5 <= float(ors) <= 100.0):
            errors.append(
                f"{where}: camera.orbit_radius_start is required in [0.5, 100.0] for orbit mode"
            )
    for key in ("azimuth_start_deg", "azimuth_end_deg"):
        if (
            key in cam
            and cam[key] is not None
            and (not _is_num(cam[key]) or not (-360.0 <= float(cam[key]) <= 360.0))
        ):
            errors.append(f"{where}: camera.{key} must be in [-360.0, 360.0]")
    if (
        "orbit_easing" in cam
        and cam["orbit_easing"] is not None
        and cam["orbit_easing"] not in VALID_EASINGS
    ):
        errors.append(
            f"{where}: camera.orbit_easing must be one of {sorted(VALID_EASINGS)}"
        )
    if (
        "elevation_deg" in cam
        and cam["elevation_deg"] is not None
        and (
            not _is_num(cam["elevation_deg"])
            or not (-90.0 <= float(cam["elevation_deg"]) <= 90.0)
        )
    ):
        errors.append(f"{where}: camera.elevation_deg must be in [-90.0, 90.0]")


def _validate_camera_3d(camera_3d: Any, where: str, errors: list[str]) -> None:
    if camera_3d is None:
        return
    if not isinstance(camera_3d, dict):
        errors.append(f"{where}: scene_spec.camera_3d must be an object")
        return
    mode = camera_3d.get("mode")
    if mode is not None and mode not in VALID_CAMERA_MODES:
        errors.append(
            f"{where}: scene_spec.camera_3d.mode must be one of "
            f"{sorted(VALID_CAMERA_MODES)}"
        )
    for key, lo, hi in _CAMERA_3D_RANGES:
        if key in camera_3d and (
            not _is_num(camera_3d[key]) or not (lo <= float(camera_3d[key]) <= hi)
        ):
            errors.append(
                f"{where}: scene_spec.camera_3d.{key} must be a number in [{lo}, {hi}]"
            )


def _validate_anchors_3d(anchors: Any, where: str, errors: list[str]) -> None:
    if anchors is None:
        return
    if not isinstance(anchors, list) or len(anchors) > 8:
        errors.append(
            f"{where}: scene_spec.anchors_3d must be an array of at most 8 items"
        )
        return
    for j, anchor in enumerate(anchors):
        if not isinstance(anchor, dict):
            errors.append(f"{where}: scene_spec.anchors_3d[{j}] must be an object")
            continue
        for req in ("anchor_id", "label", "metric", "local_pos"):
            if req not in anchor:
                errors.append(f"{where}: scene_spec.anchors_3d[{j}].{req} is required")
        aid = anchor.get("anchor_id")
        if aid is not None and (
            not isinstance(aid, str) or not ANCHOR_ID_RE.match(aid)
        ):
            errors.append(
                f"{where}: scene_spec.anchors_3d[{j}].anchor_id must match "
                "^[a-z0-9_-]{1,64}$"
            )
        for text_key in ("label", "metric"):
            tv = anchor.get(text_key)
            if tv is not None and (not isinstance(tv, str) or len(tv) > 96):
                errors.append(
                    f"{where}: scene_spec.anchors_3d[{j}].{text_key} "
                    "must be a string of <= 96 chars"
                )
        local_pos = anchor.get("local_pos")
        if local_pos is not None and (
            not isinstance(local_pos, list)
            or len(local_pos) != 3
            or not all(_is_num(v) for v in local_pos)
        ):
            errors.append(
                f"{where}: scene_spec.anchors_3d[{j}].local_pos must be "
                "an array of 3 numbers"
            )
        accent = anchor.get("accent_hex")
        if accent is not None and not (
            isinstance(accent, str) and ACCENT_HEX_RE.match(accent)
        ):
            errors.append(
                f"{where}: scene_spec.anchors_3d[{j}].accent_hex must "
                "match ^#[0-9A-Fa-f]{6}$"
            )


def _validate_scene_spec(spec: Any, where: str, errors: list[str]) -> None:
    if spec is None:
        return
    if not isinstance(spec, dict):
        errors.append(f"{where}: scene_spec must be an object")
        return
    if spec.get("category") not in VALID_3D_CATEGORIES:
        errors.append(
            f"{where}: scene_spec.category must be one of {sorted(VALID_3D_CATEGORIES)}"
        )
    elif spec.get("category") not in IMPLEMENTED_3D_CATEGORIES:
        errors.append(
            f"{where}: scene_spec.category {spec['category']!r} is not "
            f"implemented; supported: {sorted(IMPLEMENTED_3D_CATEGORIES)}"
        )
    be = spec.get("blender_engine")
    if be is not None and be not in VALID_BLENDER_ENGINES:
        errors.append(
            f"{where}: scene_spec.blender_engine must be one of "
            f"{sorted(VALID_BLENDER_ENGINES)}"
        )
    lp = spec.get("lighting_preset")
    if lp is not None and lp not in VALID_LIGHTING_PRESETS:
        errors.append(
            f"{where}: scene_spec.lighting_preset must be one of "
            f"{sorted(VALID_LIGHTING_PRESETS)}"
        )
    hud_title = spec.get("hud_title")
    if hud_title is not None and (
        not isinstance(hud_title, str) or len(hud_title) > 96
    ):
        errors.append(f"{where}: scene_spec.hud_title must be a string of <= 96 chars")
    ef = spec.get("explode_factor")
    if ef is not None and (not _is_num(ef) or not (0.0 <= float(ef) <= 5.0)):
        errors.append(f"{where}: scene_spec.explode_factor must be a number in [0, 5]")
    bc = spec.get("boolean_cutaway")
    if bc is not None and not isinstance(bc, bool):
        errors.append(f"{where}: scene_spec.boolean_cutaway must be a boolean")
    tb = spec.get("transparent_bg")
    if tb is not None and not isinstance(tb, bool):
        errors.append(f"{where}: scene_spec.transparent_bg must be a boolean")
    params = spec.get("params")
    if params is not None and not isinstance(params, dict):
        errors.append(f"{where}: scene_spec.params must be an object")
    _validate_camera_3d(spec.get("camera_3d"), where, errors)
    _validate_anchors_3d(spec.get("anchors_3d"), where, errors)


def _validate_elements(elements: Any, spec: Any, where: str, errors: list[str]) -> None:
    if elements is None:
        if spec is None:
            errors.append(f"{where}: scene must have elements or scene_spec")
        return
    if not isinstance(elements, list) or not elements:
        errors.append(
            f"{where}: elements must be a non-empty array when present "
            "(omit the key entirely for scene_spec scenes)"
        )
        return
    for j, el in enumerate(elements):
        if not isinstance(el, dict) or not str(el.get("type", "")).strip():
            errors.append(f"{where}: elements[{j}] requires a non-empty 'type'")


def _validate_words(words: Any, where: str, errors: list[str]) -> None:
    if words is None:
        return
    if not isinstance(words, list):
        errors.append(f"{where}: words must be an array")
        return
    for j, w in enumerate(words):
        ok = (
            isinstance(w, dict)
            and isinstance(w.get("word"), str)
            and w["word"]
            and _is_num(w.get("start"))
            and _is_num(w.get("end"))
            and float(w["start"]) >= 0
            and float(w["end"]) >= float(w["start"])
        )
        if not ok:
            errors.append(f"{where}: words[{j}] needs word/start/end with end >= start")


def _validate_sfx_events(
    scene: dict[str, Any], dur: Any, where: str, errors: list[str]
) -> None:
    for j, ev in enumerate(scene.get("sfx_events", []) or []):
        if not isinstance(ev, dict):
            errors.append(f"{where}: sfx_events[{j}] must be an object")
            continue
        if not _is_num(ev.get("t_sec")) or float(ev["t_sec"]) < 0:
            errors.append(f"{where}: sfx_events[{j}].t_sec must be >= 0")
        if ev.get("sfx") not in VALID_SFX:
            errors.append(
                f"{where}: sfx_events[{j}].sfx must be one of {sorted(VALID_SFX)}"
            )
        if (
            _is_num(dur)
            and _is_num(ev.get("t_sec"))
            and float(ev["t_sec"]) > float(dur) + 1e-6
        ):
            errors.append(
                f"{where}: sfx_events[{j}].t_sec ({ev['t_sec']}) exceeds scene duration"
            )
        if "intensity" in ev and (
            not _is_num(ev["intensity"]) or not (0.1 <= float(ev["intensity"]) <= 1.0)
        ):
            errors.append(f"{where}: sfx_events[{j}].intensity must be in [0.1, 1.0]")
        if "wav" in ev and (not isinstance(ev["wav"], str) or len(ev["wav"]) > 512):
            errors.append(
                f"{where}: sfx_events[{j}].wav must be a string of <= 512 chars"
            )


def _validate_scene(scene: Any, i: int, errors: list[str]) -> None:
    where = f"scenes[{i}]"
    if not isinstance(scene, dict):
        errors.append(f"{where} must be an object")
        return
    sid = scene.get("scene_id", f"#{i}")
    where = f"scene {sid!r}"

    raw_sid = scene.get("scene_id")
    if not isinstance(raw_sid, str) or not SCENE_ID_RE.match(raw_sid):
        errors.append(f"{where}: scene_id must match ^[a-z0-9_-]{{1,64}}$")
    if scene.get("archetype") not in VALID_ARCHETYPES:
        errors.append(f"{where}: archetype must be one of {sorted(VALID_ARCHETYPES)}")
    dur = scene.get("duration_sec")
    if (
        not _is_num(dur)
        or not isinstance(dur, (int, float))
        or not (0.0 < float(dur) <= 600.0)
    ):
        errors.append(f"{where}: duration_sec must be in (0, 600]")
    if "start_sec" in scene and (
        not _is_num(scene["start_sec"]) or float(scene["start_sec"]) < 0
    ):
        errors.append(f"{where}: start_sec must be >= 0")

    for fkey in ("fade_in_sec", "fade_out_sec"):
        fv = scene.get(fkey)
        if fv is not None and (not _is_num(fv) or not (0.0 <= float(fv) <= 2.0)):
            errors.append(f"{where}: {fkey} must be in [0, 2]")

    fade_color = scene.get("fade_color")
    if fade_color is not None and not (
        isinstance(fade_color, str) and ACCENT_HEX_RE.match(fade_color)
    ):
        errors.append(f"{where}: fade_color must match ^#[0-9A-Fa-f]{{6}}$")
    transition = scene.get("transition")
    if transition is not None and transition not in VALID_TRANSITIONS:
        errors.append(f"{where}: transition must be one of {sorted(VALID_TRANSITIONS)}")
    t_sec = scene.get("transition_sec")
    if t_sec is not None and (not _is_num(t_sec) or not (0.0 <= float(t_sec) <= 3.0)):
        errors.append(f"{where}: transition_sec must be in [0, 3]")

    _validate_camera(scene.get("camera"), where, errors)
    _validate_visual(scene.get("visual"), where, errors)

    backend = scene.get("backend")
    if backend is not None and backend not in VALID_BACKENDS:
        errors.append(f"{where}: backend must be one of {sorted(VALID_BACKENDS)}")

    spec = scene.get("scene_spec")
    _validate_scene_spec(spec, where, errors)
    _validate_elements(scene.get("elements"), spec, where, errors)
    _validate_words(scene.get("words"), where, errors)
    _validate_sfx_events(scene, dur, where, errors)


_VALID_AUDIO_KEYS = {
    "pad",
    "pad_level",
    "duck_depth",
    "pad_style",
    "music_wav",
    "music_level",
    "allow_synth_sfx",
    "allow_synth_pad",
    "sample_rate",
}


def _validate_audio(audio: Any, errors: list[str]) -> None:
    if audio is None:
        return
    if not isinstance(audio, dict):
        errors.append("audio must be an object")
        return
    unknown = set(audio) - _VALID_AUDIO_KEYS
    if unknown:
        errors.append(f"audio has unknown keys: {sorted(unknown)}")
    if "pad" in audio and not isinstance(audio["pad"], bool):
        errors.append("audio.pad must be a boolean")
    if "pad_level" in audio and (
        not _is_num(audio["pad_level"]) or not (0.0 <= float(audio["pad_level"]) <= 0.5)
    ):
        errors.append("audio.pad_level must be a number in [0.0, 0.5]")
    if "duck_depth" in audio and (
        not _is_num(audio["duck_depth"])
        or not (0.0 <= float(audio["duck_depth"]) <= 1.0)
    ):
        errors.append("audio.duck_depth must be a number in [0.0, 1.0]")
    ps = audio.get("pad_style")
    if ps is not None and ps not in VALID_PAD_STYLES:
        errors.append(f"audio.pad_style must be one of {sorted(VALID_PAD_STYLES)}")
    if "music_wav" in audio and (
        not isinstance(audio["music_wav"], str) or len(audio["music_wav"]) > 512
    ):
        errors.append("audio.music_wav must be a string of <= 512 chars")
    if "music_level" in audio and (
        not _is_num(audio["music_level"])
        or not (0.0 <= float(audio["music_level"]) <= 0.5)
    ):
        errors.append("audio.music_level must be a number in [0.0, 0.5]")
    for bkey in ("allow_synth_sfx", "allow_synth_pad"):
        if bkey in audio and not isinstance(audio[bkey], bool):
            errors.append(f"audio.{bkey} must be a boolean")
    if "sample_rate" in audio and (
        not _is_int(audio["sample_rate"]) or audio["sample_rate"] not in {44100, 48000}
    ):
        errors.append("audio.sample_rate must be 44100 or 48000")


def validate_storyboard(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["top level must be a JSON object"]

    validate_platform(data.get("platform"), errors)
    style_errors: list[str] = []
    validate_style(data.get("style"), style_errors)
    errors.extend(style_errors)
    if not style_errors:
        unresolved = find_board_unresolved_refs(data)
        errors.extend(unresolved)
        if not unresolved:
            data = apply_style(data)  # '@role' colour refs → hex before field checks

    _validate_meta(data.get("meta"), errors)
    _validate_format(data.get("format"), errors)

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        errors.append("scenes must be a non-empty array")
        return errors

    seen_scene_ids: set[str] = set()
    for i, scene in enumerate(scenes):
        _validate_scene(scene, i, errors)
        if isinstance(scene, dict):
            sid = scene.get("scene_id")
            if isinstance(sid, str) and SCENE_ID_RE.match(sid):
                if sid in seen_scene_ids:
                    errors.append(f"scene {sid!r}: duplicate scene_id")
                seen_scene_ids.add(sid)

    _validate_audio(data.get("audio"), errors)

    return errors


def assign_start_times(data: dict[str, Any]) -> dict[str, Any]:
    """Fill missing start_sec by accumulating scene durations. Mutates a copy."""
    out: dict[str, Any] = apply_platform(apply_style(json.loads(json.dumps(data))))
    cursor = 0.0
    for scene in out.get("scenes", []):
        if scene.get("start_sec") is None:
            scene["start_sec"] = round(cursor, 3)
        cursor = max(cursor, float(scene["start_sec"]) + float(scene["duration_sec"]))
    return out


def total_duration(data: dict[str, Any]) -> float:
    total = 0.0
    for scene in assign_start_times(data).get("scenes", []):
        total = max(total, float(scene["start_sec"]) + float(scene["duration_sec"]))
    return total


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate a surgical-media storyboard."
    )
    parser.add_argument("storyboard", type=Path)
    parser.add_argument(
        "--assign-start-times",
        action="store_true",
        help="Print the board with sequential start_sec filled in.",
    )
    args = parser.parse_args()

    try:
        data = json.loads(args.storyboard.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL {args.storyboard}: {exc}", file=sys.stderr)
        return 2

    for warning in lint_storyboard(data, args.storyboard.parent):
        print(f"warn {warning}", file=sys.stderr)

    errors = validate_storyboard(data)
    for err in errors:
        print(f"FAIL {err}", file=sys.stderr)
    if errors:
        print(f"\n{len(errors)} error(s)", file=sys.stderr)
        return 1
    if args.assign_start_times:
        print(json.dumps(assign_start_times(data), indent=2))
    else:
        print(
            f"OK {args.storyboard} — {len(data.get('scenes', []))} scenes, "
            f"{total_duration(data):.2f}s"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
