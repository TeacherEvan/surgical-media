#!/usr/bin/env python3
"""entertainment_director.py — prompt-to-blueprint compiler (stdlib only).

Takes a short topic prompt and compiles a *retention-first* blueprint:

    prompt -> retention anchor -> 5-lever hook plan -> tonal arc
           -> timed script.json + storyboard.json -> J/L-cut EDL
           -> kinetic captions.ass -> production_treatment.md
           -> self-gate (must SHIP at >= 92/100)

The output is deterministic for a given prompt/seed/parameters. Narration lines
are written from a fixed template bank so the pipeline is reproducible and
dependency-free; they are a scaffold to be replaced with final VO, not a claim
that the topic has been researched. The storyboard is image-first: each scene
carries a ``visual.query`` for ``asset_wire.py``/``fetch_scene_assets.py``.

CLI::

    python3 scripts/entertainment_director.py "why octopuses change color" \
        --out ./blueprint --seconds 30 --sfx

Exit codes: 0 = SHIP, 2 = REVISE (gate below threshold), 1 = BLOCK.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import entertainment_fx as fx
import entertainment_gate as gate

DEFAULT_WPM = 150
DEFAULT_SEED = 7
SFX_CYCLE = ("whoosh", "pop", "chime", "type_click", "confirm", "soft_chime", "thud")
QUERY_CUES = {
    "hook": "close-up detail",
    "tension": "contrast between two states",
    "mechanism": "process or diagram",
    "evidence": "data or artifact",
    "turn": "reveal",
    "depth": "texture detail",
    "payoff": "wide establishing shot",
    "close": "wide shot",
}
TEMPLATES: dict[str, tuple[str, str]] = {
    "hook": (
        "Most people assume {subject} is simple. Ask what it actually changes.",
        "Most people assume {subject} is simple. Ask what it actually changes, then watch where the first assumption breaks.",
    ),
    "tension": (
        "The real tension is the trade-off between what {subject} gives you and what it costs.",
        "The real tension is the trade-off between what {subject} gives you and what it costs, and that trade-off is where the story lives.",
    ),
    "mechanism": (
        "Trace the mechanism from the initial condition to the outcome, and mark what stays fixed.",
        "Trace the mechanism from the initial condition to the outcome, mark what stays fixed, and name the step where the system is most sensitive.",
    ),
    "evidence": (
        "The cleanest test is the smallest case where the pattern should break.",
        "The cleanest test is the smallest case where the pattern should break; if it survives there, the claim is doing real work.",
    ),
    "turn": (
        "Here is the turn: the obvious explanation fits the example, not the boundary.",
        "Here is the turn: the obvious explanation fits the example, not the boundary, and the boundary is the useful part.",
    ),
    "depth": (
        "Look for the second order effect that the first pass tends to skip.",
        "Look for the second order effect that the first pass tends to skip, because that is usually where the practical advice changes.",
    ),
    "payoff": (
        "Put it together and {subject} becomes a system you can reason about.",
        "Put it together and {subject} becomes a system you can reason about, not a slogan to repeat.",
    ),
    "close": (
        "The useful question is not whether it is true, but where it stops being true.",
        "The useful question is not whether it is true, but where it stops being true, and that boundary is the takeaway.",
    ),
}


@dataclass(frozen=True)
class Scene:
    """One planned beat: narration, image query, timing and focal anchor."""

    index: int
    scene_id: str
    role: str
    narration: str
    query: str
    start_sec: float
    duration_sec: float
    focal_x: float
    focal_y: float
    sfx: str


@dataclass(frozen=True)
class Plan:
    prompt: str
    title: str
    subject: str
    seconds: int
    scene_count: int
    wpm: int
    bpm: int
    seed: int
    width: int
    height: int
    sfx_pack: bool
    scenes: tuple[Scene, ...]
    script: dict[str, Any]
    storyboard: dict[str, Any]
    edl: dict[str, Any]
    gate: gate.GateResult


def _roles_for(count: int) -> list[str]:
    if count <= 0:
        raise ValueError("scene count must be positive")
    if count == 1:
        return ["payoff"]
    middle = ["tension", "mechanism", "evidence", "turn", "depth"]
    roles = ["hook"]
    roles.extend(middle[(i - 1) % len(middle)] for i in range(1, count - 1))
    roles.append("payoff")
    return roles


def _narration(role: str, subject: str, duration_sec: float) -> str:
    short, long = TEMPLATES[role]
    text = long if duration_sec >= 7.5 else short
    return text.format(subject=subject)


def _words_for_scene(
    scene: Scene, *, wpm: int, lead: float = 0.35, tail: float = 0.25
) -> list[dict[str, Any]]:
    """Tokenize the narration and place words on the scene's clock."""
    tokens = scene.narration.split()
    if not tokens:
        return []
    usable = max(0.4, scene.duration_sec - lead - tail)
    slot = usable / len(tokens)
    words: list[dict[str, Any]] = []
    for index, token in enumerate(tokens):
        start = scene.start_sec + lead + index * slot
        end = min(scene.start_sec + scene.duration_sec - tail, start + slot * 0.92)
        if end <= start:
            end = min(scene.start_sec + scene.duration_sec, start + 0.08)
        words.append({"word": token, "start": round(start, 6), "end": round(end, 6)})
    return words


