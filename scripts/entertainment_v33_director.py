#!/usr/bin/env python3
"""Prompt-to-Blueprint Entertainment Director (v3.3 compatibility).

Transforms ANY minimal user prompt (even 3-5 vague words) into a complete,
cinema-physics-calibrated production bundle wired into Surgical Media's style
packs, fonts, and gates:

    1. Routes topic + applies Kurzgesagt Tonal-Contrast Pairing
    2. Writes BACKWARD from the Final Realization (Retention Anchor)
    3. Forges a 5-lever Hook Matrix (selecting the strongest muted+spoken hook)
    4. Compiles Eye-Trace-Locked script.json & storyboard.json
    5. Compiles J-Cut / L-Cut timeline_edl.json & Kinetic captions.ass
    6. Optionally synthesizes the seven-file pure-stdlib procedural sfx/ pack
    7. Self-audits via the v3.3 gate before exiting

This module is the v3.3 compatibility layer. The canonical v3.6 director remains
``scripts/entertainment_director.py``; this one exposes the blueprint shape and
CLI expected by the v3.3 blueprint/test suite. Both are additive.

Zero external dependencies (100% Python stdlib, shell=False compliant).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# Ensure sibling scripts import cleanly whether called as module or CLI.
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import entertainment_fx as fx
import entertainment_v33_gate as gate
from entertainment_v33_gate import GateReport

# ---------------------------------------------------------------------------
# Archetype Routing Table (Mapped to TeacherEvan/surgical-media assets/styles)
# ---------------------------------------------------------------------------
ARCHETYPES: dict[str, dict[str, Any]] = {
    "tech_roast": {
        "name": "Fireship Tech Roast / Hyper-Explainer",
        "style_pack": "assets/styles/tech_blueprint.json",
        "fonts": ["JetBrainsMono-Bold.ttf", "Inter-SemiBold.ttf"],
        "backend": "software_3d_projection.py",
        "accent_hex": "#00E5FF",
        "tonal_contrast": "Treat dry engineering specs like a high-stakes heist thriller.",
        "keywords": (
            "code",
            "git",
            "ai",
            "cpu",
            "algorithm",
            "software",
            "python",
            "linux",
            "wifi",
            "headphone",
            "database",
            "crypto",
            "browser",
            "server",
        ),
        "elements": [
            "code_terminal",
            "dataviz_odometer",
            "ui_mockup_alert",
            "software_3d_wireframe",
        ],
    },
    "tactical_essay": {
        "name": "Vox / Johnny Harris Tactical Explainer",
        "style_pack": "assets/styles/newsroom_clean.json",
        "fonts": ["Inter-Bold.ttf", "CormorantGaramond-Italic.ttf"],
        "backend": "elements/maps.py",
        "accent_hex": "#FFB300",
        "tonal_contrast": "Pair crisp investigative map boards with deadpan human absurdity.",
        "keywords": (
            "airplane",
            "flight",
            "map",
            "border",
            "war",
            "economy",
            "city",
            "country",
            "money",
            "inflation",
            "ocean",
            "oil",
            "rail",
            "empire",
            "supply",
        ),
        "elements": [
            "map_route_arc",
            "dataviz_chart",
            "media_headline_clip",
            "svg_diagram",
        ],
    },
    "noir_mystery": {
        "name": "Lemmino / Fern True-Story Noir",
        "style_pack": "assets/styles/noir_restraint.json",
        "fonts": ["CormorantGaramond-Regular.ttf", "Inter-Regular.ttf"],
        "backend": "threejs_bridge.py",
        "accent_hex": "#FF5252",
        "tonal_contrast": "Deliver bizarre real-world chaos with chilling, restrained calm.",
        "keywords": (
            "mystery",
            "disappear",
            "marathon",
            "1904",
            "crime",
            "spy",
            "secret",
            "ship",
            "space",
            "disaster",
            "history",
            "ancient",
            "heist",
            "ghost",
        ),
        "elements": [
            "threejs_diorama",
            "photo_archive_plate",
            "dataviz_timeline",
            "svg_evidence_pin",
        ],
    },
    "absurdist_comedy": {
        "name": "Absurdist Comedy / Social Short",
        "style_pack": "assets/styles/punchy_pop.json",
        "fonts": ["Inter-Bold.ttf", "Inter-Regular.ttf"],
        "backend": "elements/ui_mockups.py",
        "accent_hex": "#FFEA00",
        "tonal_contrast": "Treat goofy everyday chaos like an urgent BBC nature documentary.",
        "keywords": (
            "cat",
            "dog",
            "horse",
            "tinder",
            "dating",
            "coffee",
            "monday",
            "gym",
            "meme",
            "funny",
            "sleep",
            "procrastinat",
            "pet",
            "food",
        ),
        "elements": [
            "ui_mockup_chat",
            "ui_mockup_receipt",
            "svg_character_cutout",
            "broll_reaction",
        ],
    },
    "poetic_cosmos": {
        "name": "Kurzgesagt / Soft-Clay Story",
        "style_pack": "assets/styles/soft_clay.json",
        "fonts": ["CormorantGaramond-Regular.ttf", "Inter-SemiBold.ttf"],
        "backend": "threejs_bridge.py",
        "accent_hex": "#7CFFB2",
        "tonal_contrast": "Pair terrifying cosmic or biological scale with warm storybook serenity.",
        "keywords": (
            "universe",
            "black hole",
            "time",
            "brain",
            "dream",
            "quantum",
            "evolution",
            "cell",
            "earth",
            "sun",
            "star",
            "poem",
            "children",
            "life",
        ),
        "elements": [
            "threejs_organic",
            "svg_metaphor_icon",
            "dataviz_scale_bar",
            "broll_macro",
        ],
    },
    "zine_hottake": {
        "name": "Indie Risograph Cultural Hot-Take",
        "style_pack": "assets/styles/risograph.json",
        "fonts": ["CormorantGaramond-Italic.ttf", "JetBrainsMono-Regular.ttf"],
        "backend": "elements/svg.py",
        "accent_hex": "#FF3D7F",
        "tonal_contrast": "Present sharp cultural critique as a tactile, stuttering underground zine.",
        "keywords": (
            "art",
            "design",
            "music",
            "movie",
            "fashion",
            "social media",
            "brand",
            "culture",
            "book",
            "game",
            "nostalgia",
        ),
        "elements": [
            "svg_risograph_cutout",
            "media_collage_plate",
            "dataviz_bar",
            "ui_mockup_feed",
        ],
    },
}


def route_archetype(
    prompt: str, override: str | None = None
) -> tuple[str, dict[str, Any]]:
    """Select the highest-leverage Surgical Media archetype & style pack."""
    if override:
        if override not in ARCHETYPES:
            raise ValueError(
                f"Unknown archetype '{override}'. Options: {', '.join(ARCHETYPES)}"
            )
        return override, ARCHETYPES[override]
    low = prompt.lower()
    best_key = "tactical_essay"
    best_hits = 0
    for key, cfg in ARCHETYPES.items():
        hits = sum(
            1
            for keyword in cfg["keywords"]
            if re.search(rf"\b{re.escape(keyword)}\b", low)
        )
        if hits > best_hits:
            best_hits = hits
            best_key = key
    return best_key, ARCHETYPES[best_key]


def _clean_topic(prompt: str) -> str:
    topic = re.sub(
        r"^(make\s+a\s+(funny\s+|short\s+)?video\s+(about|on)\s+|explain\s+(how\s+|why\s+)?|tell\s+the\s+story\s+of\s+)",
        "",
        prompt.strip(),
        flags=re.IGNORECASE,
    ).strip(" .?!")
    return topic or prompt.strip()


def forge_hooks(topic: str) -> list[dict[str, str]]:
    """Generate a 5-lever Hook Forge matrix (each <=2.5s spoken + muted overlay)."""
    short_label = " ".join(topic.upper().split()[:4])
    return [
        {
            "lever": "Visual Paradox (Selected)",
            "spoken": f"Everything you think you know about {topic} is backward—and the real reason hides in plain sight.",
            "muted_overlay": f"{short_label}: BACKWARD?",
            "score": "9.6/10",
        },
        {
            "lever": "Productive Discomfort (Veritasium)",
            "spoken": f"If {topic} worked the way textbooks claim, it would fail in under three seconds.",
            "muted_overlay": "TEXTBOOK LIE (3 SEC)",
            "score": "9.2/10",
        },
        {
            "lever": "Concrete-Number Curiosity Gap",
            "spoken": f"One tiny 4-millisecond glitch controls almost everything about {topic}.",
            "muted_overlay": "THE 4ms RULE",
            "score": "8.9/10",
        },
        {
            "lever": "In-Media-Res Micro-Conflict",
            "spoken": f"Nobody planned for {topic} to break physics—until one stubborn mistake proved them wrong.",
            "muted_overlay": "MISTAKE -> BREAKTHROUGH",
            "score": "8.7/10",
        },
        {
            "lever": "Tonal-Contrast Deadpan",
            "spoken": f"Scientists spent decades studying {topic}, only to realize the smartest move was doing the exact opposite.",
            "muted_overlay": "DO THE OPPOSITE",
            "score": "8.5/10",
        },
    ]


def compile_blueprint(
    prompt: str,
    *,
    preset: str = "shorts_9x16",
    archetype_override: str | None = None,
) -> dict[str, Any]:
    """Compile a minimal prompt into a complete, gate-passing production blueprint."""
    if preset not in gate.PRESET_SPECS:
        raise ValueError(f"Unknown preset '{preset}'.")
    spec = gate.PRESET_SPECS[preset]
    arch_key, arch = route_archetype(prompt, archetype_override)
    topic = _clean_topic(prompt)
    hooks = forge_hooks(topic)
    els = arch["elements"]
    sx0, sy0, sx1, sy1 = spec["safe_box"]
    cap_box = {
        "x": sx0 + 20,
        "y": int(sy0 + (sy1 - sy0) * 0.68),
        "w": (sx1 - sx0) - 40,
        "h": int((sy1 - sy0) * 0.22),
    }

    final_realization = (
        f"You don't understand {topic} by memorizing surface facts—you see it once you "
        f"spot the hidden counter-force silently balancing the whole system."
    )
    visual_anchor = f"Hero physical emblem of {topic} ({els[0]} centered in frame)"

    raw_targets = [
        (0.50, 0.44),
        (0.54, 0.46),
        (0.49, 0.43),
        (0.53, 0.45),
        (0.50, 0.42),
        (0.52, 0.44),
        (0.50, 0.44),
    ]
    locked_focals: list[tuple[float, float]] = [raw_targets[0]]
    for target in raw_targets[1:]:
        locked_focals.append(
            fx.solve_eye_trace_anchor(locked_focals[-1], target, max_jump_norm=0.08)
        )

    is_short = preset in ("shorts_9x16", "square_1x1")
    durs = (
        [2.4, 2.2, 3.1, 2.8, 2.0, 3.0, 2.6]
        if is_short
        else [3.8, 3.4, 5.2, 4.6, 3.2, 5.0, 4.2]
    )

    scenes: list[dict[str, Any]] = [
        {
            "id": "s01_hook",
            "duration_s": durs[0],
            "speaker": "host_a",
            "kokoro_speed": 1.08,
            "transition_logic": "hook",
            "open_loop": "open_master",
            "spoken_text": hooks[0]["spoken"],
            "overlay_text": hooks[0]["muted_overlay"],
            "visual_elements": [els[0], "ui_badge"],
            "camera_motion": "log_zoom_in",
            "focal_point": list(locked_focals[0]),
            "sfx_cues": ["whoosh_whip", "sub_drop"],
            "contrast_device": "visual_paradox",
            "caption_box": cap_box,
        },
        {
            "id": "s02_skeptic_interrupt",
            "duration_s": durs[1],
            "speaker": "skeptic_b",
            "voice_fx": "highpass=340,lowpass=2600",
            "kokoro_speed": 1.04,
            "transition_logic": "but",
            "spoken_text": f"Wait—if {topic} really worked backwards, wouldn't everyone notice immediately?",
            "overlay_text": "WAIT A SECOND...",
            "visual_elements": [els[2], "svg_arrow"],
            "camera_motion": "impact_shake",
            "focal_point": list(locked_focals[1]),
            "sfx_cues": ["record_stop"],
            "vacuum_ms": 200,
            "contrast_device": "dual_voice_skeptic",
            "caption_box": cap_box,
        },
        {
            "id": "s03_mechanism_proof",
            "duration_s": durs[2],
            "speaker": "host_a",
            "kokoro_speed": 1.03,
            "transition_logic": "therefore",
            "spoken_text": f"Not when your brain filters out the first step. Watch what happens when we zoom into the actual mechanism behind {topic}.",
            "overlay_text": "STEP 1: HIDDEN FORCE",
            "visual_elements": [els[1], els[3]],
            "camera_motion": "log_zoom_in",
            "transition_in": "whip_slideleft",
            "focal_point": list(locked_focals[2]),
            "bgm_filter": "lowpass=f=450",
            "sfx_cues": ["whoosh_whip", "tick_type"],
            "caption_box": cap_box,
        },
        {
            "id": "s04_escalation_burst",
            "duration_s": durs[3],
            "speaker": "host_a",
            "kokoro_speed": 1.09,
            "transition_logic": "therefore",
            "spoken_text": f"First comes the obvious trigger, next comes the invisible feedback loop, and third—the exact moment {topic} flips completely.",
            "overlay_text": "1 -> 2 -> FLIP",
            "visual_elements": [els[0], els[1], "dataviz_progress"],
            "camera_motion": "three_step_punch_in",
            "focal_point": list(locked_focals[3]),
            "sfx_cues": ["pop_ui", "shepard_riser"],
            "contrast_device": "rule_of_three_escalation",
            "caption_box": cap_box,
        },
        {
            "id": "s05_deadpan_twist",
            "duration_s": durs[4],
            "speaker": "host_a",
            "kokoro_speed": 0.92,
            "use_carrier_slice": True,
            "transition_logic": "until",
            "spoken_text": "Big mistake. Until physics intervenes.",
            "overlay_text": "UNTIL PHYSICS INTERVENES",
            "visual_elements": [els[2], "svg_alert_ring"],
            "camera_motion": "log_zoom_punch_tilt",
            "focal_point": list(locked_focals[4]),
            "vacuum_ms": 220,
            "sfx_cues": ["sub_drop"],
            "contrast_device": "audio_visual_contradiction",
            "caption_box": cap_box,
        },
        {
            "id": "s06_realization_payoff",
            "duration_s": durs[5],
            "speaker": "host_a",
            "kokoro_speed": 1.00,
            "transition_logic": "payoff",
            "open_loop": "close_master",
            "spoken_text": final_realization,
            "overlay_text": "THE HIDDEN COUNTER-FORCE",
            "visual_elements": [els[3], els[0]],
            "camera_motion": "log_zoom_out_reveal",
            "focal_point": list(locked_focals[5]),
            "sfx_cues": ["chime_payoff", "whoosh_whip"],
            "contrast_device": "anchor_transformation",
            "caption_box": cap_box,
        },
        {
            "id": "s07_loop_bridge",
            "duration_s": durs[6],
            "speaker": "host_a",
            "kokoro_speed": 1.05,
            "transition_logic": "loop_bridge" if is_short else "payoff",
            "spoken_text": (
                "Once you see that counter-force, you can never unsee why..."
                if is_short
                else f"Once you see that hidden counter-force, every puzzle around {topic} clicks into focus."
            ),
            "overlay_text": "WATCH FRAME 1 AGAIN" if is_short else "NEW MENTAL MODEL",
            "visual_elements": [els[0], "ui_badge"],
            "camera_motion": "match_morph_to_frame0",
            "focal_point": list(locked_focals[6]),
            "sfx_cues": ["whoosh_whip"],
            "caption_box": cap_box,
        },
    ]

    word_timings: list[dict[str, Any]] = []
    cursor = 0.0
    for scene in scenes:
        words = scene["spoken_text"].split()
        step = scene["duration_s"] / max(1, len(words))
        for word in words:
            clean_word = re.sub(r"[^a-zA-Z0-9'-]+", "", word)
            emphasis = (
                len(clean_word) >= 6
                or clean_word.isupper()
                or any(char.isdigit() for char in clean_word)
            )
            word_timings.append(
                {
                    "word": word,
                    "start": round(cursor, 3),
                    "end": round(cursor + step, 3),
                    "emphasis": emphasis,
                }
            )
            cursor += step

    edl = fx.compile_j_cut_edl(scenes)
    vacuum_windows = [
        tuple(item["vacuum_mute_window_s"])
        for item in edl
        if item["vacuum_mute_window_s"]
    ]
    lowpass_windows = [(edl[2]["video_in_s"], edl[2]["video_out_s"])]
    sfx_delays_ms = [int(item["sfx_trigger_s"] * 1000) for item in edl[:4]]

    return {
        "meta": {
            "raw_prompt": prompt,
            "topic": topic,
            "preset": preset,
            "archetype_key": arch_key,
            "archetype_name": arch["name"],
            "style_pack": arch["style_pack"],
            "fonts": arch["fonts"],
            "primary_backend": arch["backend"],
            "tonal_contrast": arch["tonal_contrast"],
            "final_realization": final_realization,
            "total_duration_s": round(sum(durs), 2),
        },
        "hooks": hooks,
        "script": {
            "title": f"{topic.title()} — Surgical Media Blueprint",
            "format_preset": preset,
            "style_pack": arch["style_pack"],
            "visual_anchor": visual_anchor,
            "final_realization": final_realization,
            "tonal_contrast": arch["tonal_contrast"],
            "scenes": scenes,
        },
        "storyboard": {
            "preset": preset,
            "width": spec["width"],
            "height": spec["height"],
            "safe_box": list(spec["safe_box"]),
            "style_pack": arch["style_pack"],
            "optical_finish": {
                "halation_filter": fx.build_halation_filter(),
                "whip_pan_sample": fx.build_whip_pan_filter(
                    offset_s=max(0.5, durs[0] + durs[1] - 0.22)
                ),
                "audio_mix_filter": fx.build_dramatic_audio_mix_filter(
                    lowpass_windows=lowpass_windows,
                    vacuum_windows=vacuum_windows,
                    sfx_delays_ms=sfx_delays_ms,
                ),
            },
            "scenes": scenes,
        },
        "edl": edl,
        "ass_captions": fx.generate_kinetic_ass(
            word_timings,
            width=spec["width"],
            height=spec["height"],
            safe_box=spec["safe_box"],
            accent_hex=arch["accent_hex"],
        ),
    }


def write_production_bundle(
    blueprint: dict[str, Any],
    out_dir: Path,
    *,
    with_sfx: bool = False,
) -> dict[str, Path]:
    """Write all production artifacts to ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    script_p = out_dir / "script.json"
    script_p.write_text(json.dumps(blueprint["script"], indent=2), encoding="utf-8")
    paths["script"] = script_p

    board_p = out_dir / "storyboard.json"
    board_p.write_text(json.dumps(blueprint["storyboard"], indent=2), encoding="utf-8")
    paths["storyboard"] = board_p

    edl_p = out_dir / "timeline_edl.json"
    edl_p.write_text(json.dumps(blueprint["edl"], indent=2), encoding="utf-8")
    paths["edl"] = edl_p

    ass_p = out_dir / "captions.ass"
    ass_p.write_text(blueprint["ass_captions"], encoding="utf-8")
    paths["captions"] = ass_p

    meta = blueprint["meta"]
    hook_rows = "\n".join(
        f"| **{h['lever']}** | {h['spoken']} | `{h['muted_overlay']}` | {h['score']} |"
        for h in blueprint["hooks"]
    )
    treat_md = (
        f"# Production Treatment: {meta['topic'].title()}\n\n"
        f"- **Archetype:** {meta['archetype_name']} (`{meta['style_pack']}`)\n"
        f"- **Primary Backend:** `{meta['primary_backend']}` | **Fonts:** `{', '.join(meta['fonts'])}`\n"
        f"- **Tonal Contrast Rule:** {meta['tonal_contrast']}\n"
        f"- **Backward-Written Final Realization:** {meta['final_realization']}\n"
        f"- **Estimated Runtime:** `{meta['total_duration_s']}s` (`{meta['preset']}`)\n\n"
        f"## 5-Lever Hook Forge\n\n"
        f"| Lever | Spoken Hook (<=2.5s) | Muted Frame-1 Overlay | Est. Pull |\n"
        f"| :--- | :--- | :--- | :---: |\n"
        f"{hook_rows}\n"
    )
    treat_p = out_dir / "production_treatment.md"
    treat_p.write_text(treat_md, encoding="utf-8")
    paths["treatment"] = treat_p

    if with_sfx:
        sfx_dir = out_dir / "sfx"
        fx.synthesize_sfx_pack_stdlib(sfx_dir)
        paths["sfx_dir"] = sfx_dir

    # Persist the self-gate so the bundle is reproducible without rerunning the
    # director; `main` re-evaluates for the console summary/exit code.
    report = gate.evaluate(
        script_path=script_p,
        storyboard_path=board_p,
        video_path=None,
        preset=str(meta["preset"]),
    )
    report_p = out_dir / "gate_report.json"
    report_p.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    paths["gate_report"] = report_p

    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compile any basic user prompt into a Surgical Media v3.3 Entertainment Blueprint."
    )
    parser.add_argument(
        "prompt", type=str, help="Raw user video prompt (even 3-5 words)"
    )
    parser.add_argument(
        "--preset",
        choices=sorted(gate.PRESET_SPECS.keys()),
        default="shorts_9x16",
        help="Target format preset (default: shorts_9x16)",
    )
    parser.add_argument(
        "--archetype",
        choices=sorted(ARCHETYPES.keys()),
        default=None,
        help="Optional explicit archetype override",
    )
    parser.add_argument(
        "--out-dir", type=Path, required=True, help="Output bundle directory"
    )
    parser.add_argument(
        "--with-sfx",
        action="store_true",
        help="Also synthesize the seven-file pure-stdlib procedural SFX WAV pack",
    )
    parser.add_argument(
        "--json", action="store_true", dest="as_json", help="Emit JSON summary"
    )
    args = parser.parse_args(argv)

    blueprint = compile_blueprint(
        args.prompt,
        preset=args.preset,
        archetype_override=args.archetype,
    )
    written = write_production_bundle(blueprint, args.out_dir, with_sfx=args.with_sfx)
    report: GateReport = gate.evaluate(
        script_path=written["script"],
        storyboard_path=written["storyboard"],
        video_path=None,
        preset=args.preset,
    )

    if args.as_json:
        print(
            json.dumps(
                {
                    "meta": blueprint["meta"],
                    "files": {key: str(path) for key, path in written.items()},
                    "gate": report.to_dict(),
                },
                indent=2,
            )
        )
    else:
        print(f"Compiled Surgical Media v3.3 bundle -> {args.out_dir}")
        for key, path in written.items():
            print(f"  - {key}: {path}")
        print("\n" + gate.format_markdown(report))
    return int(report.exit_code)


if __name__ == "__main__":
    sys.exit(main())
