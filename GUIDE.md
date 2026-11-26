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

Double-click **Open SEO Studio.command** and click **Cancel** to open the demo. Or, from a terminal:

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

## Part 4: Open-source it (no code)

1. Double-click **Open SEO Studio.command** in the plugin folder. Click **Cancel** in the folder picker to open the demo.
2. Go to the **Share plugin** tab.
3. **Step 1:** enter your name and GitHub username, then click **Save details**. This updates the author, license and install links in every file.
4. **Step 2:** put it on GitHub.
   - If the GitHub CLI is installed, click **Sign in to GitHub** once, then **Publish to GitHub**.
   - Otherwise, follow the GitHub Desktop steps shown there: add the folder, then click **Publish repository**.
5. **Step 3:** copy the two install lines and send them to people.

Optional: add a screenshot of the studio to the README, and add the topics `claude-code`, `claude-code-plugin` and `seo` on the GitHub repo page.

## Part 5: Recommended cadence

- **Weekly:** re-run the audit (you could set this up with `/schedule`) and triage new findings.
- **1 to 4 articles a month**, each reviewed properly. Quality beats volume.
- **Monthly:** check Search Console for queries ranking in positions 5 to 20, and ask Claude to improve those pages.