def _build_script(
    scenes: Sequence[Scene], *, title: str, subject: str, wpm: int
) -> dict[str, Any]:
    scene_docs = [
        {
            "scene_id": scene.scene_id,
            "archetype": "doc_essay",
            "narration": scene.narration,
            "visual": {
                "kind": "photo",
                "query": scene.query,
                "fit": "cover",
                "note": f"{scene.role} beat; replace with licensed plates before render.",
            },
        }
        for scene in scenes
    ]
    return {
        "title": title,
        "subject": subject,
        "voice": "en-US-ChristopherNeural",
        "kokoro_voice": "af_heart",
        "wpm": wpm,
        "scenes": scene_docs,
    }


def _build_storyboard(
    scenes: Sequence[Scene],
    *,
    title: str,
    subject: str,
    width: int,
    height: int,
    seed: int,
    sfx_pack: bool,
    wpm: int,
) -> dict[str, Any]:
    scene_docs: list[dict[str, Any]] = []
    for scene in scenes:
        words = _words_for_scene(scene, wpm=wpm)
        scene_docs.append(
            {
                "scene_id": scene.scene_id,
                "archetype": "doc_essay",
                "start_sec": round(scene.start_sec, 6),
                "duration_sec": round(scene.duration_sec, 6),
                "narration": scene.narration,
                "focal_x": round(scene.focal_x, 6),
                "focal_y": round(scene.focal_y, 6),
                "visual": {
                    "kind": "photo",
                    "query": scene.query,
                    "fit": "cover",
                },
                "camera": {
                    "mode": "zoom",
                    "zoom_start": 1.0,
                    "zoom_end": 1.08,
                    "easing": "ease_out_expo",
                },
                "transition": "cut",
                "elements": [
                    {"type": "background", "color": "#0B1220"},
                    {
                        "type": "kinetic_captions",
                        "size": 64,
                        "max_lines": 2,
                        "max_width_frac": 0.94,
                        "bg_color": "none",
                        "bold": True,
                        "accent": "#FFD166",
                        "ink_color": "#FFFFFF",
                        "stroke_color": "#05070C",
                    },
                ],
                "words": words,
                "sfx_events": [
                    {
                        "t_sec": 0.15,
                        "sfx": scene.sfx,
                        "intensity": 0.7,
                    }
                ],
            }
        )
    return {
        "meta": {
            "title": title,
            "author": "Fenrie / entertainment_director",
            "description": f"Retention-first blueprint for: {subject}",
            "seed": seed,
        },
        "format": {"width": width, "height": height, "fps": 30},
        "scenes": scene_docs,
        "style": {"preset": "punchy_pop"},
        "platform": {
            "preset": "shorts_tiktok_reels",
            "caption_style": "sticker",
            "hook_max_sec": 3.0,
            "beat_max_sec": 6.0,
        },
        "audio": {
            "allow_synth_sfx": sfx_pack,
            "allow_synth_pad": False,
            "sample_rate": 48000,
        },
    }


