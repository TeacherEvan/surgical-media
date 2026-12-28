#!/usr/bin/env python3
"""production_check — audit a surgical-media project against the production protocol.

The production protocol (references/production-protocol.md) is what separated the
OpenCode-run projects from a one-pass render: gates run repeatedly, every
narration beat carries its own timed plate, the review contact sheet exists, and
credits travel with the plates. This gate verifies the artefacts a finished
project must carry so those steps cannot be skipped silently.

Checks:
  1. preflight     — a preflight*.json with ok=true exists
  2. relevance     — a relevance*.json with ok=true exists
  3. qc            — a qc_report*.json with ok=true exists
  4. beat_sync     — long narration scenes carry >=2 plates with distinct start_sec
  5. delivery      — at least --min-formats distinct rendered video formats exist
  6. review        — a contact / sample sheet exists (visual review happened)
  7. credits       — CREDITS.md or credits.json exists

Exit codes: 0 pass, 3 fail.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

_REVIEW_SHEET_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"})


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as fh:
        tmp_path = Path(fh.name)
        try:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
    os.replace(tmp_path, path)


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val or default)
    except (TypeError, ValueError):
        return default


def _file_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _any_ok_json(root: Path, pattern: str) -> tuple[bool, str]:
    """True when at least one file matching pattern parses to a dict with ok=true."""
    hits = sorted(root.glob(pattern))
    if not hits:
        return False, f"no {pattern} found"
    good: list[str] = []
    bad: list[str] = []
    for path in hits:
        data = _load_json(path)
        if isinstance(data, dict) and data.get("ok") is True:
            good.append(path.name)
        else:
            bad.append(path.name)
    if good:
        return True, f"ok: {', '.join(good)}"
    return False, f"not ok: {', '.join(bad)}"


def _find_board(root: Path) -> Path | None:
    """Pick the most final board available in the project (synced > styled > other)."""
    for pattern in (
        "storyboard.synced.json",
        "board.synced.json",
        "*synced*.json",
        "storyboard.styled.json",
        "storyboard*.json",
        "board*.json",
    ):
        hits = sorted(root.glob(pattern))
        keep = [
            p
            for p in hits
            if p.name
            not in {
                "sync_report.json",
                "preflight.json",
                "relevance.json",
                "qc_report.json",
            }
            and not p.name.startswith(("preflight", "relevance", "qc_report"))
        ]
        if keep:
            return keep[-1]
    return None


def _beat_sync(root: Path, min_long_sec: float, min_words: int) -> tuple[bool, str]:
    board = _find_board(root)
    if board is None:
        return False, "no storyboard/board JSON found"
    data = _load_json(board)
    if not isinstance(data, dict) or not isinstance(data.get("scenes"), list):
        return False, f"{board.name}: unreadable board"
    if not data["scenes"]:
        return False, f"{board.name}: board has no scenes"
    long_scenes = 0
    plated_scenes = 0
    thin: list[str] = []
    for scene in data["scenes"]:
        if not isinstance(scene, dict):
            continue
        elements = scene.get("elements")
        el_list = elements if isinstance(elements, list) else []
        starts = sorted(
            {
                round(_safe_float(el.get("start_sec")), 3)
                for el in el_list
                if isinstance(el, dict) and el.get("type") == "image"
            }
        )
        if starts:
            plated_scenes += 1
        dur = _safe_float(scene.get("duration_sec"))
        raw_words = scene.get("words")
        words: list[Any] = raw_words if isinstance(raw_words, list) else []
        if dur < min_long_sec or len(words) < min_words:
            continue
        long_scenes += 1
        if len(starts) < 2:
            thin.append(str(scene.get("scene_id", "?")))
    if long_scenes == 0:
        if plated_scenes > 0:
            return (
                True,
                f"{board.name}: {len(data['scenes'])} short scene(s) (< {min_long_sec:g}s), {plated_scenes} plated",
            )
        return False, f"{board.name}: no plated scenes to verify"
    if thin:
        return (
            False,
            f"{board.name}: {len(thin)} long scene(s) with one plate: {', '.join(thin)}",
        )
    return True, f"{board.name}: {long_scenes} long scenes carry timed plates"


def _video_formats(root: Path) -> tuple[int, list[str]]:
    """Count distinct rendered video formats among the project's mp4 exports."""
    files = [
        p
        for p in sorted(root.rglob("*.mp4"))
        if not any(part.startswith(".") for part in p.relative_to(root).parts)
        and "_work" not in p.as_posix()
        and _file_size(p) > 100_000
    ]
    if not files:
        return 0, []
    resolutions: set[str] = set()
    names: list[str] = []
    for path in files:
        label = path.name
        try:
            proc = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height",
                    "-of",
                    "csv=p=0:s=x",
                    str(path),
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            size = proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else ""
        except (OSError, subprocess.SubprocessError, IndexError):
            size = ""
        if size and "x" in size:
            resolutions.add(size)
            label = f"{path.name} ({size})"
        else:
            resolutions.add(path.stem)
        names.append(label)
    return len(resolutions), names


