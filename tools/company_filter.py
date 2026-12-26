#!/usr/bin/env python3
"""Filter and score companies based on their track records.

Usage examples:
    python tools/company_filter.py list
    python tools/company_filter.py list --tier product,mnc --min-score 60
    python tools/company_filter.py list --paid-only --no-high-layoff-risk --exclude-flag unpaid_period
    python tools/company_filter.py list --format markdown
    python tools/company_filter.py filter-jobs job_scraper/jobs.json --min-score 55
    python tools/company_filter.py add --name "Sarvam AI" --tier startup --founded 2023 --rating 4.4 --stipend-type paid
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "company_research" / "track_records.json"

VALID_TIERS = ("product", "mnc", "midcap", "startup", "ngo", "unknown")
STIPEND_RELIABILITY_POINTS = {
    "high": 20,
    "medium": 13,
    "low": 4,
    "unknown": 10,
}
PPO_POINTS = {
    "high": 15,
    "medium": 10,
    "low": 3,
    "unknown": 7,
}
LAYOFF_PENALTY = {
    "none": 0,
    "low": 0,
    "moderate": 8,
    "high": 20,
    "unknown": 4,
}
STIPEND_TYPE_POINTS = {
    "paid": 15,
    "partial_unpaid": 4,
    "unpaid": 0,
    "unknown": 7,
}
TIER_BASE_POINTS = {
    "product": 15,
    "mnc": 15,
    "midcap": 11,
    "startup": 8,
    "ngo": 6,
    "unknown": 5,
}
FLAG_PENALTIES = {
    "unpaid_period": 10,
    "unpaid_only": 15,
    "six_day_week": 6,
    "bond_required": 15,
    "ghosting_risk": 12,
    "recent_layoffs": 12,
    "poor_reviews": 12,
    "pay_delay": 18,
}


def compute_track_record_score(record: dict[str, Any], current_year: int | None = None) -> int:
    """Compute a deterministic 0-100 track record score for a company record."""
    if current_year is None:
        current_year = dt.date.today().year

    score = 0.0

    # Tier / stability baseline (max 15)
    tier = str(record.get("tier") or "unknown").lower()
    score += TIER_BASE_POINTS.get(tier, 5)

    # Company age / longevity (max 15)
    founded_year = record.get("founded_year")
    if isinstance(founded_year, (int, float)) and 1800 <= founded_year <= current_year:
        age = current_year - int(founded_year)
        if age >= 15:
            score += 15
        elif age >= 7:
            score += 12
        elif age >= 3:
            score += 9
        else:
            score += 6
    else:
        score += 7  # Neutral when unknown

    # Stipend type (max 15)
    stipend_type = str(record.get("stipend_type") or "unknown").lower()
    score += STIPEND_TYPE_POINTS.get(stipend_type, 7)

    # Stipend reliability (max 20)
    stipend_rel = str(record.get("stipend_reliability") or "unknown").lower()
    score += STIPEND_RELIABILITY_POINTS.get(stipend_rel, 10)

    # PPO / full-time conversion signal (max 15)
    ppo = str(record.get("ppo_conversion") or "unknown").lower()
    score += PPO_POINTS.get(ppo, 7)

    # Average employee rating (max 20; neutral 10 when unverified/null)
    avg_rating = record.get("avg_rating")
    if isinstance(avg_rating, (int, float)) and 0 <= avg_rating <= 5:
        score += (float(avg_rating) / 5.0) * 20.0
    else:
        score += 10.0

    # Layoff risk penalty
    layoff_risk = str(record.get("layoff_risk") or "unknown").lower()
    score -= LAYOFF_PENALTY.get(layoff_risk, 4)

    # Red-flag penalties
    for flag in record.get("flags") or []:
        score -= FLAG_PENALTIES.get(str(flag).lower(), 8)

    return max(0, min(100, round(score)))


def load_db(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    if not db_path.exists():
        return {"schema_version": "1.0", "companies": []}
    with db_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or "companies" not in data:
        raise ValueError(f"Invalid track records database format in {db_path}")
    return data


def save_db(data: dict[str, Any], db_path: Path = DEFAULT_DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with db_path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def filter_companies(
    companies: list[dict[str, Any]],
    *,
    tiers: set[str] | None = None,
    min_score: int | None = None,
    min_rating: float | None = None,
    min_age: int | None = None,
    paid_only: bool = False,
    no_high_layoff_risk: bool = False,
    exclude_flags: set[str] | None = None,
    query: str | None = None,
    current_year: int | None = None,
) -> list[dict[str, Any]]:
    """Return filtered companies enriched with computed ``track_record_score``."""
    if current_year is None:
        current_year = dt.date.today().year

    norm_tiers = {t.strip().lower() for t in tiers if t.strip()} if tiers else None
    norm_excluded = {f.strip().lower() for f in exclude_flags if f.strip()} if exclude_flags else set()
    norm_query = query.strip().lower() if query else ""

    results: list[dict[str, Any]] = []
    for raw in companies:
        score = compute_track_record_score(raw, current_year=current_year)
        tier = str(raw.get("tier") or "unknown").lower()
        flags = {str(f).lower() for f in (raw.get("flags") or [])}
        stipend_type = str(raw.get("stipend_type") or "unknown").lower()
        layoff_risk = str(raw.get("layoff_risk") or "unknown").lower()
        avg_rating = raw.get("avg_rating")
        founded_year = raw.get("founded_year")

        if norm_tiers and tier not in norm_tiers:
            continue
        if min_score is not None and score < min_score:
            continue
        if min_rating is not None:
            if not isinstance(avg_rating, (int, float)) or float(avg_rating) < min_rating:
                continue
        if min_age is not None:
            if not isinstance(founded_year, (int, float)) or (current_year - int(founded_year)) < min_age:
                continue
        if paid_only and stipend_type != "paid":
            continue
        if no_high_layoff_risk and layoff_risk == "high":
            continue
        if norm_excluded and (flags & norm_excluded):
            continue
        if norm_query:
            haystack = " ".join(
                str(raw.get(k) or "") for k in ("name", "location", "notes", "tier", "funding_stage")
            ).lower()
            if norm_query not in haystack:
                continue

        enriched = dict(raw)
        enriched["track_record_score"] = score
        results.append(enriched)

    results.sort(key=lambda r: (-r["track_record_score"], str(r.get("name") or "").lower()))
    return results


def _normalize_company_name(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def filter_jobs_by_track_record(
    jobs: list[dict[str, Any]],
    companies: list[dict[str, Any]],
    *,
    allow_unknown_companies: bool = True,
    **filter_kwargs: Any,
) -> list[dict[str, Any]]:
    """Filter a list of job dicts (each having a ``company`` key) against track record rules."""
    passing = filter_companies(companies, **filter_kwargs)
    passing_map = {_normalize_company_name(str(c.get("name") or "")): c for c in passing}
    known_keys = {_normalize_company_name(str(c.get("name") or "")) for c in companies}

    kept: list[dict[str, Any]] = []
    for job in jobs:
        cname = str(job.get("company") or "")
        key = _normalize_company_name(cname)
        if key in passing_map:
            enriched = dict(job)
            enriched["track_record_score"] = passing_map[key]["track_record_score"]
            enriched["company_tier"] = passing_map[key].get("tier")
            kept.append(enriched)
        elif allow_unknown_companies and key not in known_keys:
            enriched = dict(job)
            enriched["track_record_score"] = None
            enriched["company_tier"] = "unknown"
            kept.append(enriched)
    return kept


def _format_markdown(records: list[dict[str, Any]]) -> str:
    if not records:
        return "No companies matched the selected track record filters."
    lines = [
        "| Company | Tier | Score | Rating | Stipend | PPO | Layoff Risk | Flags |",
        "|---|---|---:|---:|---|---|---|---|",
    ]
    for r in records:
        rating = f"{r['avg_rating']:.1f}" if isinstance(r.get("avg_rating"), (int, float)) else "—"
        flags = ", ".join(r.get("flags") or []) or "—"
        lines.append(
            f"| {r.get('name', '—')} | {r.get('tier', 'unknown')} | {r['track_record_score']} "
            f"| {rating} | {r.get('stipend_type', 'unknown')} | {r.get('ppo_conversion', 'unknown')} "
            f"| {r.get('layoff_risk', 'unknown')} | {flags} |"
        )
    return "\n".join(lines)


def _load_jobs_file(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    with path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("jobs"), list):
        return payload["jobs"]
    raise ValueError(f"Unsupported jobs file structure in {path}")


def _add_filter_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--tier", help="Comma-separated tiers (product,mnc,midcap,startup,ngo)")
    parser.add_argument("--min-score", type=int, help="Minimum track record score (0-100)")
    parser.add_argument("--min-rating", type=float, help="Minimum verified employee rating (0-5)")
    parser.add_argument("--min-age", type=int, help="Minimum company age in years")
    parser.add_argument("--paid-only", action="store_true", help="Only include paid internships")
    parser.add_argument("--no-high-layoff-risk", action="store_true", help="Exclude high layoff risk companies")
    parser.add_argument("--exclude-flag", help="Comma-separated red flags to exclude")
    parser.add_argument("--query", help="Search substring across name, location, notes, tier")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Filter and score companies by track record.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Path to track_records.json")
    sub = parser.add_subparsers(dest="command", required=True)

    list_p = sub.add_parser("list", help="List and filter tracked companies.")
    _add_filter_args(list_p)
    list_p.add_argument("--format", choices=("markdown", "json"), default="markdown")

    jobs_p = sub.add_parser("filter-jobs", help="Filter a scraped jobs JSON/CSV file by company track record.")
    jobs_p.add_argument("jobs_file", type=Path, help="Path to jobs JSON or CSV file")
    jobs_p.add_argument("--strict", action="store_true", help="Drop jobs from companies not in track_records.json")
    jobs_p.add_argument("--format", choices=("markdown", "json"), default="json")
    _add_filter_args(jobs_p)

    add_p = sub.add_parser("add", help="Add or update a company track record.")
    add_p.add_argument("--name", required=True)
    add_p.add_argument("--tier", choices=VALID_TIERS, default="unknown")
    add_p.add_argument("--founded", type=int, default=None)
    add_p.add_argument("--funding-stage", default="unknown")
    add_p.add_argument("--location", default="")
    add_p.add_argument("--rating", type=float, default=None)
    add_p.add_argument("--stipend-type", choices=("paid", "partial_unpaid", "unpaid", "unknown"), default="unknown")
    add_p.add_argument("--stipend-reliability", choices=("high", "medium", "low", "unknown"), default="unknown")
    add_p.add_argument("--ppo", choices=("high", "medium", "low", "unknown"), default="unknown")
    add_p.add_argument("--layoff-risk", choices=("none", "low", "moderate", "high", "unknown"), default="unknown")
    add_p.add_argument("--flag", action="append", default=[], help="Red flag (repeatable)")
    add_p.add_argument("--notes", default="")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    data = load_db(args.db)
    companies = data.get("companies", [])

    if args.command == "add":
        record = {
            "name": args.name,
            "tier": args.tier,
            "founded_year": args.founded,
            "funding_stage": args.funding_stage,
            "location": args.location,
            "avg_rating": args.rating,
            "stipend_type": args.stipend_type,
            "stipend_reliability": args.stipend_reliability,
            "ppo_conversion": args.ppo,
            "layoff_risk": args.layoff_risk,
            "response_rate": None,
            "flags": args.flag,
            "sources": [],
            "notes": args.notes,
            "last_updated": dt.date.today().isoformat(),
        }
        key = _normalize_company_name(args.name)
        replaced = False
        for i, existing in enumerate(companies):
            if _normalize_company_name(str(existing.get("name") or "")) == key:
                companies[i] = record
                replaced = True
                break
        if not replaced:
            companies.append(record)
        data["companies"] = companies
        save_db(data, args.db)
        score = compute_track_record_score(record)
        action = "Updated" if replaced else "Added"
        print(f"{action} '{args.name}' (track record score: {score}/100)")
        return 0

    tiers = set(args.tier.split(",")) if args.tier else None
    exclude_flags = set(args.exclude_flag.split(",")) if args.exclude_flag else None

    if args.command == "list":
        filtered = filter_companies(
            companies,
            tiers=tiers,
            min_score=args.min_score,
            min_rating=args.min_rating,
            min_age=args.min_age,
            paid_only=args.paid_only,
            no_high_layoff_risk=args.no_high_layoff_risk,
            exclude_flags=exclude_flags,
            query=args.query,
        )
        if args.format == "json":
            print(json.dumps(filtered, indent=2, ensure_ascii=False))
        else:
            print(_format_markdown(filtered))
        return 0

    if args.command == "filter-jobs":
        jobs = _load_jobs_file(args.jobs_file)
        kept = filter_jobs_by_track_record(
            jobs,
            companies,
            allow_unknown_companies=not args.strict,
            tiers=tiers,
            min_score=args.min_score,
            min_rating=args.min_rating,
            min_age=args.min_age,
            paid_only=args.paid_only,
            no_high_layoff_risk=args.no_high_layoff_risk,
            exclude_flags=exclude_flags,
            query=args.query,
        )
        if args.format == "json":
            print(json.dumps(kept, indent=2, ensure_ascii=False))
        else:
            for j in kept:
                score = j.get("track_record_score")
                score_str = str(score) if score is not None else "unknown"
                print(f"- **{j.get('company', 'Unknown')}** — {j.get('role', j.get('title', 'Role'))} (score: {score_str})")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
