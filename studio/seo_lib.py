"""Core library for SEO Studio: articles, frontmatter, SEO checks, approval, publishing.

Standard library only, so the plugin works anywhere python3 exists.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

CONFIG_NAME = "seo-agent.config.json"

DEFAULT_CONFIG = {
    "site_url": "https://example.com",
    "blog_path": "/blog/",
    "articles_dir": "content/articles",
    "audit_file": ".seo/audit.json",
    "default_author": "",
    "product": {
        "name": "",
        "description": "",
        "sources": ["README.md", "docs/"],
    },
    "site": {
        "output_dir": "",
        "filename_pattern": "{slug}.md",
        "frontmatter_map": {
            "title": "title",
            "description": "description",
            "date": "date",
            "tags": "tags",
            "cover_image": "image",
            "cover_alt": "imageAlt",
            "canonical_url": "canonical",
            "author": "author",
        },
    },
    "devto": {"enabled": True},
    "hashnode": {"enabled": False, "publication_id": ""},
}

# Field order when writing frontmatter, so files stay readable and diffs stay small.
FIELD_ORDER = [
    "title", "slug", "description", "keyword", "secondary_keywords", "tags",
    "author", "date", "updated_at", "canonical_url", "cover_image", "cover_alt",
    "status", "review_notes", "approved_by", "approved_at", "approved_hash",
    "published",
]

# Fields that do not change what readers see, so editing them does not void approval.
APPROVAL_EXEMPT = {
    "status", "review_notes", "approved_by", "approved_at", "approved_hash",
    "published", "updated_at",
}

EDITABLE_STATUSES = {"draft", "review", "changes_requested"}
ALL_STATUSES = ["draft", "review", "changes_requested", "approved", "published"]

APPROVAL_CHECKLIST = [
    ("read_fully", "I read the whole article"),
    ("facts_checked", "Every product claim is accurate"),
    ("no_fabrication", "No invented stats, quotes, testimonials or sources"),
    ("useful", "It answers the target query better than what ranks now"),
]

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


# --------------------------------------------------------------------------- config

def load_config(root: Path) -> dict:
    path = root / CONFIG_NAME
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if path.exists():
        _deep_merge(cfg, json.loads(path.read_text(encoding="utf-8")))
    return cfg


def save_config(root: Path, cfg: dict) -> None:
    (root / CONFIG_NAME).write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _deep_merge(base: dict, extra: dict) -> None:
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v


def articles_dir(root: Path, cfg: dict) -> Path:
    return (root / cfg["articles_dir"]).resolve()


# --------------------------------------------------------------------------- frontmatter

def _scalar(raw: str):
    raw = raw.strip()
    if raw == "":
        return ""
    try:
        return json.loads(raw)
    except ValueError:
        pass
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        return [_scalar(p) for p in inner.split(",")] if inner else []
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"":
        return raw[1:-1]
    if raw in ("true", "false"):
        return raw == "true"
    if raw in ("null", "~"):
        return None
    return raw


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Parse a simple YAML frontmatter block (scalars, lists, JSON-style values)."""
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return {}, text
    lines = text.split("\n")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return {}, text
    meta: dict = {}
    key = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1] in (" ", "\t") and key is not None:
            item = line.strip()
            if item.startswith("- "):
                if not isinstance(meta.get(key), list):
                    meta[key] = []
                meta[key].append(_scalar(item[2:]))
            continue
        if ":" in line:
            k, _, v = line.partition(":")
            key = k.strip()
            meta[key] = _scalar(v)
    body = "\n".join(lines[end + 1:]).lstrip("\n")
    return meta, body


def serialize(meta: dict, body: str) -> str:
    keys = [k for k in FIELD_ORDER if k in meta] + sorted(k for k in meta if k not in FIELD_ORDER)
    out = ["---"]
    for k in keys:
        v = meta[k]
        if v is None or v == {}:
            continue
        out.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")
    out.append("---")
    return "\n".join(out) + "\n\n" + body.strip() + "\n"


# --------------------------------------------------------------------------- articles

