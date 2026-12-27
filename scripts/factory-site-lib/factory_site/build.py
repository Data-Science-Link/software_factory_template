"""Load inputs, render pages, write redirects, copy assets."""
from __future__ import annotations

import argparse
import datetime
import os
import shutil
import sys
from pathlib import Path

import yaml

from .identity import factory_version, resolve_repo_identity, template_link
from .pages import PAGES
from .shell import render_page, render_tabs

REDIRECTS = (
    ("backlog.html", "financials.html#forecast"),
    ("dbt.html", "architecture.html#dbt"),
)
ASSETS = Path(__file__).resolve().parent / "assets"


class Context:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def build_time(now_arg, env=None):
    if now_arg:
        return now_arg
    if env is None:
        env = os.environ
    epoch = env.get("SOURCE_DATE_EPOCH")
    if epoch:
        try:
            return datetime.datetime.fromtimestamp(
                int(epoch), tz=datetime.timezone.utc
            ).strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, OSError):
            pass
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def load_models(repo_root):
    path = Path(repo_root) / ".factory" / "models.yaml"
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def redirect_page(target):
    safe = target.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        "<title>Redirect</title>\n"
        '<meta http-equiv="refresh" content="0; url={}">\n'.format(safe)
        + '<link rel="canonical" href="{}">\n'.format(safe)
        + '<meta name="robots" content="noindex">\n'
        "</head>\n"
        "<body>\n"
        '<p><a href="{}">Continue</a></p>\n'.format(safe)
        + "</body>\n"
        "</html>\n"
    )


def copy_assets(out_dir):
    dest = Path(out_dir) / "assets"
    dest.mkdir(parents=True, exist_ok=True)
    for path in sorted(ASSETS.iterdir()):
        if path.is_file():
            shutil.copyfile(path, dest / path.name)


def normalize_base_path(value):
    if value is None:
        return None
    raw = str(value).strip()
    if not raw or raw == "/":
        return None
    if not raw.endswith("/"):
        raw += "/"
    return raw


def render_site(
    repo_root,
    out_dir,
    data_dir,
    now,
    cli_repo,
    data_mode,
    base_path=None,
    env=None,
):
    if env is None:
        env = os.environ
    repo_root = Path(repo_root)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    identity = resolve_repo_identity(repo_root, cli_repo=cli_repo, env=env)
    factory_md_path = repo_root / ".factory" / "FACTORY.md"
    factory_md = ""
    if factory_md_path.is_file():
        factory_md = factory_md_path.read_text(encoding="utf-8")
    ctx = Context(
        repo_root=repo_root,
        data_dir=data_dir,
        out_dir=out_dir,
        identity=identity,
        data_mode=data_mode,
        build_time=now,
        factory_version=factory_version(repo_root, env),
        models_data=load_models(repo_root),
        factory_md=factory_md,
    )
    meta = {
        "data_mode": data_mode,
        "build_time": now,
        "factory_version": ctx.factory_version,
        "docs_url": template_link(".factory/DOCS.md", repo_root, env=env, identity=identity),
        "base_path": normalize_base_path(base_path),
    }
    written = []
    for page in PAGES:
        filename = page[0]
        content = page[3](ctx)
        html = render_page(identity, page, content, meta, render_tabs(PAGES, filename))
        (out_dir / filename).write_text(html, encoding="utf-8")
        written.append(filename)
    for filename, target in REDIRECTS:
        (out_dir / filename).write_text(redirect_page(target), encoding="utf-8")
        written.append(filename)
    copy_assets(out_dir)
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description="Render the factory dashboard site.")
    parser.add_argument("--out", default="site")
    parser.add_argument("--data", default="site-data")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--now", default=None, help="Pin the build time (UTC).")
    parser.add_argument("--repo", default=None, help="Host repo slug, owner/name.")
    parser.add_argument(
        "--data-mode",
        choices=("live", "sample"),
        default="live",
        help="sample labels fixture builds; live is the default.",
    )
    parser.add_argument(
        "--base-path",
        default=None,
        help="Pages mount path (e.g. /factory/). Omit or / for site root.",
    )
    args = parser.parse_args(argv)
    env = os.environ
    base_path = args.base_path
    if base_path is None and env.get("FACTORY_SITE_BASE_PATH"):
        base_path = env["FACTORY_SITE_BASE_PATH"]
    written = render_site(
        repo_root=args.repo_root,
        out_dir=args.out,
        data_dir=args.data,
        now=build_time(args.now),
        cli_repo=args.repo,
        data_mode=args.data_mode,
        base_path=base_path,
    )
    print("Wrote {}".format(", ".join(written)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
