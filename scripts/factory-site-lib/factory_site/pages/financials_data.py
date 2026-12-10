"""Load marts and apply the Financials forecast rules. No invented spend."""
from __future__ import annotations

import datetime
import json
import math
from pathlib import Path

import yaml

SPEND_KEYS = (
    "spend_usd",
    "mtd_variable_usd",
    "actual_cost_usd",
    "predicted_cost_usd",
    "predicted_usd",
    "actual_usd",
    "total_cost_usd",
    "total_actual_cost_usd",
    "estimate_usd",
    "forecast_usd",
)


def money(value):
    """Shared currency format: 2 decimals at or above $1, 4 below."""
    if value is None or isinstance(value, bool):
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"
    if abs(number) >= 1:
        return "${:,.2f}".format(number)
    return "${:,.4f}".format(number)


def pct(value):
    if value is None:
        return "—"
    try:
        return "{:.1f}%".format(float(value))
    except (TypeError, ValueError):
        return "—"


def load_budget(repo_root):
    path = Path(repo_root) / "factory" / "budget.yml"
    data = {}
    if path.is_file():
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            data = {}
    if not isinstance(data, dict):
        data = {}
    return data, path.is_file()


def _rows_from_json(data):
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict) and isinstance(data.get("rows"), list):
        rows = data["rows"]
    elif isinstance(data, dict):
        rows = [data]
    else:
        rows = []
    return [row for row in rows if isinstance(row, dict)]


def load_mart(data_dir, name):
    """Return (present, rows). Missing file is present=False."""
    path = Path(data_dir) / "marts" / "{}.json".format(name)
    if not path.is_file():
        return False, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True, []
    return True, _rows_from_json(data)


def mart_names(data_dir):
    folder = Path(data_dir) / "marts"
    if not folder.is_dir():
        return []
    return sorted(path.stem for path in folder.glob("*.json"))


def has_mart_files(data_dir):
    return bool(mart_names(data_dir))


def load_backlog(data_dir):
    path = Path(data_dir) / "backlog.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, list):
        return None
    return [row for row in data if isinstance(row, dict)]


def assert_non_negative(rows, name):
    for item in rows:
        if not isinstance(item, dict):
            raise ValueError("Expected dict in {}: got {}".format(name, type(item)))
        for key in SPEND_KEYS:
            if key not in item or item[key] is None:
                continue
            try:
                value = float(item[key])
            except (TypeError, ValueError):
                continue
            if value < 0:
                raise ValueError("Negative value in {}: {}={}".format(name, key, value))


def as_of_date(rate, build_time):
    if rate and rate.get("as_of_date"):
        try:
            return datetime.date.fromisoformat(str(rate["as_of_date"])[:10])
        except ValueError:
            pass
    if build_time:
        try:
            return datetime.datetime.strptime(str(build_time)[:10], "%Y-%m-%d").date()
        except ValueError:
            pass
    return datetime.date(2026, 11, 11)


def pacing(week_pct, month_pct, has_week, has_month, warn_pct):
    if not has_week and not has_month:
        return "No cap set", ""
    peak = 0.0
    if has_week:
        peak = max(peak, week_pct)
    if has_month:
        peak = max(peak, month_pct)
    if peak >= 100.0:
        return "Over budget", "bad"
    if peak >= float(warn_pct or 80):
        return "Watch", "warn"
    return "On track", "ok"


def _median(values):
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        return None
    mid = count // 2
    if count % 2:
        return float(ordered[mid])
    return (float(ordered[mid - 1]) + float(ordered[mid])) / 2.0


