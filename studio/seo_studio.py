#!/usr/bin/env python3
"""SEO Studio: a local review-and-publish UI plus a CLI for the SEO agent.

  python3 seo_studio.py init                      # create seo-agent.config.json and folders
  python3 seo_studio.py serve [--port 4417]       # open the studio at http://127.0.0.1:4417
  python3 seo_studio.py new <slug> --title ... --keyword ...
  python3 seo_studio.py check [<slug>]            # SEO report as JSON
  python3 seo_studio.py publish <slug> --to devto|hashnode|site [--dry-run]

Run from your website's project folder, or pass --root.
Approval is only possible from the studio UI, after a person ticks the review checklist.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seo_lib as lib  # noqa: E402
import plugin_share as share  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"


def make_handler(root: Path):
    class Handler(BaseHTTPRequestHandler):
        server_version = "SEOStudio/0.1"

        def log_message(self, fmt, *args):  # quieter console
            if os.environ.get("SEO_STUDIO_VERBOSE"):
                super().log_message(fmt, *args)

        # ---- helpers
        def _send(self, code: int, data, ctype="application/json"):
            body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text/", "application/json")) else ""))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json_body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}") if n else {}

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").split(":")[0]
            return host in ("127.0.0.1", "localhost")

        # ---- routes
        def do_GET(self):
            if not self._host_ok():
                return self._send(403, {"error": "Forbidden host"})
            path = urlparse(self.path).path
            cfg = lib.load_config(root)
            try:
                if path == "/api/state":
                    return self._send(200, {
                        "root": str(root),
                        "config": cfg,
                        "has_config": (root / lib.CONFIG_NAME).exists(),
                        "env": {"DEVTO_API_KEY": bool(os.environ.get("DEVTO_API_KEY")),
                                "HASHNODE_TOKEN": bool(os.environ.get("HASHNODE_TOKEN"))},
                        "checklist": [{"key": k, "label": l} for k, l in lib.APPROVAL_CHECKLIST],
                    })
                if path == "/api/articles":
                    return self._send(200, lib.list_articles(root, cfg))
                if path.startswith("/api/articles/"):
                    return self._send(200, lib.read_article(root, cfg, path.rsplit("/", 1)[1]))
                if path == "/api/audit":
                    return self._send(200, lib.load_audit(root, cfg))
                if path == "/api/share":
                    return self._send(200, share.status())
                if path.startswith("/api/preview/"):
                    parts = path.split("/")
                    return self._send(200, lib.build_payload(parts[4], *_load(root, cfg, parts[3]), cfg))
            except FileNotFoundError:
                return self._send(404, {"error": "Not found"})
            except (ValueError, lib.PublishError) as e:
                return self._send(400, {"error": str(e)})
            # static files
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            f = (STATIC / rel).resolve()
            if STATIC in f.parents and f.is_file():
                return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
            return self._send(404, {"error": "Not found"})

        def do_POST(self):
            # Custom header blocks cross-site requests from other web pages (no CORS is offered).
            if not self._host_ok() or self.headers.get("X-SEO-Studio") != "1":
                return self._send(403, {"error": "Forbidden"})
            path = urlparse(self.path).path
            cfg = lib.load_config(root)
            try:
                data = self._json_body()
                if path == "/api/check":
                    meta = data.get("meta") or {}
                    return self._send(200, {"checks": lib.run_checks(meta, data.get("body", ""), cfg),
                                            "canonical": lib.canonical_for(meta, cfg)})
                if path == "/api/articles":
                    return self._send(200, lib.create_article(root, cfg, data.get("slug", ""), data.get("title", ""), data.get("keyword", "")))
                if path.startswith("/api/articles/"):
                    parts = path.strip("/").split("/")  # api, articles, id, [action]
                    aid = parts[2]
                    action = parts[3] if len(parts) > 3 else "save"
                    if action == "save":
                        return self._send(200, lib.save_article(root, cfg, aid, data["meta"], data["body"]))
                    if action == "approve":
                        return self._send(200, lib.approve(root, cfg, aid, data.get("reviewer", ""), data.get("checklist", {})))
                    if action == "request-changes":
                        return self._send(200, lib.request_changes(root, cfg, aid, data.get("notes", "")))
                    if action == "publish":
                        return self._send(200, lib.publish(root, cfg, aid, data.get("target", ""), bool(data.get("dry_run"))))
                if path == "/api/audit":
                    lib.save_audit(root, cfg, data)
                    return self._send(200, lib.load_audit(root, cfg))
                if path == "/api/config":
                    lib.save_config(root, data)
                    return self._send(200, lib.load_config(root))
                if path == "/api/share/identity":
                    return self._send(200, share.set_identity(data.get("name", ""), data.get("github_user", ""), data.get("repo", "")))
                if path == "/api/share/publish":
                    return self._send(200, share.publish(data.get("visibility", "public")))
                if path == "/api/share/open-folder":
                    share.open_folder()
                    return self._send(200, {"ok": True})
                if path == "/api/share/sign-in":
                    share.github_sign_in()
                    return self._send(200, {"ok": True})
            except share.ShareError as e:
                return self._send(400, {"error": str(e)})
            except FileNotFoundError:
                return self._send(404, {"error": "Not found"})
            except (ValueError, KeyError, lib.PublishError) as e:
                return self._send(400, {"error": str(e)})
            return self._send(404, {"error": "Not found"})

    return Handler


def _load(root, cfg, aid):
    a = lib.read_article(root, cfg, aid)
    return a["meta"], a["body"]


def cmd_init(root: Path):
    cfg_path = root / lib.CONFIG_NAME
    if cfg_path.exists():
        print(f"{cfg_path} already exists")
    else:
        lib.save_config(root, lib.DEFAULT_CONFIG)
        print(f"Created {cfg_path}. Set site_url and product details in it or in the studio's Settings tab.")
    cfg = lib.load_config(root)
    lib.articles_dir(root, cfg).mkdir(parents=True, exist_ok=True)
    print(f"Articles folder: {lib.articles_dir(root, cfg)}")


def main(argv=None):
    p = argparse.ArgumentParser(description="SEO Studio")
    p.add_argument("--root", default=os.getcwd(), help="website project folder (default: current folder)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=4417)
    s.add_argument("--no-open", action="store_true")
    n = sub.add_parser("new")
    n.add_argument("slug")
    n.add_argument("--title", default="")
    n.add_argument("--keyword", default="")
    c = sub.add_parser("check")
    c.add_argument("slug", nargs="?")
    pub = sub.add_parser("publish")
    pub.add_argument("slug")
    pub.add_argument("--to", required=True, choices=["devto", "hashnode", "site"])
    pub.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    root = Path(args.root).resolve()
    cfg = lib.load_config(root)

    try:
        if args.cmd == "init":
            cmd_init(root)
        elif args.cmd == "serve":
            url = f"http://127.0.0.1:{args.port}/"
            try:
                httpd = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(root))
            except OSError:
                print(f"SEO Studio is already running at {url}. Opening it.")
                if not args.no_open:
                    webbrowser.open(url)
                return 0
            print(f"SEO Studio running at {url}  (project: {root})  Ctrl+C to stop")
            if not args.no_open:
                webbrowser.open(url)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
        elif args.cmd == "new":
            a = lib.create_article(root, cfg, args.slug, args.title, args.keyword)
            print(json.dumps({"created": str(lib.articles_dir(root, cfg) / f"{a['id']}.md")}))
        elif args.cmd == "check":
            if args.slug:
                a = lib.read_article(root, cfg, args.slug)
                print(json.dumps({"id": a["id"], "status": a["meta"]["status"], "approval": a["approval"], **a["checks"]}, indent=2))
            else:
                print(json.dumps(lib.list_articles(root, cfg), indent=2))
        elif args.cmd == "publish":
            print(json.dumps(lib.publish(root, cfg, args.slug, args.to, args.dry_run), indent=2, ensure_ascii=False))
    except (ValueError, FileNotFoundError, lib.PublishError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
