"""Repo name, template links, and factory version for the site shell.

Resolution order for the host repo (first hit wins): --repo, FACTORY_SITE_REPO,
GITHUB_REPOSITORY, the origin remote, the directory name, then "this repository".
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

DEFAULT_TEMPLATE_REPO = "Data-Science-Link/software_factory_template"
DEFAULT_TEMPLATE_REF = "main"
_SLUG = re.compile(r"^[A-Za-z0-9_.-]+$")
_USERINFO = re.compile(r"://[^/@]+@")


def _strip_userinfo(value):
    """Drop credentials that a remote URL may carry, before any parse or output."""
    return _USERINFO.sub("://", str(value))


def _parse_slug(value):
    """Return (owner, name) from owner/name or a github remote URL."""
    raw = _strip_userinfo(value).strip().rstrip("/")
    if raw.endswith(".git"):
        raw = raw[:-4]
    if not raw:
        return None
    match = re.search(r"github\.com[:/]([^/]+)/([^/\s]+)$", raw)
    if match:
        owner, name = match.group(1), match.group(2)
    elif raw.count("/") == 1 and ":" not in raw:
        owner, name = raw.split("/", 1)
    else:
        return None
    if not (_SLUG.match(owner) and _SLUG.match(name)):
        return None
    return owner, name


def _git_output(repo_root, args):
    try:
        out = subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True,
            text=True,
        )
    except OSError:
        return ""
    if out.returncode != 0:
        return ""
    return out.stdout.strip()


def _git_origin(repo_root):
    top = _git_output(repo_root, ["rev-parse", "--show-toplevel"])
    if not top:
        return ""
    return _git_output(top, ["config", "--get", "remote.origin.url"])


def git_describe(repo_root):
    described = _git_output(repo_root, ["describe", "--tags", "--always"])
    return described or "unknown"


def nearest_tag(repo_root):
    """Nearest tag only. A full `git describe` string is not a GitHub blob ref."""
    return _git_output(repo_root, ["describe", "--tags", "--abbrev=0"])


def _record(owner, name, source):
    full = "{}/{}".format(owner, name) if owner else name
    url = "https://github.com/{}".format(full) if owner else ""
    return {
        "owner": owner,
        "name": name,
        "full": full,
        "url": url,
        "source": source,
    }


def resolve_repo_identity(repo_root, cli_repo=None, env=None):
    """Return owner, name, full slug, https URL, and which source won."""
    if env is None:
        env = os.environ
    checks = []
    if cli_repo and str(cli_repo).strip():
        checks.append(("cli", str(cli_repo).strip()))
    site_repo = (env.get("FACTORY_SITE_REPO") or "").strip()
    if site_repo:
        checks.append(("FACTORY_SITE_REPO", site_repo))
    github_repo = (env.get("GITHUB_REPOSITORY") or "").strip()
    if github_repo:
        checks.append(("GITHUB_REPOSITORY", github_repo))
    origin = _git_origin(repo_root)
    if origin:
        checks.append(("git", origin))
    for source, raw in checks:
        parsed = _parse_slug(raw)
        if parsed:
            return _record(parsed[0], parsed[1], source)
    name = Path(repo_root).resolve().name
    if name and name not in (".", ".."):
        return _record("", name, "directory")
    return _record("", "this repository", "fallback")


def template_repo(env=None):
    if env is None:
        env = os.environ
    raw = (env.get("FACTORY_TEMPLATE_REPO") or "").strip()
    parsed = _parse_slug(raw) if raw else None
    if parsed:
        return "{}/{}".format(parsed[0], parsed[1])
    return DEFAULT_TEMPLATE_REPO


def template_ref(repo_root, identity, env=None):
    """Ref used in template-repo blob links.

    FACTORY_REF wins. Otherwise an exact tag is used only when this checkout
    is the template itself; product repos stay on main so the link resolves.
    """
    if env is None:
        env = os.environ
    pinned = (env.get("FACTORY_REF") or "").strip()
    if pinned:
        return pinned
    if identity and identity.get("full") == template_repo(env):
        tag = nearest_tag(repo_root)
        if tag:
            return tag
    return DEFAULT_TEMPLATE_REF


def factory_version(repo_root, env=None):
    """Footer version: FACTORY_REF when the build was given one, else git describe."""
    if env is None:
        env = os.environ
    pinned = (env.get("FACTORY_REF") or "").strip()
    if pinned:
        return pinned
    return git_describe(repo_root)


def template_link(path, repo_root=".", env=None, identity=None):
    """Absolute blob URL for a method doc. The host site never publishes these files."""
    if env is None:
        env = os.environ
    if identity is None:
        identity = resolve_repo_identity(repo_root, env=env)
    clean = str(path).lstrip("/")
    return "https://github.com/{}/blob/{}/{}".format(
        template_repo(env),
        template_ref(repo_root, identity, env),
        clean,
    )