def _num(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def history_stats(by_issue):
    spends = []
    for row in by_issue:
        if row.get("issue") is None:
            continue
        spends.append(float(row.get("spend_usd") or 0))
    if not spends:
        return None, 0
    return _median(spends), len(spends)


def error_fraction(rows):
    errors = []
    for row in rows:
        if row.get("grain") == "complexity":
            continue
        err = _num(row.get("error_pct"))
        if err is None:
            pred = _num(row.get("predicted_usd"))
            if pred is None:
                pred = _num(row.get("predicted_cost_usd"))
            actual = _num(row.get("actual_usd"))
            if actual is None:
                actual = _num(row.get("actual_cost_usd"))
            if pred is None or actual is None or pred == 0:
                continue
            err = (actual - pred) / pred * 100.0
        errors.append(abs(err))
    if not errors:
        return None
    return _median(errors) / 100.0


def issue_selected(item):
    if item.get("selected") is True:
        return True
    return item.get("status") == "factory:selected"


def build_forecast_rows(backlog, by_issue, actuals, budget):
    """Estimate each open non-epic issue. Same order of bases as the dbt mart."""
    median_spend, history_n = history_stats(by_issue)
    fraction = error_fraction(actuals)
    cap = _num(budget.get("issue_cap_usd"))
    target = _num(budget.get("issue_target_usd")) or 0.0
    if cap is None:
        cap = 0.0
    rows = []
    for item in backlog or []:
        if item.get("status") == "epic":
            continue
        number = item.get("number")
        approved = _num(item.get("predicted_cost_usd"))
        if item.get("predicted_basis") == "approved spec" and approved is not None:
            if 0 <= approved <= (cap if cap > 0 else approved):
                estimate = approved
                basis = "approved spec"
            else:
                estimate = target
                basis = "target default"
        elif median_spend is not None:
            estimate = median_spend
            basis = "history median"
        else:
            estimate = target
            basis = "target default"
        estimate = max(0.0, estimate)
        if cap > 0:
            estimate = min(estimate, cap)
        if history_n < 5 or fraction is None:
            low = high = estimate
            note = "not enough history"
        else:
            low = max(0.0, estimate * (1.0 - fraction))
            high = estimate * (1.0 + fraction)
            if cap > 0:
                high = min(high, cap)
            if high < estimate:
                high = estimate
            note = "range"
        rows.append(
            {
                "issue": number,
                "title": item.get("title") or "",
                "priority": item.get("priority") or "none",
                "risk": item.get("risk") or "unlabeled",
                "is_selected": issue_selected(item),
                "estimate_usd": estimate,
                "low_usd": low,
                "high_usd": high,
                "predicted_basis": basis,
                "range_note": note,
                "url": item.get("url") or "",
            }
        )
    rows.sort(key=lambda row: (not row["is_selected"], str(row.get("issue"))))
    return rows


def use_forecast_rows(present, rows, backlog, by_issue, actuals, budget):
    if present:
        return rows
    return build_forecast_rows(backlog, by_issue, actuals, budget)


def titles_by_issue(backlog):
    found = {}
    for item in backlog or []:
        number = item.get("number")
        if number is not None:
            found[number] = item.get("title") or ""
    return found


def compliance_counts(rows):
    issues = [row for row in rows if row.get("issue") is not None]
    if not issues:
        return None
    under = sum(1 for row in issues if row.get("under_target"))
    over_cap = sum(1 for row in issues if not row.get("under_cap", True))
    return under, len(issues), over_cap


def pr_scatter_points(rows):
    """Predicted vs actual for pull requests that have both numbers."""
    points = []
    for row in rows:
        pred = _num(row.get("predicted_usd"))
        actual = _num(row.get("spend_usd"))
        if pred is None or actual is None:
            continue
        label = "PR #{} predicted {} actual {}".format(
            row.get("pr"), pred, actual
        )
        points.append({"x": pred, "y": actual, "label": label})
    points.sort(key=lambda point: (point["x"], point["y"], point["label"]))
    return points


def prediction_points(rows):
    """Issue-level points, plus how many rows had no prediction."""
    points = []
    missing = 0
    complexity = []
    for row in rows:
        grain = row.get("grain")
        if grain == "complexity":
            complexity.append(row)
            continue
        pred = row.get("predicted_usd", row.get("predicted_cost_usd"))
        actual = row.get("actual_usd", row.get("actual_cost_usd"))
        if pred is None or actual is None:
            missing += 1
            continue
        pred_n = _num(pred)
        actual_n = _num(actual)
        if pred_n is None or actual_n is None:
            missing += 1
            continue
        key = row.get("grain_key", row.get("issue_number", row.get("issue")))
        err = _num(row.get("error_pct"))
        if err is None and pred_n:
            err = (actual_n - pred_n) / pred_n * 100.0
        points.append({"x": pred_n, "y": actual_n, "label": str(key), "error_pct": err})
    return points, missing, complexity


def bias_sentence(points):
    errors = [point["error_pct"] for point in points if point.get("error_pct") is not None]
    if not errors:
        return "No measured predictions to score.", None
    median_signed = _median(errors)
    median_abs = _median([abs(err) for err in errors])
    if median_signed > 0:
        text = "Predictions run {} low".format(pct(abs(median_signed)))
    elif median_signed < 0:
        text = "Predictions run {} high".format(pct(abs(median_signed)))
    else:
        text = "Predictions match actuals at the median"
    return text, median_abs


def week_spend(rate):
    if not rate:
        return 0.0
    return float(rate.get("trailing_7d_usd_per_day") or 0) * 7.0


def month_spend(rate):
    if not rate:
        return 0.0
    return float(rate.get("mtd_variable_usd") or 0)


def zero_runs(agent_rows, weekly, rate):
    if agent_rows:
        return False
    for row in weekly:
        if int(row.get("runs") or 0) > 0 or float(row.get("spend_usd") or 0) > 0:
            return False
    if rate and float(rate.get("mtd_variable_usd") or 0) > 0:
        return False
    return True


def backlog_health(issues):
    issues = issues or []
    epics = [item for item in issues if item.get("status") == "epic"]
    unlabeled = [
        item
        for item in issues
        if item.get("priority") in (None, "none", "")
        or item.get("risk") in (None, "unlabeled", "")
    ]
    return {
        "open": len(issues),
        "high": sum(1 for item in issues if item.get("priority") == "high"),
        "owner": sum(1 for item in issues if item.get("status") == "owner-action"),
        "unlabeled": len(unlabeled),
        "epics": epics,
    }


def format_utc_chicago(ts):
    if not ts:
        return "", ""
    try:
        moment = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return str(ts), str(ts)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    utc_text = moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    try:
        from zoneinfo import ZoneInfo

        chicago = moment.astimezone(ZoneInfo("America/Chicago")).strftime(
            "%Y-%m-%d %H:%M:%S %Z"
        )
    except Exception:
        chicago = utc_text
    return utc_text, chicago


def spend_by_work_type(agent_rows):
    """Same grouping as mart_spend_by_work_type when that export is absent."""
    groups = {}
    for row in agent_rows:
        if not isinstance(row, dict):
            continue
        work = str(row.get("work_type") or "").strip().lower() or "unknown"
        bucket = groups.setdefault(
            work,
            {"run_count": 0, "pass_count": 0, "total_actual_cost_usd": 0.0,
             "total_tokens_in": 0, "total_tokens_out": 0},
        )
        bucket["run_count"] += 1
        if row.get("gate_passed"):
            bucket["pass_count"] += 1
        bucket["total_actual_cost_usd"] += float(row.get("actual_cost_usd") or 0)
        bucket["total_tokens_in"] += int(row.get("tokens_in") or 0)
        bucket["total_tokens_out"] += int(row.get("tokens_out") or 0)
    total = sum(item["total_actual_cost_usd"] for item in groups.values())
    rows = []
    for work, bucket in groups.items():
        runs = bucket["run_count"]
        cost = bucket["total_actual_cost_usd"]
        rows.append(
            {
                "work_type": work,
                "run_count": runs,
                "pass_rate_pct": (bucket["pass_count"] / runs * 100.0) if runs else None,
                "total_actual_cost_usd": cost,
                "avg_cost_usd": (cost / runs) if runs else None,
                "cost_share_pct": (cost / total * 100.0) if total else None,
                "total_tokens_in": bucket["total_tokens_in"],
                "total_tokens_out": bucket["total_tokens_out"],
            }
        )
    rows.sort(key=lambda item: item["work_type"])
    return rows


def latest_run(agent_rows):
    stamps = [row.get("started_at_utc") for row in agent_rows if row.get("started_at_utc")]
    if not stamps:
        return ""
    return max(str(stamp) for stamp in stamps)


def short_model(model_id):
    text = str(model_id or "")
    if "/" in text:
        return text.rsplit("/", 1)[-1]
    return text
