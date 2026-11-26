#!/usr/bin/env python3
"""PreToolUse hook: Claude may draft and edit articles, but never approve them.

Blocks:
  * shell commands that call the studio's approve endpoint
  * Write/Edit calls that set status to approved/published or write an approved_hash
Exit code 2 tells Claude Code to block the call and show the reason to Claude.
"""
import json
import re
import sys

try:
    event = json.load(sys.stdin)
except ValueError:
    sys.exit(0)

tool = event.get("tool_name", "")
inp = event.get("tool_input") or {}

DOC_FILES = {"README.md", "GUIDE.md", "CHANGELOG.md", "CONTRIBUTING.md", "SKILL.md", "LICENSE.md"}
APPROVE_API = re.compile(r"/api/articles/[^\s/]+/approve")
APPROVAL_FIELDS = re.compile(r'^\s*(status:\s*["\']?(approved|published)\b|approved_hash:|approved_by:|approved_at:)', re.M)


def block(reason: str):
    print(f"Blocked by seo-agent: {reason} Articles must be approved by a person in SEO Studio.", file=sys.stderr)
    sys.exit(2)


if tool == "Bash":
    cmd = inp.get("command", "")
    if APPROVE_API.search(cmd):
        block("Claude can't call the approval endpoint.")
    if re.search(r"approved_(hash|by|at)|status\W{0,6}(approved|published)", cmd):
        # Only article files matter. Docs like README.md and the tool's own source are fine to edit.
        md_refs = re.findall(r"[\w./*~-]*\.md\b", cmd)
        article_refs = [m for m in md_refs if m.rsplit("/", 1)[-1] not in DOC_FILES]
        if article_refs or re.search(r"\barticles/", cmd):
            block("Claude can't write approval fields into article files.")
elif tool in ("Write", "Edit", "MultiEdit"):
    path = inp.get("file_path", "")
    if path.endswith(".md") and path.rsplit("/", 1)[-1] not in DOC_FILES:
        texts = [inp.get("content", ""), inp.get("new_string", "")]
        texts += [e.get("new_string", "") for e in inp.get("edits", []) or []]
        olds = [inp.get("old_string", "")] + [e.get("old_string", "") for e in inp.get("edits", []) or []]
        new_hits = sum(len(APPROVAL_FIELDS.findall(t)) for t in texts)
        old_hits = sum(len(APPROVAL_FIELDS.findall(t)) for t in olds)
        # Allow edits that leave existing approval lines untouched, block ones that add them.
        if tool == "Write" and new_hits:
            block("This file write would set approval fields.")
        if tool != "Write" and new_hits > old_hits:
            block("This edit would add approval fields.")
sys.exit(0)