def publish_context(meta: dict, cfg: dict) -> dict:
    """Everything outside the article file that changes what gets published.

    Approval covers this too, so changing a setting after approval (like the site URL,
    which the canonical link is built from) counts as new content and needs re-approval.
    """
    site = cfg.get("site") or {}
    return {
        "canonical": canonical_for(meta, cfg),
        "site_output_dir": site.get("output_dir", ""),
        "site_filename_pattern": site.get("filename_pattern", ""),
        "site_frontmatter_map": site.get("frontmatter_map", {}),
        "hashnode_publication_id": (cfg.get("hashnode") or {}).get("publication_id", ""),
    }


def content_hash(meta: dict, body: str, cfg: dict) -> str:
    visible = {k: v for k, v in meta.items() if k not in APPROVAL_EXEMPT}
    blob = json.dumps({"meta": visible, "publish": publish_context(meta, cfg)}, sort_keys=True, ensure_ascii=False)
    blob += "\n" + body.strip()
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def canonical_for(meta: dict, cfg: dict) -> str:
    if meta.get("canonical_url"):
        return meta["canonical_url"]
    base = cfg["site_url"].rstrip("/") + "/" + cfg["blog_path"].strip("/")
    return base.rstrip("/") + "/" + (meta.get("slug") or "") + ("/" if meta.get("slug") else "")


def _article_path(root: Path, cfg: dict, article_id: str) -> Path:
    if not SLUG_RE.match(article_id or ""):
        raise ValueError("Article id must be lowercase letters, numbers and hyphens")
    path = articles_dir(root, cfg) / f"{article_id}.md"
    if articles_dir(root, cfg) not in path.resolve().parents:
        raise ValueError("Invalid article path")
    return path


def approval_state(meta: dict, body: str, cfg: dict) -> dict:
    status = meta.get("status", "draft")
    if status not in ("approved", "published"):
        return {"approved": False, "valid": False, "stale": False}
    valid = meta.get("approved_hash") == content_hash(meta, body, cfg)
    return {"approved": True, "valid": valid, "stale": not valid}


def read_article(root: Path, cfg: dict, article_id: str) -> dict:
    path = _article_path(root, cfg, article_id)
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    meta.setdefault("status", "draft")
    meta.setdefault("slug", article_id)
    return {
        "id": article_id,
        "meta": meta,
        "body": body,
        "approval": approval_state(meta, body, cfg),
        "canonical": canonical_for(meta, cfg),
        "checks": run_checks(meta, body, cfg),
        "mtime": path.stat().st_mtime,
    }


def list_articles(root: Path, cfg: dict) -> list[dict]:
    d = articles_dir(root, cfg)
    if not d.exists():
        return []
    items = []
    for p in sorted(d.glob("*.md")):
        if not SLUG_RE.match(p.stem):
            continue
        a = read_article(root, cfg, p.stem)
        items.append({
            "id": a["id"],
            "title": a["meta"].get("title", ""),
            "keyword": a["meta"].get("keyword", ""),
            "status": a["meta"]["status"],
            "approval": a["approval"],
            "score": a["checks"]["score"],
            "words": a["checks"]["stats"]["words"],
            "mtime": a["mtime"],
            "published": a["meta"].get("published") or {},
        })
    items.sort(key=lambda x: -x["mtime"])
    return items


def save_article(root: Path, cfg: dict, article_id: str, meta: dict, body: str) -> dict:
    """Save edits. Never grants approval; edits to visible content revoke it."""
    path = _article_path(root, cfg, article_id)
    old_meta: dict = {}
    if path.exists():
        old_meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
    meta = dict(meta)
    # Approval fields can only be set by approve(); keep whatever is on disk.
    for k in ("approved_by", "approved_at", "approved_hash", "published"):
        if k in old_meta:
            meta[k] = old_meta[k]
        else:
            meta.pop(k, None)
    old_status = old_meta.get("status", "draft")
    requested = meta.get("status", old_status)
    if requested in ("approved", "published") and old_status not in ("approved", "published"):
        requested = old_status  # cannot self-approve through a save
    meta["status"] = requested
    if meta["status"] in ("approved", "published") and meta.get("approved_hash") != content_hash(meta, body, cfg):
        meta["status"] = "review"
        for k in ("approved_by", "approved_at", "approved_hash"):
            meta.pop(k, None)
    if meta["status"] not in ALL_STATUSES:
        meta["status"] = "draft"
    meta["updated_at"] = _now()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(serialize(meta, body), encoding="utf-8")
    return read_article(root, cfg, article_id)


