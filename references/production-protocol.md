# Production protocol — OpenCode-parity delivery

The OpenCode runs that produced the strongest videos (World Drama, Streamer
Drama, News You should know, Christmas News Dump) were not better because of a
model: they ran on free/flash-tier models. They were better because one session
stayed on a project for hours and did the *whole* loop instead of one pass:
research fan-out, script revision, per-beat plates, repeated gates, contact-sheet
review and re-renders, multi-format delivery, lessons written back to the skill.

Do all of this on every project. `scripts/production_check.py --project <dir>`
must exit 0 before a video is called done.

## 0. Session hygiene (Hermes)

- Long chat sessions are **compacted**: loaded skill bodies are replaced by
  `[SKILL_PRUNED]` markers and old turns collapse into a summary. After any
  compaction — or when picking a project back up — re-read `SKILL.md` with
  `skill_view` before touching the board. Never trust memory for the checklist.
- Keep project state in files inside the project dir (`intake.json`,
  `investigation_brief.json`, `sync_report.json`, `preflight.json`,
  `qc_report.json`), not in chat memory.
- Long renders run in the background (`terminal(background=True)`), then poll the
  log — a 60 s 1080p render takes minutes and will hit a foreground timeout.

## 1. Research fan-out (before scripting)

- Spawn **≥3 parallel research subagents** (one per story cluster, or one per
  story for a roundup) with a shared envelope: fact, outlet/headline/date/URL,
  number, and a visual anchor. For a 20-scene news roundup that is the
  `World Drama` pattern: 9 region agents + 1 pipeline-analysis agent.
- Merge into `investigation_brief.json` (≥3 facts, each with a `claim-########`
  id and a non-empty `source`). Do not script before this file exists.
- If the story is about a real statement, interview or event with footage, pull
  the clip with `yt-dlp` into `clips/` (see `references/video-sourcing-ytdlp.md`)
  and plan its cut; record channel/title/URL for `CREDITS.md`.

## 2. Script: draft → revision (never one-shot)

- Draft `script.json` against `schemas/script.schema.json` with explicit word
  budgets: hook 14–17 words; body scenes 38–46; outro 30–42 with CTA; total
  790–815 words for a 300 s Kokoro `af_heart` video (~161 wpm).
- Run a **revision pass** before audio: list the specific weak lines and why,
  rewrite, re-count words per scene and in total, validate JSON.
- Spell out years and numbers for TTS ("twenty twenty seven"); list proper-noun
  pronunciation risks in `creative_notes.md`.

## 3. Per-beat imagery and typography

- Fetch beat-specific plates **before** writing narration; one query per beat,
  aim for 100 % scene coverage (≥60 % is only the hard floor).
- After `style_apply`, always run `narration_visual_sync.py` (Step 5b): every
  sentence/clause beat gets its own full-bleed plate at `start_sec`; no plate
  holds longer than 4.5 s. `sync_report.json` rows with `beats == 1` on a
  multi-sentence scene are a rejection.
- **Mention anchors:** if the narration names a person/object/company, that word
  must cut its own beat and pull the matching plate at that word's `start_sec`.
  Give each named entity its own manifest entry + `visual.query`; check
  `sync_report.json` → `mentions`. A named person shown as a generic stock photo
  is a failed beat.
- **Transitions:** vary scene `transition`/`transition_sec` (cut, dissolve,
  dip_black, flash, slide_left/right/up/down, zoom_punch) — at least two kinds
  per video, matched to the beat (flash/slide for punchy turns, zoom_punch for
  hooks, dissolve for calm, dip_black for chapter breaks). Zero the scene-edge
  fades around a transition (`fade_in_sec: 0` on the incoming scene,
  `fade_out_sec: 0` on the previous) or the move degrades to a fade-from-black.
- On-screen credits are the short line (`creator · licence · source site`, no
  URL/title) — neat references that never block the picture; the full reference
  goes to `CREDITS.md` / `CREDITS_QC.md`.
- Per-scene overlay typography (kicker, title, sub/stamp) where the style calls
  for it; captions are boxless and always the last element (drawn on top).
- Review a per-beat contact sheet before spending minutes on a full render.

## 4. Delivery matrix

- Default news/briefing delivery: 16:9 1920×1080 master **and** 9:16 1080×1920
  Shorts/Reels, optionnally 4:5 1080×1350 feed — same locked audio timeline,
  layout adapted per format, QC each format separately.
- A Shorts-only intake may ship one format (`--min-formats 1`); everything else
  passes `--min-formats 2`.

## 5. Gate cadence (after every board edit and before release)

```
python3 scripts/pipeline_preflight.py --board B --intake intake.json --manifest assets/manifest.json --brief investigation_brief.json
python3 scripts/relevance_gate.py --board B --manifest assets/manifest.json --report relevance.json
python3 scripts/style_lint.py B --manifest assets/qc_manifest.json
python3 scripts/render_engine.py --storyboard B --estimate
python3 scripts/render_engine.py --storyboard B --output final.mp4 --quality final
python3 scripts/qc_gate.py --video final.mp4 --format 9:16 --preset strict --frames-dir qc_frames --credits CREDITS_QC.md --json qc_report.json
python3 scripts/monetization_gate.py --board B --manifest assets/manifest.json --script script.spoken.json
python3 scripts/thumbnail_gen.py --storyboard B --out publish/thumbnail.jpg
python3 scripts/production_check.py --project . --min-formats <1|2>
bash scripts/ci_gates.sh            # when skill scripts changed
```

Running `pipeline_preflight` 10–20 times while wiring plates is normal (the
OpenCode *News* run ran it 22 times, `relevance_gate` 11, `qc_gate` 8,
`fetch_scene_assets` 13, `render_engine` 24). One green run at the very end is
not a substitute for iterating against the gate after each edit.

## 6. Review loop (v1 → v2 → …)

- After the first full render: make a contact sheet (one frame per scene) and
  2–3 full-res stills; actually look at them. Write concrete fixes (framing,
  plate relevance, caption overlap, credit length, pacing).
- Apply fixes and re-render; repeat until the sheet reads clean. Never ship v1
  unseen: the OpenCode projects went v1 → v4 before release.
- Save the sheet as `contact_sheet.jpg` (or `review/sample_sheet.jpg`).

## 7. Close-out

- `qc_gate` report `ok: true`; full decode clean:
  `ffmpeg -v error -i final.mp4 -f null -` prints nothing.
- Publish kit: description (≤5,000 chars for YouTube), chapters, `CREDITS.md`
  (full) + `CREDITS_QC.md` (one `<assets[].file> — <attribution>` per line),
  thumbnail.
- Write 1–3 new lessons back to `references/lessons-learned.md` (what broke, the
  rule that prevents it). OpenCode's runs improved this skill that way.
- Run `python3 scripts/production_check.py --project <dir>` — exit 0.
