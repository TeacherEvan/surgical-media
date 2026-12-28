"""Offline tests for narration_visual_sync — beat-level image wiring.

Pins the contract: a multi-sentence narration scene never keeps one plate for
the whole paragraph; every sentence/clause beat gets its own image element whose
start_sec sits on the beat's first word; plates stay on the scene's own subject.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import narration_visual_sync as nvs


def _words(text: str, start: float = 0.0, per: float = 0.25) -> list[dict]:
    out = []
    t = start
    for w in text.split():
        out.append({"word": w, "start": round(t, 3), "end": round(t + per, 3)})
        t += per
    return out


def _scene(duration=9.8, **kw):
    words = _words(
        "Saudi Arabia says a projectile hit the Jazan refinery, killing one worker. "
        "The Houthis claimed attacks on three other sites."
    )
    scene = {
        "scene_id": "jazan_refinery",
        "duration_sec": duration,
        "narration": "Saudi Arabia says a projectile hit the Jazan refinery, killing one worker. "
        "The Houthis claimed attacks on three other sites.",
        "words": words,
        "visual": {
            "kind": "photo",
            "query": "oil refinery industrial plant Saudi Arabia",
        },
        "elements": [
            {"type": "background", "color": "#0A0E17"},
            {
                "type": "image",
                "src": "assets/curated/refinery_altona.jpg",
                "fit": "cover",
                "fade_in_sec": 0.6,
                "kb_zoom": 1.08,
                "attribution": "Sgroey — Altona",
            },
            {
                "type": "image",
                "src": "assets/curated/refinery_anacortes.jpg",
                "fit": "cover",
                "fade_in_sec": 0.6,
                "kb_zoom": 1.06,
                "attribution": "Walter — Anacortes",
            },
            {"type": "kinetic_captions"},
        ],
    }
    scene.update(kw)
    return scene


def _assets():
    return [
        {
            "file": "curated/refinery_altona.jpg",
            "query": "oil refinery industrial",
            "title": "Altona Oil Refinery Victoria",
            "creator": "Sgroey",
            "license": "by-sa",
            "license_version": "4.0",
            "source_url": "https://commons.wikimedia.org/wiki/File:Altona",
        },
        {
            "file": "curated/refinery_anacortes.jpg",
            "query": "oil refinery industrial",
            "title": "Anacortes Refinery 31911",
            "creator": "Walter Siegmund",
            "license": "by",
            "license_version": "2.5",
            "source_url": "https://commons.wikimedia.org/wiki/File:Anacortes",
        },
        # Same single token "oil" — must NOT be selected for an oil-refinery scene.
        {
            "file": "curated/hook_tanker_sea.jpg",
            "query": "oil tanker ship at sea",
            "title": "Chemical Oil Products Tanker",
            "creator": "Frans Berkelaar",
            "license": "by",
            "license_version": "2.0",
            "source_url": "https://commons.wikimedia.org/wiki/File:Tanker",
        },
    ]


def test_split_beats_splits_on_sentence_boundaries():
    words = _words("One two three. Four five six!")
    beats = nvs.split_beats(words, duration=3.0)
    assert len(beats) == 2
    assert beats[0]["text"].startswith("One")
    assert beats[1]["text"].startswith("Four")
    assert beats[1]["start"] == 0.75  # first word of sentence 2
    assert beats[-1]["end"] == 3.0


def test_split_beats_splits_long_sentence_at_clause():
    text = (
        "Saudi Arabia says a projectile hit the Jazan refinery, killing one worker and "
        "halting some operations across the site."
    )
    words = _words(text, per=0.4)  # 18 words * 0.4 = 7.2s > max_beat 4.5
    beats = nvs.split_beats(words, duration=7.2, max_beat=4.5)
    assert len(beats) >= 2
    assert all((b["end"] - b["start"]) <= 4.6 for b in beats)
    assert "refinery" in beats[0]["text"] or "refinery" in beats[1]["text"]


def test_beats_from_text_without_words_works():
    beats = nvs.beats_from_text("First sentence here. Second sentence here.", 4.0)
    assert len(beats) == 2
    assert abs(beats[0]["end"] - beats[1]["start"]) < 0.01


def test_sync_board_gives_each_beat_its_own_image_with_start_sec():
    board = {"scenes": [_scene()]}
    out, report = nvs.sync_board(board, _assets())
    els = out["scenes"][0]["elements"]
    imgs = [e for e in els if e["type"] == "image"]
    assert len(imgs) == len(report["per_scene"][0]["images"]) >= 2
    starts = [e["start_sec"] for e in imgs]
    assert starts[0] == 0.0
    assert all(starts[i] < starts[i + 1] for i in range(len(starts) - 1))
    assert imgs[1]["start_sec"] > 0 and imgs[1]["fade_in_sec"] <= 2.0
    # kinetic captions must remain last (drawn on top of the photos)
    assert els[-1]["type"] == "kinetic_captions"
    assert sum(1 for e in els if e["type"] == "image") == report["image_elements"]


def test_sync_board_never_uses_single_token_offtopic_plates():
    board = {"scenes": [_scene()]}
    out, _ = nvs.sync_board(board, _assets())
    srcs = [e["src"] for e in out["scenes"][0]["elements"] if e["type"] == "image"]
    assert all("tanker" not in s for s in srcs), srcs


def test_sync_board_keeps_attribution_per_plate():
    board = {"scenes": [_scene()]}
    out, _ = nvs.sync_board(board, _assets())
    imgs = [e for e in out["scenes"][0]["elements"] if e["type"] == "image"]
    for e in imgs:
        assert e.get("attribution"), e
        assert "CC BY" in e["attribution"]
        assert "Wikimedia Commons" in e["attribution"]
        assert "http" not in e["attribution"], "on-screen credit must not show the URL"


def test_format_attribution_is_short_and_no_url():
    s = nvs.format_attribution(_assets()[0])
    assert "Sgroey" in s and "CC BY-SA 4.0" in s and "Wikimedia Commons" in s
    assert "http" not in s and ".jpg" not in s
    full = nvs.format_attribution_full(_assets()[0])
    assert "http" in full and "Altona" in full


def test_mention_anchor_splits_beat_at_the_named_word():
    words = _words("The Houthis claimed attacks on three sites after the strike.")
    beats = nvs.split_beats(words, duration=4.0, anchors={"houthis"})
    anchored = [b for b in beats if b.get("anchor") == "houthis"]
    assert anchored, beats
    assert anchored[0]["text"].startswith("Houthis")
    assert anchored[0]["start"] == words[1]["start"]


def test_mention_anchor_uses_the_asset_that_names_the_mention():
    board = {
        "scenes": [
            _scene(
                narration="The Houthis claimed attacks on three sites. The group is based in Yemen.",
                words=_words(
                    "The Houthis claimed attacks on three sites. The group is based in Yemen."
                ),
                visual={"kind": "photo", "query": "Houthi movement Yemen rebels"},
            )
        ]
    }
    assets = [
        {
            "file": "curated/houthi_rebels.jpg",
            "query": "Houthi movement rebels",
            "title": "Houthi fighters rally",
            "creator": "X",
            "license": "by",
            "license_version": "4.0",
            "source_url": "https://commons.wikimedia.org/wiki/File:Houthi.jpg",
        },
        {
            "file": "curated/yemen_city.jpg",
            "query": "Yemen city street",
            "title": "Sanaa skyline",
            "creator": "Y",
            "license": "by",
            "license_version": "4.0",
            "source_url": "https://commons.wikimedia.org/wiki/File:Sanaa.jpg",
        },
    ]
    out, report = nvs.sync_board(board, assets)
    els = out["scenes"][0]["elements"]
    imgs = [e for e in els if e["type"] == "image"]
    hit = [e for e in imgs if e.get("src") == "assets/curated/houthi_rebels.jpg"]
    assert hit, [e.get("src") for e in imgs]
    # the plate that names the mention starts at the mention word's timestamp
    assert hit[-1].get("start_sec") is not None
    assert report["mentions"] >= 1


def test_sync_board_skips_single_beat_scene():
    board = {
        "scenes": [
            {
                "scene_id": "hook",
                "duration_sec": 3.0,
                "narration": "Short hook.",
                "words": _words("Short hook."),
                "visual": {"query": "oil refinery"},
                "elements": [
                    {"type": "image", "src": "assets/a.jpg"},
                    {"type": "kinetic_captions"},
                ],
            }
        ]
    }
    out, report = nvs.sync_board(board, _assets())
    assert report["per_scene"][0]["skipped"] is True
    assert len([e for e in out["scenes"][0]["elements"] if e["type"] == "image"]) == 1


def test_format_attribution():
    a = _assets()[0]
    s = nvs.format_attribution(a)
    assert "Sgroey" in s and "CC BY-SA 4.0" in s and s.count("·") == 2


def test_cli_writes_synced_board_and_report(tmp_path):
    board = {"scenes": [_scene()]}
    bp = tmp_path / "board.json"
    mp = tmp_path / "manifest.json"
    bp.write_text(json.dumps(board))
    mp.write_text(json.dumps({"assets": _assets()}))
    outp = tmp_path / "board.synced.json"
    rep = tmp_path / "report.json"
    rc = nvs.main(
        [
            "--board",
            str(bp),
            "--manifest",
            str(mp),
            "--out",
            str(outp),
            "--report",
            str(rep),
        ]
    )
    assert rc == 0
    synced = json.loads(outp.read_text())
    assert (
        len([e for e in synced["scenes"][0]["elements"] if e["type"] == "image"]) >= 2
    )
    r = json.loads(rep.read_text())
    assert r["beats"] >= 2 and "per_scene" in r


def test_cli_dry_run_writes_nothing(tmp_path):
    board = {"scenes": [_scene()]}
    bp = tmp_path / "board.json"
    bp.write_text(json.dumps(board))
    outp = tmp_path / "board.synced.json"
    rc = nvs.main(["--board", str(bp), "--out", str(outp), "--dry-run"])
    assert rc == 0
    assert not outp.exists()


def test_mention_anchors_do_not_self_collide_on_singular_and_plural_in_same_asset():
    pool = [
        {
            "file": "curated/houthi.jpg",
            "query": "Houthi rebels Yemen",
            "title": "Houthis rally in Sanaa",
        },
        {
            "file": "curated/yemen.jpg",
            "query": "Yemen city street",
            "title": "Sanaa skyline",
        },
    ]
    anchors = nvs.mention_anchors(pool)
    assert anchors.get("houthis") == "curated/houthi.jpg"


def test_clean_word_strips_sentence_punctuation_and_possessives():
    assert nvs.clean_word("Houthis!") == "Houthis"
    assert nvs.clean_word("Houthis?") == "Houthis"
    assert nvs.clean_word("Trump's") == "Trump"
    assert nvs.clean_word("Musk’s") == "Musk"
    words = _words("The Houthis! Attacked.")
    beats = nvs.split_beats(words, duration=2.0, anchors={"houthis"})
    assert any(b.get("anchor") == "houthis" for b in beats)


def test_beats_from_text_honors_mention_anchors():
    beats = nvs.beats_from_text(
        "The Houthis claimed attacks after the strike.",
        duration=4.0,
        anchors={"houthis"},
    )
    assert any(b.get("anchor") == "houthis" for b in beats)


def test_format_attribution_canonical_licenses_and_non_url():
    assert (
        nvs.format_attribution(
            {"creator": "A", "license": "pdm", "source_url": "file.jpg"}
        )
        == "A · Public Domain"
    )
    assert (
        nvs.format_attribution(
            {
                "creator": "A",
                "license": "cc0",
                "license_version": "1.0",
                "source_url": "https://commons.wikimedia.org/wiki/File:X.jpg",
            }
        )
        == "A · CC0 1.0 · Wikimedia Commons"
    )
    assert (
        nvs.format_attribution(
            {
                "creator": "A",
                "license": "CC BY-SA 4.0",
                "license_version": "4.0",
                "source_url": "https://en.wikipedia.org/wiki/Test",
            }
        )
        == "A · CC BY-SA 4.0 · Wikipedia"
    )


def test_sync_board_does_not_double_prefix_assets_or_mutate_input():
    board = {"scenes": [_scene()]}
    snapshot = json.dumps(board, sort_keys=True)
    assets = [
        {
            "file": "assets/curated/refinery_altona.jpg",
            "query": "oil refinery industrial",
            "title": "Altona Oil Refinery",
            "creator": "Sgroey",
            "license": "by-sa",
            "license_version": "4.0",
            "source_url": "https://commons.wikimedia.org/wiki/File:Altona",
        },
        _assets()[1],
    ]
    out, _ = nvs.sync_board(board, assets)
    assert json.dumps(board, sort_keys=True) == snapshot
    srcs = [e["src"] for e in out["scenes"][0]["elements"] if e["type"] == "image"]
    assert all(not s.startswith("assets/assets/") for s in srcs), srcs


def test_cli_bad_board_returns_exit_2(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert nvs.main(["--board", str(bad), "--out", str(tmp_path / "out.json")]) == 2


def test_format_attribution_project_owned_and_ai_generated():
    owned = nvs.format_attribution(
        {
            "creator": "Studio",
            "license": "project-owned",
            "source_url": "https://example.org",
        }
    )
    assert owned == "Studio · Project-Owned · example.org"
    assert "CC PROJECT-OWNED" not in owned
    assert (
        nvs.format_attribution({"creator": "Studio", "license": "ai-generated"})
        == "Studio · AI-Generated"
    )