def create_article(root: Path, cfg: dict, slug: str, title: str = "", keyword: str = "") -> dict:
    path = _article_path(root, cfg, slug)
    if path.exists():
        raise ValueError(f"Article '{slug}' already exists")
    meta = {
        "title": title, "slug": slug, "description": "", "keyword": keyword,
        "secondary_keywords": [], "tags": [], "author": cfg.get("default_author", ""),
        "date": _dt.date.today().isoformat(), "status": "draft",
    }
    return save_article(root, cfg, slug, meta, "Write the article here.\n")


def approve(root: Path, cfg: dict, article_id: str, reviewer: str, checklist: dict) -> dict:
    missing = [label for key, label in APPROVAL_CHECKLIST if not checklist.get(key)]
    if missing:
        raise ValueError("Approval checklist incomplete: " + "; ".join(missing))
    if not reviewer.strip():
        raise ValueError("Reviewer name is required")
    path = _article_path(root, cfg, article_id)
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    fails = [c for c in run_checks(meta, body, cfg)["checks"] if c["level"] == "fail"]
    if fails:
        raise ValueError("Fix blocking SEO issues first: " + "; ".join(c["label"] for c in fails))
    meta["status"] = "approved"
    meta["approved_by"] = reviewer.strip()
    meta["approved_at"] = _now()
    meta["review_notes"] = ""
    meta["approved_hash"] = content_hash(meta, body, cfg)
    path.write_text(serialize(meta, body), encoding="utf-8")
    return read_article(root, cfg, article_id)


def request_changes(root: Path, cfg: dict, article_id: str, notes: str) -> dict:
    path = _article_path(root, cfg, article_id)
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    meta["status"] = "changes_requested"
    meta["review_notes"] = notes.strip()
    for k in ("approved_by", "approved_at", "approved_hash"):
        meta.pop(k, None)
    path.write_text(serialize(meta, body), encoding="utf-8")
    return read_article(root, cfg, article_id)


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


# --------------------------------------------------------------------------- SEO checks

def _plain_text(md: str) -> str:
    md = re.sub(r"```.*?```", " ", md, flags=re.S)
    md = re.sub(r"`[^`]*`", " ", md)
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", md)
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"^#{1,6}\s*", "", md, flags=re.M)
    md = re.sub(r"[*_>#|-]", " ", md)
    return md


def _has_phrase(text: str, phrase: str) -> bool:
    return bool(phrase) and phrase.lower().strip() in text.lower()


