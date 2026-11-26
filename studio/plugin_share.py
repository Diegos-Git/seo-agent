"""Share tab: set the plugin's author / GitHub details and publish the plugin to GitHub.

Edits the plugin's own files (plugin.json, marketplace.json, LICENSE, README.md, GUIDE.md)
so people never have to open them.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_JSON = PLUGIN_ROOT / ".claude-plugin" / "plugin.json"
MARKET_JSON = PLUGIN_ROOT / ".claude-plugin" / "marketplace.json"
TEXT_FILES = ["README.md", "GUIDE.md"]

PH_NAME, PH_USER = "YOUR_NAME", "YOUR_GITHUB_USER"
USER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


class ShareError(Exception):
    pass


def _run(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=PLUGIN_ROOT, capture_output=True, text=True, timeout=timeout)


def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, data: dict) -> None:
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def current_identity() -> dict:
    pj = _read_json(PLUGIN_JSON)
    name = (pj.get("author") or {}).get("name", "")
    m = re.search(r"github\.com/([^/]+)/([^/#?]+)", pj.get("repository", ""))
    user, repo = (m.group(1), m.group(2)) if m else (PH_USER, "seo-agent")
    return {
        "name": "" if name == PH_NAME else name,
        "github_user": "" if user == PH_USER else user,
        "repo": repo,
        "_raw": {"name": name, "user": user, "repo": repo},
    }


def set_identity(name: str, user: str, repo: str) -> dict:
    name, user, repo = name.strip(), user.strip().lstrip("@"), (repo.strip() or "seo-agent")
    if not name or len(name) > 100 or "\n" in name:
        raise ShareError("Enter your name (up to 100 characters).")
    if not USER_RE.match(user):
        raise ShareError("That doesn't look like a GitHub username. Use letters, numbers and single hyphens.")
    if not REPO_RE.match(repo):
        raise ShareError("Repository names can use letters, numbers, dots, hyphens and underscores.")
    old = current_identity()["_raw"]
    url = f"https://github.com/{user}/{repo}"

    pj = _read_json(PLUGIN_JSON)
    pj["author"] = {**(pj.get("author") or {}), "name": name}
    pj["homepage"] = url
    pj["repository"] = url
    _write_json(PLUGIN_JSON, pj)

    mj = _read_json(MARKET_JSON)
    mj["owner"] = {**(mj.get("owner") or {}), "name": name}
    _write_json(MARKET_JSON, mj)

    lic = PLUGIN_ROOT / "LICENSE"
    if lic.exists():
        text = re.sub(r"^(Copyright \(c\) \d{4}) .*$", lambda m: f"{m.group(1)} {name}", lic.read_text(encoding="utf-8"), count=1, flags=re.M)
        lic.write_text(text, encoding="utf-8")

    for fname in TEXT_FILES:
        p = PLUGIN_ROOT / fname
        if not p.exists():
            continue
        t = p.read_text(encoding="utf-8")
        for old_user in {old["user"], PH_USER}:
            for old_repo in {old["repo"], "seo-agent"}:
                t = t.replace(f"{old_user}/{old_repo}", f"{user}/{repo}")
            t = t.replace(f"github.com/{old_user}/", f"github.com/{user}/")
        t = t.replace(PH_USER, user)
        p.write_text(t, encoding="utf-8")

    _commit(f"Set author to {name} and repository to {user}/{repo}", name, user)
    return status()


def _git_ready() -> None:
    if not shutil.which("git"):
        raise ShareError("Git isn't installed. On a Mac, installing GitHub Desktop or Xcode tools adds it.")
    if not (PLUGIN_ROOT / ".git").exists():
        r = _run(["git", "init", "-b", "main"])
        if r.returncode:
            raise ShareError("Couldn't set up git: " + r.stderr.strip())


def _commit(message: str, name: str = "", user: str = "") -> bool:
    _git_ready()
    _run(["git", "add", "-A"])
    if _run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        return False
    cfg = []
    if not _run(["git", "config", "user.email"]).stdout.strip() and user:
        cfg = ["-c", f"user.name={name or user}", "-c", f"user.email={user}@users.noreply.github.com"]
    r = _run(["git", *cfg, "commit", "-m", message])
    if r.returncode:
        raise ShareError("Couldn't save the change in git: " + (r.stderr or r.stdout).strip()[:300])
    return True


def status() -> dict:
    ident = current_identity()
    gh = shutil.which("gh")
    gh_login = ""
    if gh:
        r = _run(["gh", "api", "user", "--jq", ".login"], timeout=20)
        gh_login = r.stdout.strip() if r.returncode == 0 else ""
    remote = ""
    if (PLUGIN_ROOT / ".git").exists():
        remote = _run(["git", "remote", "get-url", "origin"]).stdout.strip()
    unpushed = None
    if remote:
        r = _run(["git", "status", "-sb"])
        unpushed = "ahead" in r.stdout.splitlines()[0] if r.stdout else None
    user, repo = ident["github_user"], ident["repo"]
    return {
        "name": ident["name"],
        "github_user": user,
        "repo": repo,
        "configured": bool(ident["name"] and user),
        "repo_url": f"https://github.com/{user}/{repo}" if user else "",
        "install": [f"/plugin marketplace add {user or PH_USER}/{repo}", "/plugin install seo-agent@seo-agent"],
        "plugin_root": str(PLUGIN_ROOT),
        "git": bool(shutil.which("git")),
        "gh": bool(gh),
        "gh_login": gh_login,
        "remote": remote,
        "unpushed": unpushed,
        "platform": sys.platform,
    }


def publish(visibility: str) -> dict:
    st = status()
    if not st["configured"]:
        raise ShareError("Save your name and GitHub username first.")
    if not st["gh"]:
        raise ShareError("One-click publishing needs the GitHub CLI. Use GitHub Desktop instead (steps below).")
    if not st["gh_login"]:
        raise ShareError("Sign in to GitHub first (button below).")
    if st["gh_login"].lower() != st["github_user"].lower():
        raise ShareError(f"You're signed in to GitHub as {st['gh_login']}, but the plugin says {st['github_user']}. Change one so they match.")
    _commit("Update SEO agent", st["name"], st["github_user"])
    if st["remote"]:
        r = _run(["git", "push", "-u", "origin", "HEAD"], timeout=180)
    else:
        flag = "--private" if visibility == "private" else "--public"
        r = _run(["gh", "repo", "create", st["repo"], flag, "--source=.", "--remote=origin", "--push",
                  "--description", "SEO agent for Claude Code with a human-approval review UI"], timeout=180)
    if r.returncode:
        raise ShareError("GitHub said: " + (r.stderr or r.stdout).strip()[:400])
    return status()


def open_folder() -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(PLUGIN_ROOT)])
    elif sys.platform.startswith("win"):
        subprocess.Popen(["explorer", str(PLUGIN_ROOT)])
    else:
        subprocess.Popen(["xdg-open", str(PLUGIN_ROOT)])


def github_sign_in() -> None:
    """Open a Terminal window running the GitHub CLI's browser sign-in (macOS)."""
    if sys.platform != "darwin":
        raise ShareError("Run `gh auth login --web` in a terminal to sign in.")
    if not shutil.which("gh"):
        raise ShareError("The GitHub CLI isn't installed.")
    subprocess.Popen(["osascript", "-e", 'tell application "Terminal" to do script "gh auth login --web --git-protocol https"',
                      "-e", 'tell application "Terminal" to activate'])
