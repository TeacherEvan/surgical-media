# Platform parity — why OpenCode video runs came out bigger than Hermes's

Same skill files, same model class (OpenCode's video projects ran on a free flash-tier model), different output. The gap is execution behaviour: tool-call volume, repeated gates, delegation, session lifetime, and whether the skill text survives context management. Measure it from the traces before blaming a model.

## Measured comparison (trace-derived)

| | OpenCode “News You should know” | OpenCode “Streamer Drama” | Hermes 27 Nov world briefing |
|---|---|---|---|
| scenes / duration | 28 / 188.6 s | 16 / 171.4 s | 7 / 53.1 s |
| distinct images | 102 | 12 | 12 |
| formats | 16:9 + 9:16 + 4:5 | 16:9 + 9:16 + 4:5 | 9:16 only |
| shell calls | 183 | 146 | 37 terminal calls (whole session 96 tool calls) |
| subagents | 3 (World Drama run: 11) | 0 | 0 delegate_task |
| gate calls | preflight 22, relevance 11, qc 8, style_lint 4, contact_sheet 5, asset_wire 8, fetch_scene_assets 13, render_engine 24, tts_align 5, style_apply 2 | preflight 5, qc 11, style_lint 5, render_engine 25, monetization 7, ci_gates 3 | preflight/relevance/qc ran, smaller board, one format |
| session span | 14.6 h (17:57 → 08:35) | 8 h (16:44 → 00:49) | one 14.5 h Telegram session, 184 messages |

OpenCode also wrote lessons back into the skill (SKILL.md, references/lessons-learned.md) and fixed `relevance_gate.py` during those projects — its runs improved the skill; Hermes runs only read it.

## Where the traces live

**OpenCode** — `~/.local/share/opencode/opencode.db` (SQLite; open read-only: `sqlite3.connect('file:…?mode=ro', uri=True)`). Two generations of tables: `session` / `message` / `part` (older), and `session_v2` / `session_message` / `session_part` (current — 600+ sessions including all video projects).
- `session_v2.directory` filters by project dir; `session_v2.parent_id` links subagent sessions; `session_v2.model` is JSON `{"id":"hy4-flash-free","providerID":"opencode"}`.
- `session_part.type='tool'` rows: `data` JSON with `{"type":"tool","name":"shell|read|write|edit|execute|subagent|question|skill","state":{"input":{…}}}`. Tool names are `shell` (not bash), `execute` (JS sandbox), `subagent`, `question`.
- Count tool usage and grep `shell` inputs for pipeline script names (`pipeline_preflight`, `qc_gate`, `relevance_gate`, `style_lint`, `render_engine`, `tts_align`, `style_apply`, `contact_sheet`, `thumbnail_gen`, `monetization_gate`, `asset_wire`, `fetch_scene_assets`, `ci_gates`).
- OpenCode logs: `~/.local/share/opencode/log/opencode.log` (large; grep -a). `skill path not found`, `duplicate skill name`, `skills rescanned` lines are there.

**Hermes** — `~/.hermes/state.db` (tables `sessions`, `messages`; FTS `messages_fts`). `sessions.message_count`, `tool_call_count`, `started_at`, `last_activity_at`; `messages.tool_calls` is JSON → count a tool with `LIKE '%"delegate_task"%'`. `~/.hermes/logs/agent.log` carries `prepared compaction: pass started session=… window=0-664 turns=663` lines — that is when skill text in context is lost.

**Skill delivery** — Hermes reads `~/.hermes/skills` (~196 SKILL.md). OpenCode reads `skills.paths` from `~/.config/opencode/opencode.jsonc` plus auto-scanned `~/.claude/skills` (11) and `~/.agents/skills` (361). `$HOME` is not expanded in `skills.paths` — use an absolute path (see the `opencode-mirror-skills` skill). Copies in the other installs can drift: a pre-sync snapshot showed `.claude` v3.2.0 vs `.gemini/antigravity-cli` v3.1.0 for the same skill; byte-compare before trusting a copy.

## Parity checklist for a Hermes-run surgical-media video

1. Intake → research brief → per-beat asset fetch before scripting (never a short board just because the turn is long).
2. Research fan-out with `delegate_task` when there are ≥3 stories to verify.
3. Script → `tts_normalizer` → `tts_align` → rewire per scene → `style_apply` → Step 5b `narration_visual_sync.py` (one plate per narration beat).
4. Run gates after every change: `pipeline_preflight`, `relevance_gate`, `style_lint`, `qc_gate`, `monetization_gate`, `ci_gates`.
5. Multi-format from the master: adapt to 16:9, 9:16, 4:5; render each; `qc_gate` each.
6. Contact sheet / sample frames → fix → re-render (v1…v4).
7. `thumbnail_gen`, `publish_kit`, description, `CREDITS_QC.md`, then delivery.
8. If a compaction happened mid-task, `skill_view('surgical-media')` again and re-read the Step 5b contract before continuing.
