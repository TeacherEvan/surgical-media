#!/usr/bin/env python3
"""Narration ↔ visual beat sync for surgical-media storyboards.

Problem this fixes: after ``tts_align`` / ``style_apply`` a scene often carries
one (or two) full-bleed plates across a whole multi-sentence paragraph, so the
viewer stares at a single photo for 10–17 seconds while the narration runs on.
This tool splits every scene's narration into sentence/clause beats using the
word timings already in the board, gives **each beat its own image element**
whose ``start_sec`` lands on the beat's first word, and pulls matching plates
from the asset manifest (attribution included).

The image renderer understands ``start_sec`` (delay in seconds) — it was added
to ``scripts/elements/media.py`` alongside this tool.

Usage:
    python3 scripts/narration_visual_sync.py \
        --board storyboard.styled.json --manifest assets/manifest.json \
        --out storyboard.synced.json --report sync_report.json

Options:
    --max-beat 4.5   no visual may sit unchanged longer than this while words play
    --min-beat 1.5   shorter beats are merged into their neighbour
    --dry-run        print the plan, write nothing
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

JsonDict = dict[str, Any]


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


SENTENCE_END = (".", "!", "?", "…")
CLAUSE_END = (",", ";", ":", "—", "–")
_STOP = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "were",
    "was",
    "has",
    "have",
    "had",
    "are",
    "but",
    "not",
    "you",
    "your",
    "his",
    "her",
    "they",
    "their",
    "its",
    "our",
    "out",
    "over",
    "into",
    "after",
    "before",
    "about",
    "more",
    "than",
    "then",
    "also",
    "will",
    "would",
    "could",
    "should",
    "said",
    "says",
    "one",
    "two",
    "three",
    "new",
    "now",
    "who",
    "what",
    "when",
    "where",
    "while",
    "there",
    "here",
    "been",
    "being",
    "just",
    "like",
    "how",
    "why",
}


# ---------------------------------------------------------------------------
# text helpers
# ---------------------------------------------------------------------------
def tokens(text: object) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", str(text).lower())) - _STOP


def clean_word(word: object) -> str:
    s = str(word).strip().strip("\"'“”‘’()[]").rstrip(",;:.!?…—–")
    if s.lower().endswith(("'s", "’s")):
        s = s[:-2]
    return s


def _is_sentence_end(word: object) -> bool:
    return str(word).strip().rstrip("\"'”’)]").endswith(SENTENCE_END)


def _is_clause_end(word: object) -> bool:
    return str(word).strip().rstrip("\"'”’)]").endswith(CLAUSE_END)


def _split_long(words: list[JsonDict], max_beat: float) -> list[list[JsonDict]]:
    """Split a run of words at clause punctuation when it exceeds max_beat."""
    out: list[list[JsonDict]] = []
    cur = list(words)
    guard = 0
    while cur and guard < 64:
        guard += 1
        span = float(cur[-1]["end"]) - float(cur[0]["start"])
        if span <= max_beat or len(cur) < 4:
            out.append(cur)
            return out
        mid = span / 2.0
        cands = [
            i for i, w in enumerate(cur[:-1], 1) if _is_clause_end(w.get("word", ""))
        ]
        if not cands:
            cands = [len(cur) // 2]
        pick = min(
            cands,
            key=lambda i: abs(
                (float(cur[i - 1]["end"]) - float(cur[0]["start"])) - mid
            ),
        )
        out.append(cur[:pick])
        cur = cur[pick:]
    if cur:
        out.append(cur)
    return out


def _anchor_split(words: list[JsonDict], anchors: set[str]) -> list[list[JsonDict]]:
    """Split a run of words when one of them names an asset (a mention anchor)."""
    if not anchors or len(words) < 2:
        return [words]
    out: list[list[JsonDict]] = []
    cur: list[JsonDict] = []
    for i, w in enumerate(words):
        tok = clean_word(w.get("word", "")).lower()
        if i > 0 and tok in anchors:
            if cur:
                out.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        out.append(cur)
    return out


def split_beats(
    words: list[JsonDict] | None,
    duration: float,
    max_beat: float = 4.5,
    min_beat: float = 1.5,
    anchors: set[str] | None = None,
) -> list[JsonDict]:
    """Turn timed words into visual beats {start, end, text}.

    ``anchors`` is an optional set of lowercase words that name a specific
    asset/manifest entry (e.g. a person or object). A beat is cut at the first
    word of such a mention so the matching image can appear at that exact word.
    """
    good: list[JsonDict] = [
        dict(w)
        for w in (words or [])
        if isinstance(w, dict) and "start" in w and "end" in w
    ]
    if not good:
        return []
    good.sort(key=lambda w: float(w["start"]))
    sentences: list[list[JsonDict]] = []
    cur: list[JsonDict] = []
    for w in good:
        cur.append(w)
        if _is_sentence_end(w.get("word", "")):
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)

    chunks: list[list[JsonDict]] = []
    for s in sentences:
        chunks.extend(_split_long(s, max_beat))
    if anchors:
        anchored: list[list[JsonDict]] = []
        for c in chunks:
            anchored.extend(_anchor_split(c, anchors))
        chunks = anchored

    beats: list[JsonDict] = []
    for i, c in enumerate(chunks):
        start = float(c[0]["start"])
        end = (
            float(chunks[i + 1][0]["start"])
            if i + 1 < len(chunks)
            else max(float(duration), float(c[-1]["end"]))
        )
        if end <= start:
            end = start + 0.1
        beat: JsonDict = {
            "start": round(start, 3),
            "end": round(end, 3),
            "text": " ".join(str(w.get("word", "")) for w in c),
        }
        if anchors:
            tok = clean_word(c[0].get("word", "")).lower()
            if tok in anchors:
                beat["anchor"] = tok
        beats.append(beat)

    merged: list[JsonDict] = []
    for b in beats:
        if (
            merged
            and not b.get("anchor")
            and not merged[-1].get("anchor")
            and (b["end"] - b["start"]) < min_beat
            and (b["end"] - merged[-1]["start"]) <= max_beat
        ):
            merged[-1]["end"] = b["end"]
            merged[-1]["text"] = merged[-1]["text"] + " " + b["text"]
        else:
            merged.append(b)
    return merged


def approx_words(narration: object, duration: float) -> list[JsonDict]:
    """Equal-split pseudo word timings for boards without a words[] list."""
    toks = str(narration).split()
    if not toks or duration <= 0:
        return []
    per = float(duration) / len(toks)
    return [
        {"word": t, "start": round(i * per, 3), "end": round((i + 1) * per, 3)}
        for i, t in enumerate(toks)
    ]


def beats_from_text(
    narration: str,
    duration: float,
    max_beat: float = 4.5,
    min_beat: float = 1.5,
    anchors: set[str] | None = None,
) -> list[JsonDict]:
    return split_beats(
        approx_words(narration, duration),
        duration,
        max_beat,
        min_beat,
        anchors=anchors,
    )


# ---------------------------------------------------------------------------
# asset selection
# ---------------------------------------------------------------------------
def asset_blob(asset: JsonDict) -> str:
    fname = (
        str(asset.get("file", "")).replace("/", " ").replace("_", " ").replace("-", " ")
    )
    return " ".join([str(asset.get("query", "")), str(asset.get("title", "")), fname])


def asset_score(text: str, asset: JsonDict) -> int:
    return len(tokens(text) & tokens(asset_blob(asset)))


def pick_asset(text: str, assets: list[JsonDict], used: set[str]) -> JsonDict | None:
    cands = [a for a in assets if a.get("file") not in used]
    if not cands:
        cands = list(assets)
    if not cands:
        return None
    cands.sort(key=lambda a: (-asset_score(text, a), str(a.get("file", ""))))
    best = cands[0]
    return best if asset_score(text, best) > 0 else None


def scene_pool(scene: JsonDict, assets: list[JsonDict]) -> list[JsonDict]:
    """Assets relevant to the scene's own subject (its visual.query) — never off-topic filler.

    Only plates within one point of the best scene-level match (and never a
    single weak token hit like "oil") are eligible for beat rotation.
    """
    query = ""
    vis = scene.get("visual")
    if isinstance(vis, dict):
        query = str(vis.get("query") or "")
    if not query:
        query = str(scene.get("narration") or "")[:160]
    scored = [(asset_score(query, a), a) for a in assets]
    if not scored:
        return []
    top = max(s for s, _ in scored)
    if top <= 1:
        return []
    return [a for s, a in scored if s >= max(1, top - 1)]


def mention_anchors(pool: list[JsonDict]) -> dict[str, str]:
    """Map a distinctive word (person/object name) to the one asset that names it.

    Only tokens that occur in exactly one asset of the pool qualify, so a
    common word can never hijack a beat.
    """
    owners: dict[str, set[str]] = {}
    for a in pool:
        file = str(a.get("file", "")).strip()
        if not file:
            continue
        blob = f"{a.get('query', '')} {a.get('title', '')}"
        for t in tokens(blob):
            if len(t) < 4:
                continue
            for variant in (t, t + "s"):
                owners.setdefault(variant, set()).add(file)
    return {t: next(iter(files)) for t, files in owners.items() if len(files) == 1}


def _site_name(url: str) -> str:
    """Readable source-site label from a source URL (for the on-screen credit)."""
    parsed = urllib.parse.urlsplit(str(url).strip())
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    host = (parsed.hostname or "").lower()
    if not host:
        return ""
    if "wikimedia" in host:
        return "Wikimedia Commons"
    if "wikipedia" in host:
        return "Wikipedia"
    return host.removeprefix("www.")


def _format_license(lic: str, ver: str) -> str:
    lic = lic.strip()
    ver = ver.strip()
    if not lic:
        return ""
    low = lic.lower()
    if low in ("pdm", "public domain", "public-domain"):
        return f"Public Domain {ver}".strip()
    if low in ("project-owned", "project owned"):
        return "Project-Owned"
    if low in ("ai-generated", "ai generated"):
        return "AI-Generated"
    if low == "cc0" or low.startswith("cc0 "):
        base = "CC0"
    elif low.startswith("cc"):
        base = lic
    else:
        base = f"CC {lic.upper()}"
    if ver and not base.endswith(ver):
        return f"{base} {ver}"
    return base


def format_attribution(asset: JsonDict) -> str:
    """Short, non-obstructing on-screen credit: creator · licence · source site.

    The URL and the full file title are kept out of the frame (they made the
    old credit line long enough to wrap/blur); full references live in
    CREDITS.md / CREDITS_QC.md.
    """
    creator = str(asset.get("creator") or asset.get("author") or "Unknown").strip()
    lic_name = _format_license(
        str(asset.get("license") or ""), str(asset.get("license_version") or "")
    )
    site = _site_name(str(asset.get("source_url") or asset.get("url") or ""))
    parts = [p for p in (creator, lic_name, site) if p]
    return " · ".join(parts)


def format_attribution_full(asset: JsonDict) -> str:
    """Full reference line (creator — title · licence · URL) for credits files."""
    creator = str(asset.get("creator") or asset.get("author") or "Unknown").strip()
    title = str(asset.get("title") or asset.get("file") or "").strip()
    lic_name = _format_license(
        str(asset.get("license") or ""), str(asset.get("license_version") or "")
    )
    url = str(asset.get("source_url") or asset.get("url") or "").strip()
    parts = [
        p for p in (f"{creator} — {title}" if title else creator, lic_name, url) if p
    ]
    return " · ".join(parts)


# ---------------------------------------------------------------------------
# board transform
# ---------------------------------------------------------------------------
def sync_board(
    board: JsonDict,
    assets: list[JsonDict],
    max_beat: float = 4.5,
    min_beat: float = 1.5,
) -> tuple[JsonDict, JsonDict]:
    board = json.loads(json.dumps(board))
    scenes: list[JsonDict] = board.get("scenes") or []
    per_scene: list[JsonDict] = []
    total_beats = 0
    total_imgs = 0
    for idx, scene in enumerate(scenes):
        dur = float(scene.get("duration_sec") or 0.0)
        if dur <= 0:
            continue
        pool = scene_pool(scene, assets)
        anchors = mention_anchors(pool)
        words = scene.get("words") or []
        beats = (
            split_beats(words, dur, max_beat, min_beat, anchors=set(anchors))
            if words
            else beats_from_text(
                str(scene.get("narration", "")),
                dur,
                max_beat,
                min_beat,
                anchors=set(anchors),
            )
        )
        if len(beats) <= 1:
            per_scene.append(
                {
                    "scene_id": scene.get("scene_id", idx),
                    "beats": len(beats),
                    "skipped": True,
                }
            )
            continue
        els = scene.get("elements") or []
        template = next((dict(e) for e in els if e.get("type") == "image"), None)
        if template is None:
            per_scene.append(
                {
                    "scene_id": scene.get("scene_id", idx),
                    "beats": len(beats),
                    "skipped": "no-image-template",
                }
            )
            continue
        template.pop("attribution", None)
        template.pop("start_sec", None)
        orig_pool = [
            (e.get("src"), e.get("attribution"))
            for e in els
            if e.get("type") == "image" and e.get("src")
        ]
        new_images: list[JsonDict] = []
        used: set[str] = set()
        for i, b in enumerate(beats):
            el = dict(template)
            el["start_sec"] = 0.0 if i == 0 else b["start"]
            el["fade_in_sec"] = 0.45
            el["kb_zoom"] = round(1.06 + 0.04 * ((i + idx) % 3) / 2.0, 3)
            asset: JsonDict | None = None
            anchor_tok = b.get("anchor")
            if anchor_tok and anchor_tok in anchors:
                asset = next(
                    (a for a in pool if str(a.get("file", "")) == anchors[anchor_tok]),
                    None,
                )
            if asset is None:
                asset = pick_asset(b["text"], pool, used)
            if asset is None and pool:
                # same-subject rotation: an unused scene-pool plate, else reuse in order
                cands = [a for a in pool if a.get("file") not in used] or pool
                asset = cands[i % len(cands)]
            if asset is not None:
                raw_file = str(asset.get("file", "")).lstrip("/")
                el["src"] = (
                    raw_file if raw_file.startswith("assets/") else f"assets/{raw_file}"
                )
                el["attribution"] = format_attribution(asset)
                used.add(str(asset.get("file", "")))
            elif orig_pool:
                src, attr = orig_pool[i % len(orig_pool)]
                el["src"] = src
                if attr:
                    el["attribution"] = attr
                else:
                    el.pop("attribution", None)
            new_images.append(el)
        others = [e for e in els if e.get("type") != "image"]
        bg = [e for e in others if e.get("type") == "background"]
        rest = [e for e in others if e.get("type") != "background"]
        scene["elements"] = bg + new_images + rest
        total_beats += len(beats)
        total_imgs += len(new_images)
        per_scene.append(
            {
                "scene_id": scene.get("scene_id", idx),
                "beats": len(beats),
                "images": [e.get("src", "") for e in new_images],
                "mentions": [
                    {"token": b["anchor"], "start": b["start"]}
                    for b in beats
                    if b.get("anchor")
                ],
            }
        )
    report = {
        "scenes": len(scenes),
        "synced_scenes": sum(
            1 for p in per_scene if p.get("beats", 0) > 1 and not p.get("skipped")
        ),
        "beats": total_beats,
        "image_elements": total_imgs,
        "mentions": sum(len(p.get("mentions", [])) for p in per_scene),
        "per_scene": per_scene,
    }
    return board, report


def load_assets(manifest_path: str | None) -> list[JsonDict]:
    if not manifest_path:
        return []
    p = Path(manifest_path)
    if not p.is_file():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(
            f"narration_visual_sync: cannot read manifest {p}: {exc}",
            file=sys.stderr,
        )
        return []
    if isinstance(data, dict):
        assets = data.get("assets") or []
        if isinstance(assets, dict):
            out = []
            for k, v in assets.items():
                if isinstance(v, dict):
                    v = dict(v)
                    v.setdefault("file", k)
                    out.append(v)
            assets = out
        return [a for a in assets if isinstance(a, dict)]
    return []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Narration ↔ visual beat sync for surgical-media storyboards"
    )
    ap.add_argument("--board", required=True)
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", default=None)
    ap.add_argument("--max-beat", type=float, default=4.5)
    ap.add_argument("--min-beat", type=float, default=1.5)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    try:
        board = json.loads(Path(args.board).read_text(encoding="utf-8"))
        if not isinstance(board, dict):
            raise TypeError(f"{args.board}: expected a JSON object")
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        print(f"narration_visual_sync: cannot read board: {exc}", file=sys.stderr)
        return 2
    assets = load_assets(args.manifest)
    board, report = sync_board(board, assets, args.max_beat, args.min_beat)
    print(
        f"narration_visual_sync: scenes={report['scenes']} synced={report['synced_scenes']} "
        f"beats={report['beats']} image_elements={report['image_elements']}"
    )
    for p in report["per_scene"][:40]:
        skip = "SKIP " + str(p["skipped"]) if p.get("skipped") else ""
        print(f"  {p.get('scene_id')!s:22} beats={p.get('beats')} {skip}")
    if args.report:
        _atomic_write_text(Path(args.report), json.dumps(report, indent=1) + "\n")
    if not args.dry_run:
        _atomic_write_text(Path(args.out), json.dumps(board, indent=1) + "\n")
        print("wrote", args.out)
    else:
        print("(dry run — nothing written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