def _review_sheet(root: Path) -> tuple[bool, str]:
    patterns = (
        "*contact*sheet*",
        "*sample_sheet*",
        "*thumb_sheet*",
        "review/contact*",
        "review/*sheet*",
        "qc_frames*/contact*",
    )
    hits: list[Path] = []
    for pattern in patterns:
        hits.extend(
            p
            for p in sorted(root.glob(pattern))
            if p.is_file()
            and p.suffix.lower() in _REVIEW_SHEET_EXTS
            and _file_size(p) > 0
        )
    if hits:
        return True, f"found {hits[0].name}"
    return False, "no contact/sample sheet found (run contact_sheet.py and look at it)"


def _credits(root: Path) -> tuple[bool, str]:
    for name in ("CREDITS.md", "CREDITS_QC.md", "credits.json", "CREDITS.txt"):
        path = root / name
        try:
            if path.is_file() and path.stat().st_size > 0:
                return True, f"found {name}"
        except OSError:
            continue
    return False, "no CREDITS.md / CREDITS_QC.md / credits.json"


def check_project(root: Path, min_formats: int = 1) -> dict[str, Any]:
    """Return {ok, project, checks:[{check, ok, detail}]} for a project directory."""
    root = Path(root)
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    ok, detail = _any_ok_json(root, "preflight*.json")
    add("preflight", ok, detail)

    ok, detail = _any_ok_json(root, "relevance*.json")
    add("relevance", ok, detail)

    ok, detail = _any_ok_json(root, "qc_report*.json")
    add("qc", ok, detail)

    ok, detail = _beat_sync(root, min_long_sec=5.0, min_words=10)
    add("beat_sync", ok, detail)

    n_formats, names = _video_formats(root)
    add(
        "delivery",
        n_formats >= min_formats,
        f"{n_formats} format(s) (need >= {min_formats}): {', '.join(names[:6])}",
    )

    ok, detail = _review_sheet(root)
    add("review", ok, detail)

    ok, detail = _credits(root)
    add("credits", ok, detail)

    return {"ok": all(c["ok"] for c in checks), "project": str(root), "checks": checks}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit a surgical-media project against the production protocol."
    )
    parser.add_argument("--project", default=".", help="project directory")
    parser.add_argument(
        "--min-formats",
        type=int,
        default=1,
        help="distinct rendered video formats required (use 2+ for news/briefing deliveries)",
    )
    parser.add_argument(
        "--json", dest="json_out", default="", help="write the report JSON here"
    )
    args = parser.parse_args(argv)

    result = check_project(Path(args.project), min_formats=max(1, args.min_formats))
    text = json.dumps(result, indent=2)
    if args.json_out:
        _atomic_write_text(Path(args.json_out), text + "\n")
    print(text)
    for item in result["checks"]:
        print(
            f"production_check: {'PASS' if item['ok'] else 'FAIL'} {item['check']} — {item['detail']}"
        )
    print("production_check: PASS" if result["ok"] else "production_check: FAIL")
    return 0 if result["ok"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
