# Building and using the SEO agent, step by step

This explains how the project is put together and how to run it, from zero to a published article.

## Part 1: How it's built

| Piece | File | Job |
|---|---|---|
| Plugin manifest | `.claude-plugin/plugin.json` | Tells Claude Code what this plugin is |
| Marketplace | `.claude-plugin/marketplace.json` | Lets people install it straight from the GitHub repo |
| Agent | `agents/seo.md` | The SEO roadmap and hard rules (never approve, never auto-post) |
| Skill: audit | `skills/seo-audit/SKILL.md` | Audits the site and writes `.seo/audit.json` |
| Skill: write | `skills/write-article/SKILL.md` | Query → research → draft → humanize → fact-check → submit |
| Skill: studio | `skills/seo-studio/SKILL.md` | Starts the UI and explains the CLI |
| Studio | `studio/seo_studio.py`, `studio/seo_lib.py`, `studio/static/` | Local web UI, SEO checks, approval and publishing |
| Guard hook | `hooks/hooks.json`, `hooks/guard_approval.py` | Blocks Claude from approving articles |
| Example | `example/` | A demo project to try the studio on |

### The approval model
1. Claude writes an article and sets `status: "review"`.
2. You open it in SEO Studio. Live checks flag blocking problems: missing description, missing alt text, unresolved `[TODO]` notes.
3. You tick the four-item checklist, enter your name and click **Approve**. The server stores a SHA-256 hash of everything readers will see.
4. Publishing compares that hash to the current file. Any later change to the title, body, description, slug and so on means **re-approval required**.
5. If you click **Request changes**, your notes are saved in the file, and Claude addresses them when you ask.

## Part 2: Try it locally (5 minutes)

```bash
cd ~/seo-agent
python3 studio/seo_studio.py --root example serve
```
Open <http://127.0.0.1:4417>. Edit the sample article, watch the score and previews update, then approve it and click **Preview** next to dev.to to see the exact payload.

To use it as a plugin before publishing it, load it from the folder:

```bash
claude --plugin-dir ~/seo-agent
```

## Part 3: Use it on your real site

1. `cd` into your website repo and start Claude Code (with the plugin installed or loaded).
2. Say: **“Set up the SEO agent for this site. The URL is https://… and the docs are in docs/.”**
3. Say: **“Run an SEO audit.”** Triage in Studio → **Site audit**. Then say **“Fix the high-priority auto-fixable findings.”**
4. Say: **“Suggest five article topics based on real searches.”** Pick one, then: **“Write it.”**
5. Say: **“Open SEO Studio.”** Review, edit and approve, or request changes.
6. Publish:
   - **Your site:** set the output folder in Settings, click **Publish**, then commit and deploy as usual.
   - **dev.to / Hashnode:** quit the studio, then run `export DEVTO_API_KEY=…` and start the studio again in the same shell.
   - **Medium / LinkedIn / Substack:** click **Copy for manual posting**. For Medium, use *Import a story* on your live URL, which sets the canonical link.
7. Publish to your own site first. Cross-post a few days later, once Google has indexed the original.

## Part 4: Open-source it

1. Replace `YOUR_NAME` and `YOUR_GITHUB_USER` in `.claude-plugin/*.json`, `LICENSE` and `README.md`.
2. Add a screenshot of the studio to the README (`docs/screenshot.png`).
3. Create and push the repo:
   ```bash
   gh repo create seo-agent --public --source=. --push
   gh release create v0.1.0 --notes "First release"
   ```
4. Add topics: `claude-code`, `claude-code-plugin`, `seo`, `content-marketing`.
5. Test a clean install: `/plugin marketplace add YOUR_GITHUB_USER/seo-agent`, then `/plugin install seo-agent@seo-agent`.
6. Share it on community lists (awesome-claude-code), r/ClaudeAI, and a Show HN post, with a demo GIF.

## Part 5: Recommended cadence

- **Weekly:** re-run the audit (you could set this up with `/schedule`) and triage new findings.
- **1 to 4 articles a month**, each reviewed properly. Quality beats volume.
- **Monthly:** check Search Console for queries ranking in positions 5 to 20, and ask Claude to improve those pages.