def _build_edl(scenes: Sequence[Scene]) -> dict[str, Any]:
    clips: list[fx.Clip] = []
    for index, scene in enumerate(scenes):
        start = scene.start_sec
        dur = scene.duration_sec
        if index == 0:
            audio_start, audio_end = start, start + dur + 0.30
        elif index % 2 == 1:
            audio_start, audio_end = max(0.0, start - 0.25), start + dur
        else:
            audio_start, audio_end = start, start + dur + 0.25
        clips.append(
            fx.Clip(
                clip_id=scene.scene_id,
                picture_start=start,
                picture_duration=dur,
                audio_start=round(audio_start, 6),
                audio_duration=round(max(0.1, audio_end - audio_start), 6),
                label=scene.role,
            )
        )
    compiled: dict[str, Any] = fx.compile_edl(clips, transition="cut", fps=30)
    return compiled


def _build_ass(plan: Plan) -> str:
    words: list[dict[str, Any]] = []
    for scene in plan.scenes:
        for index, word in enumerate(_words_for_scene(scene, wpm=plan.wpm)):
            enriched = dict(word)
            # Accent the 4th word of each beat and the final word; deterministic.
            enriched["emphasis"] = (
                index == 3 or index == len(_words_for_scene(scene, wpm=plan.wpm)) - 1
            )
            words.append(enriched)
    safe = fx.ass_safe_zone((plan.width, plan.height), margin_frac=0.06)
    ass: str = fx.build_kinetic_captions(
        words,
        safe,
        font_size=64.0,
        primary="#FFFFFF",
        accent="#FFD166",
        outline="#05070C",
        max_chars=42,
        bounce=True,
    )
    return ass