def run_checks(meta: dict, body: str, cfg: dict) -> dict:
    kw = (meta.get("keyword") or "").strip()
    title = meta.get("title") or ""
    desc = meta.get("description") or ""
    slug = meta.get("slug") or ""
    tags = meta.get("tags") or []
    text = _plain_text(body)
    words = re.findall(r"[A-Za-z0-9'’]+", text)
    n_words = len(words)
    first_para = " ".join(words[:100])
    h1 = re.findall(r"^#\s+(.+)$", body, flags=re.M)
    h2 = re.findall(r"^##\s+(.+)$", body, flags=re.M)
    images = re.findall(r"!\[([^\]]*)\]\(([^)]*)\)", body)
    links = re.findall(r"(?<!!)\[[^\]]*\]\(([^)\s]+)[^)]*\)", body)
    site = cfg["site_url"].rstrip("/")
    internal = [l for l in links if l.startswith("/") or l.startswith(site)]
    external = [l for l in links if l.startswith("http") and not l.startswith(site)]
    sentences = [s for s in re.split(r"[.!?]+\s", text) if len(s.split()) > 2]
    avg_sentence = round(sum(len(s.split()) for s in sentences) / len(sentences), 1) if sentences else 0
    kw_count = len(re.findall(re.escape(kw.lower()), text.lower())) if kw else 0
    kw_words = len(kw.split()) or 1
    density = round(100 * kw_count * kw_words / n_words, 2) if n_words else 0
    canonical = canonical_for(meta, cfg)

    checks: list[dict] = []

    def add(cid, group, level, label, detail="", weight=1):
        checks.append({"id": cid, "group": group, "level": level, "label": label, "detail": detail, "weight": weight})

    # Search result
    if not title:
        add("title", "Search result", "fail", "Add a title", weight=3)
    elif len(title) > 60:
        add("title", "Search result", "warn", f"Title is {len(title)} characters", "Google usually cuts titles after about 60 characters.", 2)
    elif len(title) < 30:
        add("title", "Search result", "warn", f"Title is only {len(title)} characters", "30 to 60 gives room for the keyword and a reason to click.", 2)
    else:
        add("title", "Search result", "pass", f"Title length is good ({len(title)})", weight=2)
    if kw:
        if _has_phrase(title, kw):
            front = title.lower().find(kw.lower()) <= max(10, len(title) // 3)
            add("kw_title", "Search result", "pass" if front else "warn",
                "Keyword is in the title" + ("" if front else ", but not near the start"), weight=2)
        else:
            add("kw_title", "Search result", "warn", "Keyword is missing from the title", weight=2)
    if not desc:
        add("desc", "Search result", "fail", "Add a meta description", weight=2)
    elif len(desc) > 160:
        add("desc", "Search result", "warn", f"Description is {len(desc)} characters", "Keep it under about 155 so it isn't cut off.")
    elif len(desc) < 70:
        add("desc", "Search result", "warn", f"Description is only {len(desc)} characters", "70 to 155 characters works best.")
    else:
        add("desc", "Search result", "pass", f"Description length is good ({len(desc)})")
    if kw and desc:
        add("kw_desc", "Search result", "pass" if _has_phrase(desc, kw) else "warn",
            "Keyword is in the description" if _has_phrase(desc, kw) else "Keyword is missing from the description")
    if not SLUG_RE.match(slug):
        add("slug", "Search result", "fail", "Slug must be lowercase words separated by hyphens", weight=2)
    elif len(slug) > 75:
        add("slug", "Search result", "warn", "Slug is long", "Shorter URLs are easier to read and share.")
    else:
        kw_slug = all(w in slug.split("-") for w in re.findall(r"[a-z0-9]+", kw.lower())) if kw else True
        add("slug", "Search result", "pass" if kw_slug else "warn",
            "Slug looks good" if kw_slug else "Slug doesn't contain the keyword")
    if not canonical.startswith("https://"):
        add("canonical", "Search result", "warn", "Canonical URL should be an absolute https:// URL", canonical)
    elif "example.com" in canonical:
        add("canonical", "Search result", "warn", "Set your real site URL in Settings", canonical)
    else:
        add("canonical", "Search result", "pass", "Canonical URL is set", canonical)

    # Content
    todos = re.findall(r"\[TODO[^\]]*\]", body, flags=re.I)
    if todos:
        add("todos", "Content", "fail", f"{len(todos)} unresolved TODO note(s)", todos[0][:120], 3)
    if not kw:
        add("kw", "Content", "fail", "Set a focus keyword", "The one query this article should rank for.", 2)
    if n_words < 300:
        add("length", "Content", "warn", f"Only {n_words} words", "Most articles that rank cover the topic in 800+ words.", 2)
    elif n_words < 800:
        add("length", "Content", "warn", f"{n_words} words", "Fine for a narrow question; broad topics usually need more.")
    else:
        add("length", "Content", "pass", f"{n_words} words", weight=2)
    if kw:
        add("kw_intro", "Content", "pass" if _has_phrase(first_para, kw) else "warn",
            "Keyword appears in the first 100 words" if _has_phrase(first_para, kw) else "Use the keyword in the first 100 words", weight=2)
        if density > 3:
            add("density", "Content", "warn", f"Keyword density is {density}%", "This reads as stuffing. Aim for under 2.5%.")
        elif kw_count == 0:
            add("density", "Content", "warn", "Keyword never appears in the body")
        else:
            add("density", "Content", "pass", f"Keyword used {kw_count}× ({density}%)")
    if avg_sentence > 25:
        add("readability", "Content", "warn", f"Average sentence is {avg_sentence} words", "Break up long sentences.")
    elif sentences:
        add("readability", "Content", "pass", f"Average sentence is {avg_sentence} words")

    # Structure
    if len(h1) > 0:
        add("h1", "Structure", "warn", "Body contains an H1 (# heading)", "The title is the page's H1. Use ## for sections.")
    else:
        add("h1", "Structure", "pass", "No duplicate H1")
    if n_words >= 500 and len(h2) < 2:
        add("h2", "Structure", "warn", "Add section headings (##)", "Headings help readers skim and help search engines understand the page.")
    elif h2:
        add("h2", "Structure", "pass", f"{len(h2)} section headings")
    if kw and h2:
        hit = any(_has_phrase(h, kw) or len(set(kw.lower().split()) & set(h.lower().split())) >= max(1, kw_words - 1) for h in h2)
        add("kw_h2", "Structure", "pass" if hit else "warn",
            "Keyword (or close variant) is in a heading" if hit else "Put the keyword or a variant in at least one heading")
    if internal:
        add("internal", "Links & media", "pass", f"{len(internal)} internal link(s)")
    else:
        add("internal", "Links & media", "warn", "No internal links", "Link to at least one related page on your site.")
    add("external", "Links & media", "pass" if external else "info",
        f"{len(external)} external link(s)" if external else "No external sources cited", "Citing sources builds trust.")
    missing_alt = [src for alt, src in images if not alt.strip()]
    if missing_alt:
        add("alt", "Links & media", "fail", f"{len(missing_alt)} image(s) missing alt text", ", ".join(missing_alt[:3]), 2)
    elif images:
        add("alt", "Links & media", "pass", "All images have alt text")
    if meta.get("cover_image"):
        add("cover", "Links & media", "pass" if meta.get("cover_alt") else "warn",
            "Cover image set" if meta.get("cover_alt") else "Cover image needs alt text")
    else:
        add("cover", "Links & media", "warn", "No cover image", "Used for social previews and cross-posts.")

    # Distribution
    if not tags:
        add("tags", "Distribution", "warn", "Add 1 to 4 tags")
    elif len(tags) > 4:
        add("tags", "Distribution", "warn", f"{len(tags)} tags", "dev.to accepts at most 4; extras are dropped.")
    else:
        add("tags", "Distribution", "pass", f"{len(tags)} tag(s)")
    if not meta.get("author"):
        add("author", "Distribution", "warn", "Add an author", "A named author with a bio supports E-E-A-T.")

    scored = [c for c in checks if c["level"] != "info"]
    total = sum(c["weight"] for c in scored) or 1
    got = sum(c["weight"] * (1 if c["level"] == "pass" else 0.5 if c["level"] == "warn" else 0) for c in scored)
    return {
        "score": round(100 * got / total),
        "checks": checks,
        "stats": {
            "words": n_words, "reading_minutes": max(1, round(n_words / 230)), "h2": len(h2),
            "images": len(images), "internal_links": len(internal), "external_links": len(external),
            "keyword_count": kw_count, "keyword_density": density, "avg_sentence": avg_sentence,
        },
    }


# --------------------------------------------------------------------------- publishing

class PublishError(Exception):
    pass


def _require_approved(meta: dict, body: str, cfg: dict) -> None:
    state = approval_state(meta, body, cfg)
    if not state["approved"]:
        raise PublishError("Not approved. Approve it in SEO Studio first.")
    if not state["valid"]:
        raise PublishError("The article or its publish settings changed since approval. Re-approve it in SEO Studio first.")


def _http_json(url: str, payload: dict, headers: dict, method: str = "POST") -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 "User-Agent": "seo-agent-studio/0.1", **headers},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        raise PublishError(f"{url} returned {e.code}: {e.read().decode('utf-8', 'replace')[:500]}") from None
    except urllib.error.URLError as e:
        raise PublishError(f"Could not reach {url}: {e.reason}") from None


