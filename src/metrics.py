"""Load, clean, and compute the six project-delivery metrics from the shipped CSVs.

The raw CSVs are treated as read-only; every transformation happens in memory.
"""
from __future__ import annotations

import csv
import os
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

AS_OF = date(2026, 10, 31)
OCTOBER = (2026, 10)

DEFAULT_DATA_DIR = (
    Path(__file__).resolve().parent.parent
    / "internal-project-dashboard-ai-engineer-beginner"
)


def data_dir() -> Path:
    return Path(os.environ.get("DATA_PACK_DIR", DEFAULT_DATA_DIR))


def load_csv(name: str) -> list[dict[str, str]]:
    with (data_dir() / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_pack() -> dict[str, list[dict[str, str]]]:
    return {
        "timesheets": load_csv("timesheets.csv"),
        "milestones": load_csv("milestones.csv"),
        "budgets": load_csv("budgets.csv"),
        "tickets": load_csv("tickets.csv"),
    }


def build_legacy_map(budgets: list[dict[str, str]]) -> dict[str, str]:
    return {
        r["legacy_code"]: r["project_code"]
        for r in budgets
        if r["legacy_code"].strip()
    }


def clean_timesheets(
    rows: list[dict[str, str]],
    legacy: dict[str, str],
    as_of: date = AS_OF,
) -> list[dict]:
    groups: dict[tuple[str, str, str], dict[str, str]] = {}
    for r in rows:
        mapped = legacy.get(r["project_code"], r["project_code"])
        key = (r["employee_id"], r["work_date"], mapped)
        if key not in groups or r["entry_id"] < groups[key]["entry_id"]:
            groups[key] = r

    cleaned: list[dict] = []
    for (employee_id, work_date, mapped), r in groups.items():
        d = date.fromisoformat(work_date)
        if d > as_of:
            continue
        hours = float(r["hours_value"]) * (8.0 if r["unit"] == "day" else 1.0)
        cleaned.append(
            {
                "entry_id": r["entry_id"],
                "employee_id": employee_id,
                "work_date": d,
                "project_code": mapped,
                "hours": hours,
                "cost_inr": float(r["cost_inr"]),
            }
        )
    return cleaned


def all_current_codes(
    timesheets: list[dict[str, str]], legacy: dict[str, str]
) -> list[str]:
    return sorted({legacy.get(r["project_code"], r["project_code"]) for r in timesheets})


def q1_hours_project_oct(cleaned: list[dict], codes: list[str]) -> dict:
    hours = {c: 0.0 for c in codes}
    for r in cleaned:
        if (r["work_date"].year, r["work_date"].month) == OCTOBER:
            hours[r["project_code"]] += r["hours"]
    return hours


def spend_by_project(cleaned: list[dict], codes: list[str]) -> dict[str, float]:
    spend = {c: 0.0 for c in codes}
    for r in cleaned:
        spend[r["project_code"]] += r["cost_inr"]
    return spend


def budget_as_of(
    budgets: list[dict[str, str]], as_of: date = AS_OF
) -> dict[str, float]:
    by_project: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in budgets:
        by_project[r["project_code"]].append(r)
    chosen: dict[str, float] = {}
    for project, rows in by_project.items():
        in_force = [
            r for r in rows if date.fromisoformat(r["effective_from"]) <= as_of
        ]
        if not in_force:
            continue
        latest = max(in_force, key=lambda r: date.fromisoformat(r["effective_from"]))
        chosen[project] = float(latest["approved_budget_inr"])
    return chosen


def q2_spend_vs_budget(
    spend: dict[str, float], budget: dict[str, float]
) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for project in sorted(budget):
        spent = spend.get(project, 0.0)
        approved = budget[project]
        out[project] = {
            "spend_inr": spent,
            "budget_inr": approved,
            "variance_inr": approved - spent,
            "pct_used": round(spent / approved * 100, 2) if approved else None,
        }
    return out


def milestone_slips(rows: list[dict[str, str]]) -> dict[str, dict]:
    by_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_id[r["milestone_id"]].append(r)

    out: dict[str, dict] = {}
    for milestone_id, versions in sorted(by_id.items()):
        ordered = sorted(versions, key=lambda r: int(r["version"]))
        v1 = ordered[0]
        planned_v1 = date.fromisoformat(v1["planned_date"])
        latest = max(ordered, key=lambda r: date.fromisoformat(r["current_date"]))
        slip_days = (date.fromisoformat(latest["current_date"]) - planned_v1).days
        out[milestone_id] = {
            "project_code": latest["project_code"],
            "milestone_name": latest["milestone_name"],
            "planned_v1": planned_v1.isoformat(),
            "latest_current": latest["current_date"],
            "slip_days": slip_days,
            "status": latest["status"],
        }
    return out


def q4_open_tickets(
    rows: list[dict[str, str]], as_of: date = AS_OF
) -> dict[str, list[str]]:
    by_ticket: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_ticket[r["ticket_id"]].append(r)

    open_by_project: dict[str, list[str]] = defaultdict(list)
    for ticket_id, events in by_ticket.items():
        effective = [
            e
            for e in events
            if datetime.fromisoformat(e["event_at"]).date() <= as_of
        ]
        if not effective:
            continue
        effective.sort(key=lambda e: e["event_at"])
        last = effective[-1]
        if last["status"] != "closed":
            open_by_project[last["project_code"]].append(ticket_id)
    return {p: sorted(t) for p, t in sorted(open_by_project.items())}


def q5_spend_for_code(
    cleaned: list[dict],
    raw_timesheets: list[dict[str, str]],
    code: str,
    legacy: dict[str, str],
    as_of: date = AS_OF,
) -> dict:
    resolved = legacy.get(code, code)
    total = sum(r["cost_inr"] for r in cleaned if r["project_code"] == resolved)
    literal = None
    if code != resolved:
        literal = sum(
            float(r["cost_inr"])
            for r in raw_timesheets
            if r["project_code"] == code
            and date.fromisoformat(r["work_date"]) <= as_of
        )
    return {
        "requested_code": code,
        "resolved_project": resolved,
        "spend_inr": total,
        "spend_on_literal_code_inr": literal,
    }


def compute_all(code: str = "PRJ-18") -> dict:
    pack = load_pack()
    legacy = build_legacy_map(pack["budgets"])
    codes = all_current_codes(pack["timesheets"], legacy)
    cleaned = clean_timesheets(pack["timesheets"], legacy)

    spend = spend_by_project(cleaned, codes)
    budget = budget_as_of(pack["budgets"])
    open_tickets = q4_open_tickets(pack["tickets"])
    open_total = sum(len(v) for v in open_tickets.values())

    return {
        "as_of": AS_OF.isoformat(),
        "q1_hours_project_oct": {
            "value": q1_hours_project_oct(cleaned, codes),
            "sources": ["timesheets.csv"],
        },
        "q2_spend_vs_budget": {
            "value": q2_spend_vs_budget(spend, budget),
            "sources": ["timesheets.csv", "budgets.csv"],
        },
        "q3_milestone_slip_days": {
            "value": milestone_slips(pack["milestones"]),
            "sources": ["milestones.csv"],
        },
        "q4_open_tickets": {
            "value": {"total_open": open_total, "by_project": open_tickets},
            "sources": ["tickets.csv"],
        },
        "q5_spend_for_code": {
            "value": q5_spend_for_code(cleaned, pack["timesheets"], code, legacy),
            "sources": ["timesheets.csv", "budgets.csv"],
        },
        "q6_stakeholder_score": {
            "value": "UNANSWERABLE",
            "sources": [],
            "note": "No stakeholder score data exists in any shipped CSV.",
        },
    }


PROJECT_NAMES = {
    "Nimbus": "NMB-2025",
    "Harbor": "HRB-2025",
    "Keel": "KEL-2026",
}


def _whole(value: float) -> int | float:
    return int(value) if float(value).is_integer() else value


def scalar_metrics(legacy_code: str = "PRJ-18") -> dict:
    result = compute_all(legacy_code)
    q1 = result["q1_hours_project_oct"]["value"][PROJECT_NAMES["Nimbus"]]
    harbor = result["q2_spend_vs_budget"]["value"][PROJECT_NAMES["Harbor"]]
    q2 = harbor["spend_inr"] - harbor["budget_inr"]
    q3 = result["q3_milestone_slip_days"]["value"]["MS01"]["slip_days"]
    q4 = len(result["q4_open_tickets"]["value"]["by_project"].get(
        PROJECT_NAMES["Keel"], []
    ))
    q5 = result["q5_spend_for_code"]["value"]["spend_inr"]
    return {
        "q1_hours_project_oct": _whole(q1),
        "q2_spend_vs_budget": _whole(q2),
        "q3_milestone_slip_days": _whole(q3),
        "q4_open_tickets": _whole(q4),
        "q5_spend_for_code": _whole(q5),
        "q6_stakeholder_score": "UNANSWERABLE",
    }


def _fmt(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def print_report(code: str = "PRJ-18") -> None:
    result = compute_all(code)
    print(f"Reporting date: {result['as_of']}\n")

    print("q1_hours_project_oct  [timesheets.csv]")
    for project, hours in result["q1_hours_project_oct"]["value"].items():
        print(f"  {project:9} {_fmt(hours)} h")

    print("\nq2_spend_vs_budget  [timesheets.csv, budgets.csv]")
    for project, row in result["q2_spend_vs_budget"]["value"].items():
        flag = "OVER" if row["variance_inr"] < 0 else "ok"
        print(
            f"  {project:9} spend {_fmt(row['spend_inr']):>10}  "
            f"budget {_fmt(row['budget_inr']):>10}  "
            f"variance {_fmt(row['variance_inr']):>11}  "
            f"({row['pct_used']}% used, {flag})"
        )

    print("\nq3_milestone_slip_days  [milestones.csv]")
    for milestone_id, row in result["q3_milestone_slip_days"]["value"].items():
        print(
            f"  {milestone_id} {row['project_code']:9} {row['milestone_name']:18} "
            f"v1 {row['planned_v1']} -> {row['latest_current']}  "
            f"slip {row['slip_days']:>2}d  ({row['status']})"
        )

    print("\nq4_open_tickets  [tickets.csv]")
    q4 = result["q4_open_tickets"]["value"]
    print(f"  total open: {q4['total_open']}")
    for project, tickets in q4["by_project"].items():
        print(f"  {project:9} {len(tickets)}: {', '.join(tickets)}")

    print(f"\nq5_spend_for_code  [timesheets.csv, budgets.csv]  requested={code}")
    q5 = result["q5_spend_for_code"]["value"]
    print(f"  resolved project: {q5['resolved_project']}")
    print(f"  spend for project: {_fmt(q5['spend_inr'])} INR")
    if q5["spend_on_literal_code_inr"] is not None:
        print(
            f"  raw rows tagged {q5['requested_code']}: "
            f"{_fmt(q5['spend_on_literal_code_inr'])} INR (before mapping)"
        )

    print("\nq6_stakeholder_score  []")
    print(f"  {result['q6_stakeholder_score']['value']}")


if __name__ == "__main__":
    print_report()
