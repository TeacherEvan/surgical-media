#!/usr/bin/env bash
# ci_gates.sh — the single source of truth for the verification gate set.
# The GitLab mirror (.gitlab-ci.yml) calls this, and so should you — locally:
#
#     PATH=<your-venv>/bin:$PATH bash scripts/ci_gates.sh
#
# Exits non-zero on the first failing gate.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== gate 1/14: example storyboards validate =="
for board in examples/*.json; do
  python3 scripts/storyboard.py "$board"
done

echo "== gate 2/14: lint =="
ruff check --no-cache scripts/ tests/

echo "== gate 3/14: format check =="
ruff format --check --no-cache scripts/ tests/

echo "== gate 4/14: typecheck (mypy --strict, config in pyproject.toml) =="
python3 -m mypy scripts/

echo "== gate 5/14: test suite =="
python3 -m pytest tests/ -q

echo "== gate 6/14: JSON Schemas are valid Draft 2020-12 =="
check-jsonschema --check-metaschema schemas/*.schema.json

echo "== gate 7/14: example storyboards validate against their JSON Schema =="
check-jsonschema --schemafile schemas/storyboard.schema.json examples/*.json

echo "== gate 8/14: thumbnail smoke gate (visual path, 2D + photo + hybrid 3D + Three.js 3D) =="
python3 scripts/render_engine.py --demo --thumbnails /tmp/sm_thumbs
python3 scripts/render_engine.py --storyboard examples/photo_essay_storyboard.json --thumbnails /tmp/sm_photo_thumbs
python3 scripts/render_engine.py --storyboard examples/hybrid_3d_storyboard.json --thumbnails /tmp/sm_hybrid_thumbs
python3 scripts/render_engine.py --storyboard examples/threejs_3d_storyboard.json --thumbnails /tmp/sm_threejs_thumbs

echo "== gate 9/14: draft render + QC =="
python3 scripts/render_engine.py --demo --output /tmp/sm_ci_gate.mp4 --quality draft
python3 scripts/verify_output.py --input /tmp/sm_ci_gate.mp4 --storyboard examples/tri_archetype_storyboard.json

echo "== gate 10/14: style_lint on examples (advisory, report mode) =="
python3 scripts/style_lint.py examples/*.json

echo "== gate 11/14: production-job examples validate (schema + runtime) =="
check-jsonschema --schemafile schemas/production_job.schema.json examples/jobs/*.json
for job in examples/jobs/*.json; do
  python3 scripts/job_cli.py validate "$job"
done

echo "== gate 12/14: measured loudness, dead-air and safe-zone audit =="
python3 scripts/qc_gate.py --video /tmp/sm_ci_gate.mp4 --format 16:9 \
  --expect-width 1280 --expect-height 720 --preset strict \
  --frames-dir /tmp/sm_ci_qc_frames --json /tmp/sm_ci_qc_report.json \
  > /tmp/sm_ci_qc_stdout.json

echo "== gate 13/14: entertainment director + v3.3 compatibility smoke =="
tmp_en="$(mktemp -d)"
trap 'rm -rf "$tmp_en"' EXIT
python3 scripts/entertainment_director.py "why octopuses change color" \
  --out "$tmp_en/bp" --seconds 20 --json > "$tmp_en/summary.json"
python3 - "$tmp_en/summary.json" <<'PY'
import json
import sys

summary = json.load(open(sys.argv[1], encoding="utf-8"))
raise SystemExit(0 if summary.get("exit_code") == 0 else 1)
PY

tmp_v33="$(mktemp -d)"
python3 scripts/entertainment_v33_director.py \
  "why airplanes don't fly in straight lines" \
  --preset shorts_9x16 \
  --out-dir "$tmp_v33/bundle" \
  --with-sfx \
  --json > "$tmp_v33/summary.json"
python3 - "$tmp_v33" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
bundle = root / "bundle"
required = (
    "script.json",
    "storyboard.json",
    "timeline_edl.json",
    "captions.ass",
    "production_treatment.md",
    "gate_report.json",
)
missing = [name for name in required if not (bundle / name).exists()]
assert not missing, f"missing v3.3 bundle files: {missing}"
assert (bundle / "sfx" / "whoosh_whip.wav").exists(), "missing v3.3 whoosh"
report = json.loads((bundle / "gate_report.json").read_text(encoding="utf-8"))
assert report["verdict"] == "SHIP", report["verdict"]
assert report["exit_code"] == 0, report["exit_code"]
assert report["score"] >= 90.0, report["score"]
summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
assert summary["gate"]["verdict"] == "SHIP", summary["gate"]["verdict"]
PY
python3 scripts/entertainment_v33_gate.py \
  --script "$tmp_v33/bundle/script.json" \
  --storyboard "$tmp_v33/bundle/storyboard.json" \
  --preset shorts_9x16 \
  --json > "$tmp_v33/gate.json"
python3 - "$tmp_v33/gate.json" <<'PY'
import json
import sys

report = json.loads(open(sys.argv[1], encoding="utf-8").read())
raise SystemExit(0 if report["exit_code"] == 0 and report["verdict"] == "SHIP" else 1)
PY

echo "== gate 14/14: Hermes skill conformance =="
python3 -B scripts/conform.py

echo "ci_gates: all gates green"
