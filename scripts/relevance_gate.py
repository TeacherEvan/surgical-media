#!/usr/bin/env python3
"""relevance_gate.py — prove every plate on a board belongs to its beat.

``preflight`` only asks whether a scene has *a* subject visual. A round-robin
wire can pass that check while showing PlayStation controllers on a Witcher 4
beat and Geoffrey Rush on a PUBG beat. This gate closes that hole: it matches
each image element's provenance (the ``query``/``title`` recorded by
``fetch_assets.py``) against the beat's own art direction
(``visual.query``, falling back to narration), and fails on untracked or
off-topic plates.

Pure functions + a thin CLI; tests run offline with synthetic data.

    python3 scripts/relevance_gate.py --board storyboard.json \
        --manifest assets/manifest.json --report relevance_report.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "are",
        "but",
        "not",
        "you",
        "all",
        "can",
        "had",
        "her",
        "was",
        "one",
        "our",
        "out",
        "has",
        "have",
        "been",
        "were",
        "they",
        "this",
        "that",
        "with",
        "from",
        "what",
        "when",
        "where",
        "which",
        "their",
        "there",
        "about",
        "into",
        "than",
        "then",
        "them",
        "these",
        "some",
        "would",
        "could",
        "should",
        "will",
        "just",
        "like",
        "over",
        "such",
        "also",
        "more",
        "most",
        "other",
        "only",
        "very",
        "here",
        "how",
        "why",
        "who",
        "its",
        "his",
        "she",
        "him",
        "did",
        "does",
        "doing",
        "during",
        "each",
        "every",
        "both",
        "few",
        "because",
        "until",
        "while",
        "against",
        "between",
        "through",
        "before",
        "after",
        "above",
        "below",
        "again",
        "once",
        "file",
        "photo",
        "image",
        "img",
        "jpg",
        "jpeg",
        "png",
        "webp",
        "unknown",
        "author",
        "untitled",
    }
)
DEFAULT_MIN_OVERLAP = 0.25


def tokens(text: str) -> set[str]:
    """Lowercase content words (len > 2, stopwords stripped)."""
    return {
        t
        for t in _TOKEN_RE.findall(str(text).lower())
        if len(t) > 2 and t not in _STOPWORDS
    }


def scene_tokens(scene: dict[str, Any]) -> set[str]:
    """A beat's expected subject: explicit art direction wins over narration."""
    visual = scene.get("visual")
    visual = visual if isinstance(visual, dict) else {}
    explicit = str(visual.get("query", "")).strip()
    if explicit:
        return tokens(explicit)
    return tokens(str(scene.get("narration", "")))


def asset_tokens(asset: dict[str, Any]) -> set[str]:
    """Provenance recorded at fetch time, not a guess from pixel content."""
    return tokens(
        " ".join(
            str(asset.get(k, "")) for k in ("query", "title", "source_url", "file")
        )
    )


def _basename(path: str) -> str:
    return Path(str(path)).name


def overlap_score(expected: set[str], got: set[str]) -> float:
    """Symmetric overlap; 1.0 identical token sets, 0.0 unrelated."""
    if not expected or not got:
        return 0.0
    return len(expected & got) / min(len(expected), len(got))


def audit(
    board: dict[str, Any],
    manifest: dict[str, Any] | None,
    *,
    min_overlap: float = DEFAULT_MIN_OVERLAP,
) -> dict[str, Any]:
    """Return a JSON-serialisable relevance report for every scene.

    Failure modes: an image element whose file is absent from the manifest
    (license and subject cannot be proven) or whose fetch query does not
    overlap the beat's own query. Reuse counts are reported but do not fail —
    a single hero plate across a handful of beats can be intentional.
    """
    by_rel: dict[str, dict[str, Any]] = {}
    by_name: dict[str, dict[str, Any]] = {}
    if isinstance(manifest, dict):
        for a in manifest.get("assets") or []:
            if isinstance(a, dict) and str(a.get("file", "")).strip():
                rel = Path(str(a["file"])).as_posix().lstrip("./")
                by_rel[rel] = a
                if not rel.startswith("assets/"):
                    by_rel[f"assets/{rel}"] = a
                by_name[_basename(rel)] = a

    scenes = [s for s in board.get("scenes") or [] if isinstance(s, dict)]
    detail: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    src_counts: Counter[str] = Counter()

    for scene in scenes:
        sid = str(scene.get("scene_id", "?"))
        expected = scene_tokens(scene)
        plates = [
            el
            for el in scene.get("elements") or []
            if isinstance(el, dict) and el.get("type") == "image"
        ]
        if not plates:
            detail.append({"scene_id": sid, "plates": 0, "status": "no-images"})
            continue
        worst = 1.0
        for el in plates:
            raw_src = str(el.get("src", ""))
            rel_src = Path(raw_src).as_posix().lstrip("./")
            src = _basename(raw_src)
            src_counts[src] += 1
            asset = by_rel.get(rel_src) or by_name.get(src)
            if asset is None:
                issues.append(
                    {
                        "scene_id": sid,
                        "src": src,
                        "reason": "untracked_plate",
                        "detail": "file not in manifest — license/subject unverifiable",
                    }
                )
                worst = 0.0
                continue
            score = overlap_score(expected, asset_tokens(asset))
            worst = min(worst, score)
            if score < min_overlap:
                vis = scene.get("visual")
                beat_query = vis.get("query", "") if isinstance(vis, dict) else ""
                issues.append(
                    {
                        "scene_id": sid,
                        "src": src,
                        "reason": "off_topic_plate",
                        "detail": (
                            f"query={str(asset.get('query', ''))!r} vs beat="
                            f"{str(beat_query)!r} "
                            f"(overlap {score:.2f} < {min_overlap:.2f})"
                        ),
                    }
                )
        detail.append(
            {
                "scene_id": sid,
                "plates": len(plates),
                "worst_overlap": round(worst, 3),
                "status": "ok" if worst >= min_overlap else "fail",
            }
        )

    reused = [
        {"src": src, "scenes": count}
        for src, count in src_counts.most_common()
        if count > 1
    ]
    return {
        "ok": not issues,
        "issues": issues,
        "scenes": detail,
        "reused_plates": reused,
        "thresholds": {"min_overlap": min_overlap},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--board", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--min-overlap", type=float, default=DEFAULT_MIN_OVERLAP)
    parser.add_argument("--json", dest="json_path", type=Path)
    args = parser.parse_args(argv)

    try:
        board = json.loads(args.board.read_text(encoding="utf-8"))
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        if not isinstance(board, dict) or not isinstance(manifest, dict):
            raise TypeError("expected JSON objects for board and manifest")
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        print(f"relevance_gate: cannot read input: {exc}", file=sys.stderr)
        return 2

    report = audit(board, manifest, min_overlap=args.min_overlap)
    payload = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(payload, encoding="utf-8")
    if args.json_path:
        args.json_path.parent.mkdir(parents=True, exist_ok=True)
        args.json_path.write_text(payload, encoding="utf-8")
    if report["ok"]:
        print(
            f"relevance_gate: PASS — {len(report['scenes'])} beats, "
            f"{len(report['reused_plates'])} reused plate(s)"
        )
        return 0
    print(
        f"relevance_gate: FAIL — {len(report['issues'])} issue(s) across "
        f"{len(report['scenes'])} beats",
        file=sys.stderr,
    )
    for issue in report["issues"][:8]:
        print(
            f"  [{issue['scene_id']}] {issue['src']}: {issue['reason']} — "
            f"{issue['detail']}",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
