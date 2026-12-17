#!/usr/bin/env python3
"""Fail fast if local customizations drift from the recorded sync baseline.

Run locally or in CI from the repository root. No network, no browser.
"""
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
failures = []


def require(path, needles, label):
    p = ROOT / path
    if not p.is_file():
        failures.append(f"{label}: missing {path}")
        return
    text = p.read_text(encoding="utf-8")
    for needle in needles:
        if needle not in text:
            failures.append(f"{label}: {path} missing {needle!r}")


meta = json.loads((ROOT / "version.json").read_text(encoding="utf-8"))
if meta.get("version") != "1.6.17-local.20261218.1":
    failures.append(f"version.json: unexpected version {meta.get('version')!r}")
if meta.get("upstream_commit") != "3db24a118e619b203bf1b18a8fbe27ef19170325":
    failures.append(f"version.json: unexpected upstream_commit {meta.get('upstream_commit')!r}")

require("LOCAL_CUSTOMIZATIONS.md", ["docs/ports/2026-12-18.md", "chat"], "docs")
require("docs/ports/2026-12-18.md", ["3db24a1", "deadline", "legend"], "port record")
require("README.md", ["本地维护分支与上游同步指引", "docs/ports/2026-12-18.md"], "README")

engine = (ROOT / "engine.py").read_text(encoding="utf-8")
app = (ROOT / "app.py").read_text(encoding="utf-8")
if "视频总时长必须精确为" not in app:
    failures.append("app.py: explicit duration wording lost")
if not re.search(r"@图片\d+", app):
    failures.append("app.py: Chinese @图片N alias lost")
if "_attach_images(refs, deadline=chat_deadline)" not in engine:
    failures.append("engine.py: chat image attach deadline regression")
if "附件对照" not in app:
    failures.append("app.py: legend with multiple aliases missing")

if failures:
    print("Consistency check FAILED:", file=sys.stderr)
    for f in failures:
        print(" -", f, file=sys.stderr)
    sys.exit(1)
print("Consistency check OK: local customizations and sync record intact")