def _devto_tags(tags: list) -> list:
    out = []
    for t in tags:
        t = re.sub(r"[^a-z0-9]", "", str(t).lower())
        if t and t not in out:
            out.append(t)
    return out[:4]


def build_payload(target: str, meta: dict, body: str, cfg: dict) -> dict:
    canonical = canonical_for(meta, cfg)
    if target == "devto":
        art = {
            "title": meta.get("title", ""),
            "body_markdown": body,
            "published": True,
            "tags": _devto_tags(meta.get("tags") or []),
            "canonical_url": canonical,
            "description": meta.get("description", ""),
        }
        if meta.get("cover_image"):
            art["main_image"] = meta["cover_image"]
        return {"article": art}
    if target == "hashnode":
        inp = {
            "title": meta.get("title", ""),
            "subtitle": meta.get("description", "")[:150],
            "contentMarkdown": body,
            "publicationId": cfg["hashnode"].get("publication_id", ""),
            "slug": meta.get("slug", ""),
            "originalArticleURL": canonical,
            "tags": [{"slug": re.sub(r"[^a-z0-9-]", "", str(t).lower().replace(" ", "-")), "name": str(t)}
                     for t in (meta.get("tags") or [])[:5]],
        }
        if meta.get("cover_image"):
            inp["coverImageOptions"] = {"coverImageURL": meta["cover_image"]}
        return {
            "query": "mutation PublishPost($input: PublishPostInput!) { publishPost(input: $input) { post { id url } } }",
            "variables": {"input": inp},
        }
    if target == "site":
        fmap = cfg["site"]["frontmatter_map"]
        out = {}
        src = dict(meta, canonical_url=canonical)
        for ours, theirs in fmap.items():
            if src.get(ours) not in (None, "", []):
                out[theirs] = src[ours]
        return {"frontmatter": out, "body": body}
    raise PublishError(f"Unknown target '{target}'")


