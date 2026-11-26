# SEO Agent for Claude Code

An SEO engineer that works inside your website's repo. It audits and fixes technical SEO, writes articles grounded in your product's own docs, and publishes **only after a person approves them** in SEO Studio, a local review UI.

- **Audit:** indexing, speed, structured data, on-page and content gaps. Findings go to a triage board.
- **Write:** one well-researched article at a time, fact-checked against your sources, then cleaned up by the [humanizer](#humanizer) skill.
- **Review:** edit every SEO field with live checks, Google and social previews, and JSON-LD. Approve with a checklist.
- **Publish:** to your own site, dev.to and Hashnode (free APIs), each cross-post with a canonical link back to you. Copy-ready text for Medium, LinkedIn and Substack.

> Approval is enforced three ways: the studio API only approves after the checklist is ticked, approval is tied to a hash of the content and the publish settings it goes out with (a later change to either voids it), and a Claude Code hook blocks Claude from writing approval fields or calling the approve endpoint.

## Install

```
/plugin marketplace add Diegos-Git/seo-agent
/plugin install seo-agent@seo-agent
```

Requires `python3` (3.9+). There's nothing else to install.

## Quick start

In your website's project folder, ask Claude:

1. **“Set up the SEO agent for this site.”** This creates `seo-agent.config.json`. Give it your site URL and where your product docs live.
2. **“Run an SEO audit.”** Findings land in `.seo/audit.json`.
3. **“Write an article about &lt;topic&gt;.”** A draft appears with status *Needs review*.
4. **“Open SEO Studio.”** Review, edit, approve and publish at <http://127.0.0.1:4417>.

Or double-click **Open SEO Studio.command** in the plugin folder and pick your site's folder. To share your own copy, use the studio's **Share plugin** tab: enter your name and GitHub username, then publish in a couple of clicks.

Or run the studio from a terminal:

```bash
python3 /path/to/seo-agent/studio/seo_studio.py serve
```

Try it on the bundled example:

```bash
python3 studio/seo_studio.py --root example serve
```

## Publishing keys

Set these in the shell **before** starting the studio. They are read from the environment and never stored.

| Target | Variable | Where to get it |
|---|---|---|
| dev.to | `DEVTO_API_KEY` | dev.to → Settings → Extensions → DEV Community API Keys |
| Hashnode | `HASHNODE_TOKEN` + publication ID in Settings | hashnode.com → Settings → Developer |
| Your site | none | Set the output folder in Settings, e.g. `src/content/blog` |

Use **Preview** next to any target to see the exact payload before posting.

## Article format

Articles are Markdown files with frontmatter in `content/articles/` (configurable):

```yaml
---
title: "Preview Environments for Pull Requests: A Setup Guide"
slug: "preview-environments-for-pull-requests"
description: "Set up preview environments for pull requests so reviewers can…"
keyword: "preview environments for pull requests"
secondary_keywords: ["pr preview deployments"]
tags: ["devops", "github"]
author: "Sam Rivera"
date: "2026-11-20"
status: "review"        # draft → review → (changes_requested) → approved → published
---
```

## CLI

```bash
seo_studio.py init                                  # config + folders
seo_studio.py serve [--port 4417] [--no-open]       # the UI
seo_studio.py new <slug> --title "…" --keyword "…"  # new draft
seo_studio.py check [<slug>]                        # SEO report as JSON
seo_studio.py publish <slug> --to site|devto|hashnode [--dry-run]
```

There is deliberately no `approve` command.

## Humanizer

The write-article skill uses a `humanizer` skill if you have one installed, and otherwise runs its own built-in pass. It isn't bundled here. Install one separately.

## What this won't do

- Post to Reddit, Hacker News, forums or social media. Community posts should come from you, and the agent will draft them.
- Mass-produce content. Google treats scaled, low-value content as spam whoever writes it, and that can sink your whole domain.
- Build backlinks. It suggests linkable assets and targets; relationships are on you.
- Guarantee rankings. Expect months, not days.

## Limits

The approval hook is a guardrail for Claude, not a security boundary against someone with shell access. Anyone who can edit files can edit files. The SEO score is a checklist that catches common mistakes, not a ranking prediction. The Hashnode integration uses its public GraphQL API (`publishPost`); if it changes, open an issue.

## Contributing

Issues and PRs are welcome. Keep the studio dependency-free (Python stdlib and vanilla JS).

## License

MIT
