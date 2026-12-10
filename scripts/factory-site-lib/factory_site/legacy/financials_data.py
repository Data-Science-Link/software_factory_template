"""Mart loading and validation for the old Financials page. Replaced by #326."""

import datetime
import importlib.util
import json
from pathlib import Path

from .common import SCRIPTS_DIR, esc


def _load_marts(data_dir):
    """Load mart JSON files into a dict of row lists."""
    marts_dir = Path(data_dir) / "marts"
    if not marts_dir.is_dir():
        return None, {}
    if not any(marts_dir.glob("*.json")):
        return marts_dir, {}

    marts = {}
    for mart_file in sorted(marts_dir.glob("*.json")):
        try:
            with open(mart_file, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            marts[mart_file.stem] = []
            continue
        if isinstance(data, list):
            marts[mart_file.stem] = [r for r in data if isinstance(r, dict)]
        elif isinstance(data, dict) and "rows" in data:
            rows = data["rows"]
            marts[mart_file.stem] = (
                [r for r in rows if isinstance(r, dict)]
                if isinstance(rows, list)
                else []
            )
        else:
            marts[mart_file.stem] = []
    return marts_dir, marts


def _financials_as_of(as_of_utc, rpt_run_rate):
    if as_of_utc:
        try:
            return datetime.datetime.strptime(
                as_of_utc[:19], "%Y-%m-%d %H:%M:%S"
            ).date()
        except ValueError:
            pass
    if rpt_run_rate:
        row = rpt_run_rate[0]
        if isinstance(row, dict):
            as_of = row.get("as_of_date")
            if as_of:
                try:
                    return datetime.date.fromisoformat(str(as_of)[:10])
                except ValueError:
                    pass
    return datetime.date(2026, 11, 11)


def _issue_key(row):
    if not isinstance(row, dict):
        return None
    num = row.get("issue_number")
    if num is None:
        num = row.get("issue")
    return num


def _assert_non_negative_spend(collection, name):
    spend_keys = (
        "spend_usd",
        "mtd_variable_usd",
        "actual_cost_usd",
        "predicted_cost_usd",
        "predicted_usd",
        "actual_usd",
        "total_cost_usd",
        "total_actual_cost_usd",
    )
    for item in collection:
        if not isinstance(item, dict):
            raise ValueError(f"Expected dict in {name}, got {type(item)}: {item}")
        for key in spend_keys:
            if key not in item:
                continue
            value = item[key]
            if isinstance(value, (int, float)) and value < 0:
                raise ValueError(f"Negative value in {name}: {key}={value}")


def _compliance_summary_rows(rpt_issue_target_compliance, issue_target_usd, issue_cap_usd):
    """Return (under_target_pct, over_cap_count) from mart rows or a summary row."""
    if not rpt_issue_target_compliance:
        return None, None
    first = rpt_issue_target_compliance[0]
    if isinstance(first, dict) and "under_target_pct" in first:
        return (
            float(first.get("under_target_pct", 0)),
            int(first.get("over_cap_count", 0)),
        )

    compliance_by_issue = {}
    for row in rpt_issue_target_compliance:
        if not isinstance(row, dict):
            continue
        issue = _issue_key(row)
        if issue is None:
            continue
        compliance_by_issue[issue] = row

    if not compliance_by_issue:
        return None, None

    under_target = sum(
        1 for row in compliance_by_issue.values() if row.get("under_target")
    )
    total = len(compliance_by_issue)
    under_target_pct = (under_target / total * 100.0) if total else 0.0
    over_cap_count = sum(
        1 for row in compliance_by_issue.values() if not row.get("under_cap", True)
    )
    return under_target_pct, over_cap_count


def _prediction_fields(row):
    pred = row.get("predicted_cost_usd")
    if pred is None:
        pred = row.get("predicted_usd")
    actual = row.get("actual_cost_usd")
    if actual is None:
        actual = row.get("actual_usd")
    error_pct = row.get("error_pct")
    if error_pct is not None:
        abs_error = abs(float(error_pct))
    elif pred is not None and actual is not None:
        denom = float(pred) if float(pred) else 1.0
        abs_error = abs(float(actual) - float(pred)) / denom * 100.0
    else:
        abs_error = row.get("absolute_error")
        if abs_error is not None:
            abs_error = abs(float(abs_error))
    return pred, actual, abs_error


def _format_utc_chicago(ts):
    if not ts:
        return "", ""
    try:
        dt = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return esc(str(ts)), esc(str(ts))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    utc_s = dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    try:
        from zoneinfo import ZoneInfo

        chicago = dt.astimezone(ZoneInfo("America/Chicago")).strftime(
            "%Y-%m-%d %H:%M:%S %Z"
        )
    except Exception:
        chicago = utc_s
    return esc(utc_s), esc(chicago)


def _default_duckdb_path(repo_root):
    return Path(repo_root) / "factory" / "dbt" / "target" / "factory.duckdb"


def _duckdb_query_mart(repo_root, table_name):
    """Return mart rows as dicts from DuckDB when the table exists; else None."""
    db_path = _default_duckdb_path(repo_root)
    if not db_path.is_file():
        return None
    try:
        import duckdb
    except ImportError:
        return None

    con = None
    try:
        con = duckdb.connect(str(db_path), read_only=True)
        exists = con.sql(
            "select 1 from information_schema.tables "
            "where table_schema = 'main' and table_name = ? limit 1",
            [table_name],
        ).fetchone()
        if not exists:
            try:
                con.sql(f"select * from {table_name} limit 0")
            except Exception:
                return None
        rel = con.sql(f"select * from {table_name}")
        columns = [d[0] for d in rel.description]
        out = []
        for row in rel.fetchall():
            item = {}
            for col, val in zip(columns, row):
                if isinstance(val, (datetime.date, datetime.datetime)):
                    item[col] = val.isoformat()
                else:
                    item[col] = val
            out.append(item)
        return out
    except Exception:
        return None
    finally:
        if con is not None:
            con.close()


def _mart_rows(marts, repo_root, name):
    """Prefer exported JSON marts; fall back to a live DuckDB read."""
    rows = marts.get(name)
    if rows:
        return rows
    queried = _duckdb_query_mart(repo_root, name)
    return queried if queried is not None else []


def _compute_mart_spend_by_work_type(agent_rows):
    """Derive mart_spend_by_work_type from fct_agent_runs when JSON/DuckDB are absent."""
    path = SCRIPTS_DIR / "factory-site-data.py"
    spec = importlib.util.spec_from_file_location("factory_site_data", path)
    if spec is None or spec.loader is None:
        return []
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.compute_mart_spend_by_work_type(agent_rows)


def _fmt_fin_currency(value):
    if value is None:
        return "—"
    try:
        return f"${float(value):,.4f}"
    except (TypeError, ValueError):
        return esc(str(value))


def _fmt_fin_pct(value):
    if value is None:
        return "—"
    try:
        return f"{float(value):.1f}%"
    except (TypeError, ValueError):
        return esc(str(value))
