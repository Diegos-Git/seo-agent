---
name: write-article
description: Research, draft, humanize and fact-check one SEO article about the user's product, then submit it for human review in SEO Studio. Use when asked to write a blog post, article, guide or content about the product, or to address review notes on an article.
---

# Write an article for review

You produce **one** article per run that is good enough to rank because it is the most useful answer to a real query. You never approve or publish it; a person does that in SEO Studio.

Locate the CLI first: `studio/seo_studio.py`, two folders up from this skill's base directory (or `$CLAUDE_PLUGIN_ROOT/studio/seo_studio.py`). Call it `STUDIO` below and run it from the website project root. If `seo-agent.config.json` is missing, run `python3 STUDIO init` and ask the user for their site URL and product sources.

## 1. Pick the query
- If the user gave a topic, turn it into one focus keyword: the phrase a searcher would type.
- Otherwise, propose 3 to 5 candidates from real demand (Search Console data in the repo, autocomplete and "People also ask" via WebSearch, questions in the product's issues or forums). Prefer specific, long-tail queries the product truly answers. Let the user pick.
- Search the keyword and read the top results. Note what they cover, what they miss, and the format (guide, comparison, tutorial, list). Match the intent, and plan to cover what they miss.
- Check `python3 STUDIO check` so you don't duplicate an existing article's keyword.

## 2. Gather facts from the product
Read every source in `product.sources` from the config that relates to the topic: README, docs, changelog, pricing page, code. Write down the concrete facts you'll use: commands, config options, limits, real screenshots or examples. **Nothing about the product may be invented.** If you need a fact you can't find, write `[TODO: confirm …]` in the draft; the reviewer will resolve it.

## 3. Create and draft
```bash
python3 STUDIO new <slug> --title "<title>" --keyword "<focus keyword>"
```
This creates `<articles_dir>/<slug>.md`. Edit that file. Fill the frontmatter fields:
- `title` 30 to 60 chars, keyword near the start, worth clicking
- `description` 70 to 155 chars, includes the keyword, says what the reader gets
- `keyword`, `secondary_keywords` (2 to 5 related phrases), `tags` (1 to 4), `author` (from config `default_author`)
- `cover_image` + `cover_alt` only if a real image exists; don't invent URLs

Body rules:
- No H1 in the body (the title is the H1). Use `##` sections, `###` if needed.
- Answer the query directly in the first 100 words, using the keyword naturally.
- Concrete over generic: real commands, real config, real numbers from the docs, steps the reader can follow.
- At least one internal link to a relevant page on the site and outbound links to authoritative sources when citing facts.
- Images need alt text. Tables or lists for comparisons and steps.
- Mention the product where it helps the reader, not in every paragraph. Comparison articles must be fair to competitors and must not make claims about them that you can't source.
- Length: whatever covers the topic better than the current top results. Usually 900 to 2,000 words, shorter for narrow how-tos.

## 4. Humanize
If the `humanizer` skill is available, invoke it on the body (and description). Tell it to keep every fact, command, link and heading unchanged. If it isn't installed, review the draft yourself for staged openers, "not X but Y" contrasts, forced groups of three, inflated claims, sales language and filler, and rewrite those sentences plainly.

The goal is clear writing a reader trusts, not hiding that AI helped. If the user wants an AI-assistance disclosure line, add it.

## 5. Fact-check and score
- Re-read the draft against the product sources. Every product claim must trace to a source; fix or mark `[TODO: confirm]`.
- Run `python3 STUDIO check <slug>`. Fix every `fail` and as many `warn` items as make sense. Don't stuff keywords to raise the score.

## 6. Submit for review
Set `status: "review"` in the frontmatter (never `approved`). Then tell the user:
- the article's title, focus keyword, word count and SEO score
- any `[TODO: confirm]` items they need to resolve
- to review it in SEO Studio (start it with the seo-studio skill if it isn't running)

## Addressing review notes
When the user says to address notes, or the article's status is `changes_requested`: read `review_notes`, fix every point, run the check again, set `status: "review"`, and summarize what changed.

## Never
- Approve, or write `approved_*` fields (a hook blocks this).
- Publish unless the user asks in this conversation, and then only an approved article, with `publish --dry-run` shown first.
- Write more than one article per request unless the user explicitly asks for a batch. Even then, each one needs its own review.