def publish(root: Path, cfg: dict, article_id: str, target: str, dry_run: bool = False) -> dict:
    path = _article_path(root, cfg, article_id)
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    _require_approved(meta, body, cfg)
    payload = build_payload(target, meta, body, cfg)
    if dry_run:
        return {"dry_run": True, "target": target, "payload": payload}

    published = meta.get("published") or {}
    if target == "devto":
        key = os.environ.get("DEVTO_API_KEY")
        if not key:
            raise PublishError("Set the DEVTO_API_KEY environment variable (dev.to → Settings → Extensions).")
        prev = (published.get("devto") or {}).get("id")
        url = f"https://dev.to/api/articles/{prev}" if prev else "https://dev.to/api/articles"
        res = _http_json(url, payload, {"api-key": key}, "PUT" if prev else "POST")
        published["devto"] = {"id": res.get("id"), "url": res.get("url"), "at": _now()}
    elif target == "hashnode":
        key = os.environ.get("HASHNODE_TOKEN")
        if not key:
            raise PublishError("Set the HASHNODE_TOKEN environment variable (Hashnode → Settings → Developer).")
        if not cfg["hashnode"].get("publication_id"):
            raise PublishError("Set your Hashnode publication ID in Settings.")
        if (published.get("hashnode") or {}).get("id"):
            raise PublishError("Already on Hashnode. Update it there to avoid a duplicate post.")
        res = _http_json("https://gql.hashnode.com", payload, {"Authorization": key})
        if res.get("errors"):
            raise PublishError("Hashnode: " + "; ".join(e.get("message", "") for e in res["errors"]))
        post = (((res.get("data") or {}).get("publishPost") or {}).get("post") or {})
        published["hashnode"] = {"id": post.get("id"), "url": post.get("url"), "at": _now()}
    elif target == "site":
        out_dir = cfg["site"].get("output_dir")
        if not out_dir:
            raise PublishError("Set the site output folder in Settings (for example src/content/blog).")
        dest_dir = (root / out_dir).resolve()
        if root.resolve() not in dest_dir.parents and dest_dir != root.resolve():
            raise PublishError("Site output folder must be inside the project.")
        name = cfg["site"]["filename_pattern"].format(slug=meta.get("slug", article_id), date=meta.get("date", ""))
        dest = dest_dir / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(serialize(payload["frontmatter"], payload["body"]), encoding="utf-8")
        published["site"] = {"path": str(dest.relative_to(root.resolve())), "url": canonical_for(meta, cfg), "at": _now()}

    meta["published"] = published
    meta["status"] = "published"
    path.write_text(serialize(meta, body), encoding="utf-8")
    return {"target": target, "result": published[target]}


# --------------------------------------------------------------------------- audit

def load_audit(root: Path, cfg: dict) -> dict:
    p = root / cfg["audit_file"]
    if not p.exists():
        return {"generated_at": None, "site": cfg["site_url"], "findings": []}
    return json.loads(p.read_text(encoding="utf-8"))


def save_audit(root: Path, cfg: dict, data: dict) -> None:
    p = root / cfg["audit_file"]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
