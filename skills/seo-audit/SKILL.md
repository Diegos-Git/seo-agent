---
name: seo-audit
description: Run a full SEO audit of the website in the current project and record findings in .seo/audit.json for review in SEO Studio. Use when asked to audit, check, or find SEO problems on a site.
---

# SEO audit

Audit the site in this repository and write the findings where SEO Studio can show them.

## 1. Understand the site
- Identify the framework (Next.js, Astro, Hugo, Jekyll, WordPress theme, plain HTML…) and how pages, layouts and metadata are produced.
- Read `seo-agent.config.json` if it exists (site URL, blog path, product sources). If it doesn't, run `python3 <studio>/seo_studio.py init` (see "Finding the studio" below) and ask the user for the site URL.
- If the site is deployed and the user has given a URL, you may fetch public pages to compare against the source. If the site runs locally and Lighthouse is available (`npx lighthouse`), measure Core Web Vitals.

## 2. Check, in this order
1. **Indexing:** robots.txt, sitemap.xml (exists, lists canonical URLs, referenced in robots.txt), stray `noindex`, canonical tags, redirect chains, 404s in internal links, duplicate URLs (trailing slash, www, query params).
2. **Rendering:** key content and links present in server HTML, not only after client JS.
3. **Performance:** image formats and sizes, lazy loading, render-blocking scripts, fonts, bundle size, caching headers.
4. **Mobile:** viewport meta, tap targets, layout overflow.
5. **Structured data:** presence and validity of JSON-LD for the page types present.
6. **On-page, per template and per important page:** title (≤ 60 chars, unique), meta description (70 to 155, unique), single H1, heading order, alt text, Open Graph and Twitter tags, `lang` attribute.
7. **Internal linking:** orphan pages, click depth, anchor text.
8. **Content:** thin pages (< 300 words of unique content), duplicates, outdated dates or versions, missing pages for obvious product queries (pricing, alternatives, integrations, use cases, docs).
9. **AI search:** AI crawler rules in robots.txt, answer-first page structure.

## 3. Record findings
Write `.seo/audit.json` (path from config `audit_file`). Keep the `status` and `notes` of findings that already exist with the same `id`, because the user may have triaged them.

```json
{
  "generated_at": "2026-01-01T12:00:00Z",
  "site": "https://example.com",
  "findings": [
    {
      "id": "sitemap-missing",
      "category": "Indexing",
      "severity": "high",
      "title": "No sitemap.xml",
      "detail": "Search engines have to discover pages by crawling links alone.",
      "location": "public/",
      "recommendation": "Generate sitemap.xml at build time and reference it in robots.txt.",
      "auto_fixable": true,
      "status": "open",
      "notes": ""
    }
  ]
}
```
- `severity`: `high` = blocks indexing or ranking site-wide; `medium` = hurts important pages; `low` = polish.
- `id`: stable kebab-case, so re-running the audit updates rather than duplicates.
- Be concrete: name files, templates and URLs. One finding per problem, not per page (list the affected pages in `detail`).

## 4. Report
Summarize the top five findings in chat, say how many are auto-fixable, and tell the user to open SEO Studio → **Site audit** to triage (start it with the seo-studio skill). Ask before fixing anything that changes visible copy. Fix technical items only when the user says to, then mark them `"status": "fixed"`.

## Finding the studio
The CLI lives in this plugin at `studio/seo_studio.py`: two folders up from this skill's base directory, or `$CLAUDE_PLUGIN_ROOT/studio/seo_studio.py` when that variable is set. Always run it from the website project root.
