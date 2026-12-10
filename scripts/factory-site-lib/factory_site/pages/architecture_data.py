"""Inputs for the Data & Architecture page. Diagrams and copy come from these structures."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[3]
TEMPLATE_ROOT = SCRIPTS_DIR.parent

# Marts that feed a site section. Every manifest mart must be here or in INTERNAL_MARTS.
FEEDS = {
    "fct_agent_runs": "Financials",
    "agg_spend_daily": "Financials",
    "agg_spend_weekly": "Financials",
    "agg_spend_monthly": "Financials",
    "agg_spend_by_issue": "Financials",
    "agg_spend_by_model": "Financials",
    "agg_spend_by_pr": "Financials",
    "fct_forecast_vs_actual": "Financials",
    "fct_planned_work_forecast": "Financials",
    "mart_spend_by_work_type": "Financials",
    "mart_model_efficiency": "Financials",
    "mart_monthly_cfo": "Financials",
    "rpt_run_rate": "Financials",
    "rpt_issue_target_compliance": "Financials",
    "rpt_forecast_summary": "Financials",
}
INTERNAL_MARTS = set()

# One sentence per singular test. A drift test fails when a new assert_*.sql has none.
SINGULAR_SENTENCES = {
    "assert_actions_minutes_under_warn": "Actions minutes stay under the warning percent of the monthly quota.",
    "assert_agg_spend_by_pr_matches_runs": "PR spend matches the sum of run costs that recorded a pull request.",
    "assert_agg_spend_by_pr_unique": "Each pull request and issue pair appears once.",
    "assert_actual_cost_non_negative": "Staging actual cost is never negative.",
    "assert_cfo_monthly_matches_runs": "Monthly CFO spend matches the sum of the underlying run costs.",
    "assert_cost_recomputes": "Recomputed cost from tokens times price matches the stored cost.",
    "assert_deepinfra_budget_under_warn": "Month-to-date variable spend stays under the warning percent of the monthly budget.",
    "assert_forecast_error_within_100pct": "Forecast error stays within 100 percent of predicted cost.",
    "assert_forecast_grain_unique": "Forecast rows are unique at their grain.",
    "assert_issue_spend_within_cap": "No issue spends more than its cap.",
    "assert_model_efficiency_bounds": "Efficiency rates stay inside the bounds the mart defines.",
    "assert_model_efficiency_counts_match_runs": "Efficiency run counts match the fact table.",
    "assert_monthly_budget_math": "Monthly budget percent matches spend divided by budget.",
    "assert_no_negative_run_costs": "No fact-table run cost is negative.",
    "assert_planned_work_estimate_bounds": "Planned-work estimates stay between zero and the issue cap.",
    "assert_planned_work_range_order": "The low, the point estimate, and the high stay in that order.",
    "assert_token_counts_non_negative": "Token counts are never negative, and cached tokens do not exceed input tokens.",
    "assert_weekly_budget_math": "Weekly budget percent matches spend divided by budget.",
    "assert_work_type_spend_matches_runs": "Spend by work type matches the sum of run costs.",
}

# Field name -> seed or model that consumes it, when that link is obvious.
FIELD_FEEDS = {
    "run_id": "agent_runs.run_id, stg_agent_runs",
    "repo": "agent_runs.repo",
    "issue": "agent_runs.issue, agg_spend_by_issue",
    "issues": "agent_runs.issue",
    "pr": "agent_runs.pr",
    "model": "stg_agent_runs.model_id",
    "complexity": "fct_agent_runs, fct_forecast_vs_actual",
    "risk": "fct_agent_runs",
    "work_type": "mart_spend_by_work_type",
    "price_table_version": "cost recompute",
    "price_in_per_mtok": "assert_cost_recomputes",
    "price_cached_per_mtok": "assert_cost_recomputes",
    "price_out_per_mtok": "assert_cost_recomputes",
    "tokens_in": "assert_cost_recomputes",
    "tokens_cached": "assert_cost_recomputes",
    "tokens_out": "assert_cost_recomputes",
    "tokens_reasoning": "fct_agent_runs",
    "predicted_cost_usd": "fct_forecast_vs_actual",
    "actual_cost_usd": "fct_agent_runs",
    "cost_method": "cost cross-check",
    "key_spend_delta_usd": "cost cross-check",
    "cost_check": "cost cross-check",
    "budget_cap_usd": "agg_spend_by_issue",
    "issue_spend_to_date_usd": "assert_issue_spend_within_cap",
    "actions_minutes": "rpt_run_rate",
    "outcome": "fct_agent_runs",
    "gate_passed": "mart_model_efficiency",
    "started_at": "stg_agent_runs.started_at_utc",
    "ended_at": "stg_agent_runs.ended_at_utc",
}

LAYERS = ("seed", "staging", "marts")
LAYER_DEPTH = {"seed": 0, "staging": 1, "marts": 2, "other": 3}

BLOCKS = (
    {"id": "owner", "lane": "humans", "title": "Repo owner",
     "what": "The person who selects which issues get worked, approves normal and high risk, and pastes workflow files.",
     "why": "Product judgment stays with a human. The factory does not choose its own backlog.",
     "where": ".factory/FACTORY.md"},
    {"id": "manager", "lane": "humans", "title": "Factory Manager",
     "what": "The manager agent. It writes specs, routes models, and watches the line.",
     "why": "One role runs the process so the owner can work from an issue.",
     "where": ".factory/FACTORY.md"},
    {"id": "issues", "lane": "github", "title": "Issues and comments",
     "what": "GitHub issues and their comments are the only intake and the system of record.",
     "why": "The history is auditable and does not live only in chat.",
     "where": ".factory/DECISIONS.md"},
    {"id": "actions", "lane": "github", "title": "Actions workflows",
     "what": "Workflows for spec, build (opencode-spike), fix, pr-check, secret-scan, and the site.",
     "why": "The same steps run on every selected issue, with required checks on the pull request.",
     "where": ".github/workflows/opencode-spike.yml"},
    {"id": "pr", "lane": "github", "title": "Pull request",
     "what": "A pull request with required checks. Workers open it. They do not merge.",
     "why": "Review and CI happen before anything reaches the default branch.",
     "where": ".github/pull_request_template.md"},
    {"id": "pages", "lane": "github", "title": "Pages",
     "what": "GitHub Pages when the repo is public. A private repo gets a downloadable site artifact.",
     "why": "Readers get a static dashboard without running a server.",
     "where": "docs/reusable-workflows/reusable-factory-site.yml"},
    {"id": "opencode", "lane": "compute", "title": "OpenCode worker",
     "what": "The worker for a selected issue, one clean Actions VM per run.",
     "why": "The job token is limited to this repo. A fresh VM limits what one run can see. That reduces exposure; it does not make a leak impossible.",
     "where": ".github/workflows/opencode-spike.yml"},
    {"id": "deepinfra", "lane": "compute", "title": "DeepInfra models",
     "what": "Open-weights models, priced per million tokens in the committed price table.",
     "why": "The cheapest capable model runs first. Escalation follows a written rule. There is no GPU to keep.",
     "where": ".factory/models.yaml"},
    {"id": "cursor", "lane": "compute", "title": "Cursor cloud agents",
     "what": "Hosted agents used for larger factory work. Cloud agents run with no secrets.",
     "why": "Some builds fit a hosted agent better than the Actions worker, at no per-token charge on the factory key.",
     "where": ".factory/DECISIONS.md"},
    {"id": "record", "lane": "data", "title": "Run record",
     "what": "JSON posted as an issue comment by the run, and committed on the pull request.",
     "why": "Failed and abandoned runs still count. The collector trusts the Actions bot's copy.",
     "where": ".factory/schemas/run-record.schema.json"},
    {"id": "check", "lane": "data", "title": "Cost cross-check",
     "what": "Token cost from the price table, compared with the provider key's spend delta.",
     "why": "The price table is the number the factory defends. The key spend is the audit, stored as cost_check.",
     "where": "scripts/factory-cost-reconcile.py"},
    {"id": "dbt", "lane": "data", "title": "dbt on DuckDB",
     "what": "Staging, then marts, built inside the CI job on a local DuckDB file.",
     "why": "SQL models and tests are reviewed like code. There is no warehouse account to pay for.",
     "where": "factory/dbt/README.md"},
    {"id": "marts", "lane": "data", "title": "Mart JSON",
     "what": "Mart tables exported to one JSON file per model.",
     "why": "The site reads files, not a database, so every page can use the same numbers.",
     "where": "scripts/factory-site-dbt-export.py"},
    {"id": "site", "lane": "data", "title": "Static site",
     "what": "This dashboard, rendered by a Python script from those JSON files.",
     "why": "Nothing secret is required to view it, and a public repo can publish it to Pages.",
     "where": "scripts/factory-site.py"},
)

ARROWS = (
    {"src": "owner", "dst": "issues", "label": "selects"},
    {"src": "manager", "dst": "issues", "label": "specs"},
    {"src": "issues", "dst": "actions", "label": "/oc run"},
    {"src": "actions", "dst": "opencode", "label": "job"},
    {"src": "opencode", "dst": "deepinfra", "label": "tokens"},
    {"src": "deepinfra", "dst": "record", "label": "spend"},
    {"src": "actions", "dst": "pr", "label": "opens"},
    {"src": "pr", "dst": "pages", "label": "after merge"},
    {"src": "record", "dst": "check", "label": "cost_check"},
    {"src": "check", "dst": "dbt", "label": "seed"},
    {"src": "dbt", "dst": "marts", "label": "marts"},
    {"src": "marts", "dst": "site", "label": "JSON"},
)

LANES = (
    ("humans", "Humans"),
    ("github", "GitHub"),
    ("compute", "Compute and AI"),
    ("data", "Data"),
)

PIPELINE = (
    {"id": "p-record", "title": "Run record comment", "sub": "issue comment"},
    {"id": "p-collect", "title": "Collect and validate", "sub": "factory-collect-runs.py"},
    {"id": "p-seed", "title": "Seed CSV", "sub": "runs_to_seeds.py"},
    {"id": "p-agent", "title": "agent_runs", "sub": "dbt seed"},
    {"id": "p-stg", "title": "stg_agent_runs", "sub": "one row per run"},
    {"id": "p-marts", "title": "Marts", "sub": "dbt on DuckDB"},
    {"id": "p-export", "title": "Mart JSON", "sub": "factory-site-dbt-export.py"},
    {"id": "p-render", "title": "Static site", "sub": "factory-site.py"},
    {"id": "p-pages", "title": "Pages", "sub": "or an artifact"},
)

DECISIONS = (
    {"title": "GitHub issues are the only intake",
     "heading": "2026-10-06 — GitHub issues as sole intake",
     "why": "The record is auditable and usable from a phone. Nothing the factory needs lives only in chat.",
     "tradeoff": "The factory is GitHub-centric."},
    {"title": "Open-weights models, routed by written rules",
     "heading": "2026-11-02 — DeepInfra default worker model and escalation (models.yaml)",
     "why": "The cheapest capable model runs first. Escalation names a reason. Many runs can go in parallel, and there is no GPU.",
     "tradeoff": "Model quality varies, so complexity routing and human gates matter."},
    {"title": "Cloud runs in throwaway Actions VMs",
     "heading": "2026-11-01 — Default worker path: GitHub Actions + DeepInfra",
     "why": "Each run gets a clean machine and a narrow job token. Long-lived keys are not left on a laptop for the worker.",
     "tradeoff": "The owner pastes workflow files by hand. Workflow scope is withheld from the worker on purpose."},
    {"title": "Cost is computed, then cross-checked",
     "heading": "2026-11-01 — Standard spec, standard PR, standard run record",
     "why": "Tokens times the committed price table are the source of truth. The provider key's spend is the audit.",
     "tradeoff": "The price table needs upkeep: a checked-in version and date."},
    {"title": "Human gates by risk class",
     "heading": "2026-10-07 — Merge authority: trivial may auto-merge; normal/high need human",
     "why": "Trivial work can merge after green checks. Normal and high risk, including any UI, wait for the owner.",
     "tradeoff": "UI and workflow changes are slower by design."},
    {"title": "A static site built from the data",
     "heading": "2026-11-11 — Factory site: hosting, budgets, backlog titles, and #156 gate (#169)",
     "why": "No server, and nothing secret is required at view time. A public repo publishes to Pages. A private repo gets an artifact.",
     "tradeoff": "The site refreshes on push to the default branch, weekly, and on demand. It is not live."},
)

WHY_DBT = (
    ("Versioned SQL", "Models are reviewed in pull requests like the rest of the factory.", "factory/dbt/README.md"),
    ("Executable contracts", "On a live build, dbt build runs the money tests before the site is rendered. A failed build stops the publish.", "scripts/factory-site-build.sh"),
    ("Generated lineage", "The graph on this page is read from the dbt manifest. It is not a hand-drawn copy.", "factory/dbt/"),
    ("DuckDB in CI", "The warehouse is a file inside the job. There is no separate database account to pay for.", "factory/dbt/README.md"),
    ("One set of marts", "Financials and this page read the same exported marts, so the numbers are not maintained twice.", "scripts/factory-site-dbt-export.py"),
)


def _export():
    path = SCRIPTS_DIR / "factory-site-dbt-export.py"
    spec = importlib.util.spec_from_file_location("factory_site_dbt_export", path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None


def _manifest_path(repo_root):
    return Path(repo_root) / "factory" / "dbt" / "target" / "manifest.json"


def _offline_roots(repo_root):
    repo = Path(repo_root)
    if (repo / "factory" / "dbt" / "models").is_dir():
        return [repo]
    if _manifest_path(repo).is_file() or (repo / "factory" / "dbt" / "target").is_dir():
        return [TEMPLATE_ROOT]
    return [repo]


def load_manifest(repo_root):
    """On-disk manifest merged with offline SQL/schema discovery. None when both are empty."""
    export = _export()
    offline = None
    if export is not None:
        for root in _offline_roots(repo_root):
            candidate = export.build_offline_manifest(root)
            count = sum(
                1
                for node in (candidate.get("nodes") or {}).values()
                if isinstance(node, dict) and node.get("resource_type") == "model"
            )
            if count:
                offline = candidate
                break
    on_disk = None
    path = _manifest_path(repo_root)
    if path.is_file():
        on_disk = _load_json(path)
    if offline is None:
        return on_disk
    if on_disk is None:
        return offline
    return export.merge_manifests(on_disk, offline)


def layer_of(node):
    if node.get("resource_type") == "seed":
        return "seed"
    path = (node.get("original_file_path") or node.get("path") or "").lower()
    fqn = node.get("fqn") or []
    if "staging" in path or (len(fqn) > 1 and fqn[1] == "staging"):
        return "staging"
    if "marts" in path or (len(fqn) > 1 and fqn[1] == "marts"):
        return "marts"
    return "other"


def resource_nodes(manifest):
    out = []
    for node in (manifest or {}).get("nodes", {}).values():
        if isinstance(node, dict) and node.get("resource_type") in ("model", "seed"):
            out.append(node)
    out.sort(key=lambda n: (LAYER_DEPTH.get(layer_of(n), 9), n.get("name") or ""))
    return out


def description_of(node):
    text = (node.get("description") or "").strip()
    return text if text else "no description"


def materialization_of(node):
    mat = (node.get("config") or {}).get("materialized")
    if mat:
        return str(mat)
    if node.get("resource_type") == "seed":
        return "seed"
    return "view"


def grain_of(node):
    meta = node.get("meta") if isinstance(node.get("meta"), dict) else {}
    if not meta:
        meta = (node.get("config") or {}).get("meta") or {}
    text = (meta.get("grain") or "").strip() if isinstance(meta, dict) else ""
    return text or "not recorded"


def column_names(node, limit=6):
    cols = node.get("columns")
    if not isinstance(cols, dict):
        return []
    names = sorted(str(name) for name in cols if not str(name).startswith("col_"))
    if not names:
        names = sorted(str(name) for name in cols)
    return names[:limit]


def tests_by_model(manifest):
    counts = {}
    names = {}
    for node in (manifest or {}).get("nodes", {}).values():
        if not isinstance(node, dict) or node.get("resource_type") != "test":
            continue
        meta = node.get("test_metadata") or {}
        if meta.get("name") and meta.get("name") != "singular":
            label = meta.get("name")
            if meta.get("column_name"):
                label = "{} {}".format(label, meta.get("column_name"))
        else:
            label = node.get("name") or "test"
        for dep in (node.get("depends_on") or {}).get("nodes") or []:
            counts[dep] = counts.get(dep, 0) + 1
            names.setdefault(dep, []).append(str(label))
    for dep in names:
        names[dep] = sorted(set(names[dep]))
    return counts, names


def lineage_sets(nodes):
    by_id = {n.get("unique_id"): n for n in nodes if n.get("unique_id")}
    ids = set(by_id)
    upstream = {}
    downstream = {}
    for uid, node in by_id.items():
        parents = [p for p in (node.get("depends_on") or {}).get("nodes") or [] if p in ids]
        upstream[uid] = parents
        for parent in parents:
            downstream.setdefault(parent, []).append(uid)
    for uid in downstream:
        downstream[uid].sort()
    return upstream, downstream, by_id


def singular_from_manifest(manifest):
    found = []
    for node in (manifest or {}).get("nodes", {}).values():
        if not isinstance(node, dict) or node.get("resource_type") != "test":
            continue
        meta = node.get("test_metadata") or {}
        name = node.get("name") or ""
        if meta.get("name") == "singular" or name.startswith("assert_"):
            found.append(name)
    return sorted(set(found))


def schema_test_summary(manifest):
    unique = not_null = other = singular = 0
    for node in (manifest or {}).get("nodes", {}).values():
        if not isinstance(node, dict) or node.get("resource_type") != "test":
            continue
        kind = ((node.get("test_metadata") or {}).get("name") or "").lower()
        name = node.get("name") or ""
        if kind == "singular" or name.startswith("assert_"):
            singular += 1
        elif kind == "unique":
            unique += 1
        elif kind == "not_null":
            not_null += 1
        else:
            other += 1
    return {"unique": unique, "not_null": not_null, "other": other, "singular": singular}


def run_results_summary(repo_root):
    path = Path(repo_root) / "factory" / "dbt" / "target" / "run_results.json"
    data = _load_json(path) if path.is_file() else None
    if not isinstance(data, dict):
        return None
    counts = {"pass": 0, "fail": 0, "warn": 0, "other": 0}
    for row in data.get("results") or []:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "").lower()
        if status in ("pass", "success"):
            counts["pass"] += 1
        elif status in ("fail", "error"):
            counts["fail"] += 1
        elif status == "warn":
            counts["warn"] += 1
        else:
            counts["other"] += 1
    return counts


def load_schema(repo_root):
    path = Path(repo_root) / ".factory" / "schemas" / "run-record.schema.json"
    data = _load_json(path) if path.is_file() else None
    return data if isinstance(data, dict) else None


def type_label(spec):
    if not isinstance(spec, dict):
        return ""
    if spec.get("enum"):
        return "enum"
    kind = spec.get("type")
    if isinstance(kind, list):
        return " or ".join(str(item) for item in kind)
    if kind:
        return str(kind)
    if spec.get("$ref"):
        return "object"
    return ""


def contract_rows(schema):
    if not isinstance(schema, dict):
        return []
    required = set(schema.get("required") or [])
    props = schema.get("properties") or {}
    rows = []
    for name, spec in props.items():
        if not isinstance(spec, dict):
            continue
        enums = spec.get("enum") or []
        enum_text = ", ".join(str(item) for item in enums)
        rows.append({
            "name": str(name),
            "type": type_label(spec),
            "required": "required" if name in required else "optional",
            "enum": enum_text,
            "feeds": FIELD_FEEDS.get(name, ""),
            "description": (spec.get("description") or "").strip(),
        })
    return rows


def example_record(repo_root):
    path = Path(repo_root) / "examples" / "sample-runs" / "gha-100001-1.json"
    if not path.is_file():
        path = TEMPLATE_ROOT / "examples" / "sample-runs" / "gha-100001-1.json"
        if not Path(repo_root).joinpath("examples").exists() and not path.is_file():
            return None
    if not path.is_file():
        return None
    # Only show the template example when this checkout is the template, or the file is in-repo.
    in_repo = (Path(repo_root) / "examples" / "sample-runs" / "gha-100001-1.json").is_file()
    if not in_repo and Path(repo_root).resolve() != TEMPLATE_ROOT.resolve():
        return None
    return _load_json(path if in_repo else path)


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _price_for(models, model_id):
    want = str(model_id or "").lower()
    for row in (models or {}).get("models") or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("id") or "").lower() == want:
            return row
    return None


def _fmt_price(value):
    return "{:.6f}".format(float(value)).rstrip("0").rstrip(".")


def _fmt_int(value):
    return "{:,}".format(int(value))


def cost_example(data_dir, models):
    """First fct_agent_runs row, recomputed from tokens and the price table. None if either is missing."""
    path = Path(data_dir) / "marts" / "fct_agent_runs.json"
    rows = _load_json(path) if path.is_file() else None
    if isinstance(rows, dict):
        rows = rows.get("rows") or rows.get("data")
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return None
    row = rows[0]
    tokens_in = _num(row.get("tokens_in"))
    tokens_cached = _num(row.get("tokens_cached"))
    tokens_out = _num(row.get("tokens_out"))
    if None in (tokens_in, tokens_cached, tokens_out):
        return None
    price = None
    if all(_num(row.get(key)) is not None for key in (
        "price_in_per_mtok", "price_cached_per_mtok", "price_out_per_mtok"
    )):
        price = {
            "id": row.get("model_id") or row.get("model") or "",
            "price_in_per_mtok": row.get("price_in_per_mtok"),
            "price_cached_per_mtok": row.get("price_cached_per_mtok"),
            "price_out_per_mtok": row.get("price_out_per_mtok"),
        }
    else:
        price = _price_for(models, row.get("model_id") or row.get("model"))
    if not price:
        return {"run_id": row.get("run_id") or "", "missing_price": True}
    pin = _num(price.get("price_in_per_mtok"))
    pcached = _num(price.get("price_cached_per_mtok"))
    pout = _num(price.get("price_out_per_mtok"))
    if None in (pin, pcached, pout):
        return {"run_id": row.get("run_id") or "", "missing_price": True}
    uncached = tokens_in - tokens_cached
    cost = (uncached * pin + tokens_cached * pcached + tokens_out * pout) / 1e6
    stored = _num(row.get("actual_cost_usd"))
    return {
        "run_id": str(row.get("run_id") or ""),
        "model": str(price.get("id") or row.get("model_id") or ""),
        "missing_price": False,
        "uncached": uncached,
        "cached": tokens_cached,
        "out": tokens_out,
        "pin": pin,
        "pcached": pcached,
        "pout": pout,
        "cost": cost,
        "stored": stored,
        "price_version": str((models or {}).get("price_table_version") or ""),
        "formula": "{} uncached x ${} + {} cached x ${} + {} output x ${} = ${}".format(
            _fmt_int(uncached), _fmt_price(pin), _fmt_int(tokens_cached), _fmt_price(pcached),
            _fmt_int(tokens_out), _fmt_price(pout), _fmt_price(cost),
        ),
    }


def model_prices(models):
    rows = []
    for row in (models or {}).get("models") or []:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        rows.append({
            "id": str(row["id"]),
            "role": str(row.get("status") or ""),
            "in": row.get("price_in_per_mtok"),
            "cached": row.get("price_cached_per_mtok"),
            "out": row.get("price_out_per_mtok"),
        })
    return rows


def github_slug(heading):
    kept = []
    for char in heading.strip().lower():
        if char.isalnum() or char in "-_ ":
            kept.append(char)
    return "-".join("".join(kept).split())


def feeds_of(name, layer):
    if layer != "marts":
        return ""
    if name in INTERNAL_MARTS:
        return "internal"
    return FEEDS.get(name, "")


def unmapped_marts(nodes):
    missing = []
    for node in nodes:
        if layer_of(node) != "marts":
            continue
        name = node.get("name") or ""
        if name and name not in FEEDS and name not in INTERNAL_MARTS:
            missing.append(name)
    return sorted(missing)