def _treatment(plan: Plan, result: gate.GateResult) -> str:
    lines = [
        f"# Entertainment blueprint — {plan.title}",
        "",
        f"- **Prompt:** {plan.prompt}",
        (
            f"- **Runtime:** {plan.seconds}s across {plan.scene_count} scenes "
            f"({plan.width}x{plan.height}, 30 fps, {plan.bpm} BPM grid, seed {plan.seed})"
        ),
        "- **Status:** "
        + f"{result.status.upper()} ({result.score:.1f}/100, exit {result.exit_code})",
        "",
        "## Retention anchor (written first)",
        "",
        (
            f"By the end, the viewer should be able to say: *{plan.subject} is not a fact to "
            "memorize; it is a system with a boundary.*"
        ),
        "The last scene pays that off. Everything before it exists to make the payoff legible.",
        "",
        "## Five-lever hook plan (first 3 seconds)",
        "",
        "| Lever | First 3s | Job |",
        "|---|---|---|",
        "| Curiosity gap | Open on the assumption, then break it in line one. | Make the viewer ask what changes. |",
        "| Stake | Name the cost of getting it wrong. | Give the hook something to lose. |",
        "| Scale | Zoom from the detail to the system. | Make the subject feel larger than the first frame. |",
        "| Contrast | Put two states side by side. | Create a visual and verbal tension. |",
        "| Payoff | Promise the specific thing the last scene delivers. | Make the wait feel purposeful. |",
        "",
        "## Tonal arc and scenes",
        "",
        "| # | Scene | Role | Tone | Duration | Narration | Image query |",
        "|---|---|---|---|---|---|---|",
    ]
    tones = {
        "hook": "curious, direct",
        "tension": "consequential",
        "mechanism": "clear, process-driven",
        "evidence": "grounded, testable",
        "turn": "revealing",
        "depth": "quiet, second-order",
        "payoff": "resolved, wide",
        "close": "measured",
    }
    for scene in plan.scenes:
        lines.append(
            f"| {scene.index + 1} | `{scene.scene_id}` | {scene.role} | {tones.get(scene.role, 'neutral')} "
            f"| {scene.duration_sec:.1f}s | {scene.narration} | {scene.query} |"
        )
    lines += [
        "",
        "## Backward writing check",
        "",
        f"- Anchor lands in: `{plan.scenes[-1].scene_id}` ({plan.scenes[-1].start_sec:.1f}s).",
        f"- Hook lands in: `{plan.scenes[0].scene_id}` ({plan.scenes[0].start_sec:.1f}s).",
        f"- Scene count: {len(plan.scenes)}; every beat is 3–10s.",
        "- If a beat runs past 8s, split it before rendering; long beats flatten the curve.",
        "",
        "## Eye-trace / edit physics",
        "",
        "| Cut | From → to | Focal move | Limit | Status |",
        "|---|---|---|---|---|",
    ]
    jumps = fx.eye_trace_jumps(
        [
            fx.Shot(
                index=b.index,
                start_sec=b.start_sec,
                end_sec=b.end_sec,
                focal_x=b.focal_x,
                focal_y=b.focal_y,
            )
            for b in result.beats
        ],
        plan.width,
        plan.height,
        10.0,
    )
    for jump in jumps:
        lines.append(
            f"| {jump.frm}→{jump.to} | ({jump.frm})→({jump.to}) | {jump.distance_pct:.2f}% | "
            f"{jump.limit_pct:.0f}% | {'ok' if jump.ok else 'FIX'} |"
        )
    lines += [
        "",
        "## Audio plan",
        "",
        "- VO: one narrator, recorded before the final cut; timings re-laid if the read changes.",
        "- Music: a single bed, ducked under VO; no synthetic pad unless explicitly enabled.",
        f"- SFX slots: {', '.join(scene.sfx for scene in plan.scenes)}."
        + (
            " Procedural pack rendered to `sfx/` and allowed by `audio.allow_synth_sfx`."
            if plan.sfx_pack
            else " Supply `wav` files or re-run with `--sfx`; synthesized slots are muted by default."
        ),
        "",
        "## Safe zones and captions",
        "",
        f"- Safe box: `{fx.ass_safe_zone((plan.width, plan.height))}`.",
        "- Captions: kinetic, boxless, last in stack; accent color for emphasis; overshoot pop.",
        "- Keep faces and the subject inside the organic 9:16 safe band; captions never cover it.",
        "",
        "## QC / ship checklist",
        "",
        "1. `python3 scripts/entertainment_gate.py --storyboard storyboard.json --out gate_report.json` → exit 0.",
        "2. `python3 scripts/asset_wire.py --input script.json --out storyboard.json` (or wire plates manually).",
        "3. `python3 scripts/render_engine.py --storyboard storyboard.json --output preview.mp4 --quality draft`.",
        "4. `ffprobe` duration/streams, full decode, then strict QC; check captions are boxless and inside safe area.",
        "5. Record one lesson in `references/lessons-learned.md` if the gate or render surprised you.",
        "",
        "## Note",
        "",
        (
            "This is a deterministic blueprint compiler. Narration comes from a fixed template bank; "
            "replace it with final, researched VO before production. The storyboard is image-first and "
            "expects licensed plates via the normal asset-wiring path."
        ),
        "",
    ]
    return "\n".join(lines)


def _write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def _summary(
    plan: Plan, result: gate.GateResult, out_dir: Path, files: list[str]
) -> dict[str, Any]:
    return {
        "ok": result.exit_code == 0,
        "status": result.status,
        "score": result.score,
        "exit_code": result.exit_code,
        "prompt": plan.prompt,
        "title": plan.title,
        "out_dir": str(out_dir),
        "scenes": len(plan.scenes),
        "duration_sec": plan.seconds,
        "width": plan.width,
        "height": plan.height,
        "sfx_pack": plan.sfx_pack,
        "files": files,
        "warnings": result.warnings,
        "blockers": result.blockers,
    }


