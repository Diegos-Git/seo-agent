---
name: seo-studio
description: Start SEO Studio, the local web UI where a person reviews, edits and approves articles, edits all SEO metadata, triages the site audit and publishes. Also runs the studio CLI (init, new, check, publish). Use when the user wants to review, approve, edit SEO info, see the audit, or publish.
---

# SEO Studio

The studio is `studio/seo_studio.py` in this plugin: two folders up from this skill's base directory, or `$CLAUDE_PLUGIN_ROOT/studio/seo_studio.py`. It needs only `python3`. Run every command from the **website project root** (or pass `--root <path>`).

## Start the UI
```bash
python3 STUDIO serve            # opens http://127.0.0.1:4417
python3 STUDIO serve --port 5000 --no-open
```
Run it in the background so the conversation can continue, then give the user the URL. It only listens on 127.0.0.1.

For publishing, the user must start it from a shell where the keys are set, because the studio reads them from its own environment:
```bash
export DEVTO_API_KEY=...      # dev.to → Settings → Extensions → API keys
export HASHNODE_TOKEN=...     # hashnode.com → Settings → Developer
```
Never ask the user to paste keys into chat, and never write keys to files. If keys are needed, suggest they run the export and serve commands themselves with `!`.

## What the user can do there
- **Articles:** edit the body (Write/Preview), every SEO field with live character counters, Google and social previews, live SEO checks and score, a copyable JSON-LD snippet.
- **Review:** tick the checklist and approve, or request changes with notes. Approval is tied to a hash of the content: any later edit readers would see voids it.
- **Publish:** to their own site (copies the file into the configured content folder), dev.to, or Hashnode, each with a payload preview. Plus "Copy for manual posting" for Medium, LinkedIn and Substack.
- **Site audit:** triage findings from the seo-audit skill (status, priority, notes).
- **Settings:** site URL, blog path, product sources, publish targets.

## CLI
```bash
python3 STUDIO init                                  # config + articles folder
python3 STUDIO new <slug> --title "…" --keyword "…"  # new draft
python3 STUDIO check [<slug>]                        # SEO report (JSON)
python3 STUDIO publish <slug> --to site|devto|hashnode --dry-run
```
`publish` without `--dry-run` posts publicly. Run it only when the user explicitly asks, only for approved articles, and only after showing the dry-run output. It refuses unapproved or changed-since-approval articles anyway. There is no approve command: approval happens in the UI.