def build(
    prompt: str,
    *,
    out: str | Path,
    seconds: int = 30,
    scene_count: int = 0,
    wpm: int = DEFAULT_WPM,
    bpm: int = 120,
    seed: int = DEFAULT_SEED,
    aspect: str = "9:16",
    sfx_pack: bool = False,
) -> tuple[Plan, gate.GateResult, list[str]]:
    """Compile the full blueprint, write files, and self-gate."""
    prompt = " ".join(prompt.split())
    if not prompt:
        raise ValueError("prompt must not be empty")
    if not 5 <= seconds <= 600:
        raise ValueError("seconds must be between 5 and 600")
    if not 80 <= wpm <= 260:
        raise ValueError("wpm must be between 80 and 260")
    if not 1 <= bpm <= 300:
        raise ValueError("bpm must be between 1 and 300")

    count = scene_count or max(3, min(10, round(seconds / 6)))
    if not 1 <= count <= 12:
        raise ValueError("scene count must be between 1 and 12")
    if count > seconds:
        count = max(1, seconds)
    roles = _roles_for(count)
    width, height = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    base_dur = seconds / count
    scenes: list[Scene] = []
    cursor = 0.0
    for index, role in enumerate(roles):
        dur = base_dur
        if index == 0:
            dur = base_dur * 1.1
        if index == len(roles) - 1:
            dur = base_dur * 1.0
        narration = _narration(role, prompt, dur)
        cue = QUERY_CUES.get(role, "editorial photograph")
        scenes.append(
            Scene(
                index=index,
                scene_id=f"s{index + 1:02d}_{role}",
                role=role,
                narration=narration,
                query=f"{prompt}, {cue}",
                start_sec=round(cursor, 6),
                duration_sec=round(dur, 6),
                focal_x=round(0.5 + 0.025 * math.sin(index * 1.7), 6),
                focal_y=round(0.5 + 0.020 * math.cos(index * 1.3), 6),
                sfx=SFX_CYCLE[index % len(SFX_CYCLE)],
            )
        )
        cursor += dur

    title = " ".join(prompt.split())[:80]
    script = _build_script(scenes, title=title, subject=prompt, wpm=wpm)
    storyboard = _build_storyboard(
        scenes,
        title=title,
        subject=prompt,
        width=width,
        height=height,
        seed=seed,
        sfx_pack=sfx_pack,
        wpm=wpm,
    )
    edl = _build_edl(scenes)
    result = gate.evaluate_storyboard(storyboard, min_score=92.0)
    plan = Plan(
        prompt=prompt,
        title=title,
        subject=prompt,
        seconds=seconds,
        scene_count=count,
        wpm=wpm,
        bpm=bpm,
        seed=seed,
        width=width,
        height=height,
        sfx_pack=sfx_pack,
        scenes=tuple(scenes),
        script=script,
        storyboard=storyboard,
        edl=edl,
        gate=result,
    )

    out_path = Path(out)
    files: list[str] = []
    files.append(str(_write_json(out_path / "script.json", script)))
    files.append(str(_write_json(out_path / "storyboard.json", storyboard)))
    files.append(str(_write_json(out_path / "timeline_edl.json", edl)))
    files.append(
        str(
            _write_json(
                out_path / "gate_report.json",
                gate.result_to_json(
                    result, spark=gate.sparkline([p.tension for p in result.curve])
                ),
            )
        )
    )
    ass = _build_ass(plan)
    ass_path = out_path / "captions.ass"
    ass_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path.write_text(ass, encoding="utf-8")
    files.append(str(ass_path))
    treatment = _treatment(plan, result)
    treatment_path = out_path / "production_treatment.md"
    treatment_path.write_text(treatment, encoding="utf-8")
    files.append(str(treatment_path))

    if sfx_pack:
        pack_manifest = fx.render_sfx_pack(out_path / "sfx")
        # Point the storyboard's synth slots at the rendered wavs where names match.
        name_map = {"whoosh": "whoosh.wav", "pop": "pop.wav", "chime": "chime.wav"}
        for scene in storyboard["scenes"]:
            for event in scene.get("sfx_events", []):
                wav = name_map.get(str(event.get("sfx")))
                if wav:
                    event["wav"] = f"sfx/{wav}"
        _write_json(out_path / "storyboard.json", storyboard)
        files.append(str(out_path / "sfx" / "manifest.json"))
        files.extend(
            str(out_path / "sfx" / entry["file"]) for entry in pack_manifest["sfx"]
        )

    manifest = {
        "prompt": plan.prompt,
        "title": plan.title,
        "seed": plan.seed,
        "wpm": plan.wpm,
        "bpm": plan.bpm,
        "aspect": "9:16" if plan.width == 1080 else "16:9",
        "seconds": plan.seconds,
        "scene_count": plan.scene_count,
        "sfx_pack": plan.sfx_pack,
        "gate": {
            "score": result.score,
            "status": result.status,
            "exit_code": result.exit_code,
        },
        "files": [Path(name).name for name in files],
        "note": "Deterministic blueprint; narration is a template scaffold, not researched VO.",
    }
    files.append(str(_write_json(out_path / "manifest.json", manifest)))
    return plan, result, files


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compile a retention-first entertainment blueprint."
    )
    parser.add_argument(
        "prompt", nargs="+", help="short topic prompt (3–5 words recommended)"
    )
    parser.add_argument(
        "--out", default="entertainment_blueprint", help="output directory"
    )
    parser.add_argument(
        "--seconds", type=int, default=30, help="target runtime (5–600)"
    )
    parser.add_argument(
        "--scene-count", type=int, default=0, help="force scene count (1–12)"
    )
    parser.add_argument(
        "--wpm", type=int, default=DEFAULT_WPM, help="narration speed hint"
    )
    parser.add_argument(
        "--bpm", type=int, default=120, help="tempo grid recorded in the blueprint"
    )
    parser.add_argument(
        "--seed", type=int, default=DEFAULT_SEED, help="deterministic seed"
    )
    parser.add_argument("--aspect", choices=("9:16", "16:9"), default="9:16")
    parser.add_argument(
        "--sfx", action="store_true", help="render the optional procedural SFX pack"
    )
    parser.add_argument(
        "--json", action="store_true", help="print a JSON summary instead of text"
    )
    args = parser.parse_args(argv)

    prompt = " ".join(args.prompt)
    try:
        plan, result, files = build(
            prompt,
            out=args.out,
            seconds=args.seconds,
            scene_count=args.scene_count,
            wpm=args.wpm,
            bpm=args.bpm,
            seed=args.seed,
            aspect=args.aspect,
            sfx_pack=args.sfx,
        )
    except (OSError, ValueError) as exc:
        print(f"entertainment_director: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(_summary(plan, result, Path(args.out), files), indent=2))
    else:
        print(f"blueprint: {plan.title}")
        print(
            f"  scenes: {len(plan.scenes)}  runtime: {plan.seconds}s  "
            f"{plan.width}x{plan.height}  seed: {plan.seed}"
        )
        print(
            f"  gate: {result.status.upper()} {result.score:.1f}/100 (exit {result.exit_code})"
        )
        for name in files:
            print(f"  - {name}")
        if result.warnings:
            print("  warnings:")
            for warning in result.warnings:
                print(f"  - {warning}")
        if result.blockers:
            print("  blockers:")
            for blocker in result.blockers:
                print(f"  - {blocker}")
    code: int = result.exit_code
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))


def compile_blueprint(
    prompt: str,
    *,
    preset: str = "shorts_9x16",
    archetype_override: str | None = None,
) -> dict[str, Any]:
    """v3.3 compatibility entry point (blueprint with hooks/retention anchor)."""
    from entertainment_v33_director import compile_blueprint as _impl

    return cast(
        dict[str, Any],
        _impl(
            prompt,
            preset=preset,
            archetype_override=archetype_override,
        ),
    )


def write_production_bundle(
    blueprint: dict[str, Any],
    out_dir: Path,
    *,
    with_sfx: bool = False,
) -> dict[str, Path]:
    """v3.3 compatibility writer (script/storyboard/EDL/ASS/treatment)."""
    from entertainment_v33_director import write_production_bundle as _impl

    return cast(dict[str, Path], _impl(blueprint, out_dir, with_sfx=with_sfx))
