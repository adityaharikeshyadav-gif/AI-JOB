"""Tests for tools/company_filter.py."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import company_filter as cf  # noqa: E402


class TestCompanyFilter(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_companies = [
            {
                "name": "Alpha Product",
                "tier": "product",
                "founded_year": 2015,
                "funding_stage": "public",
                "location": "Bengaluru",
                "avg_rating": 4.5,
                "stipend_type": "paid",
                "stipend_reliability": "high",
                "ppo_conversion": "high",
                "layoff_risk": "low",
                "flags": [],
            },
            {
                "name": "Beta MNC",
                "tier": "mnc",
                "founded_year": 1990,
                "funding_stage": "public",
                "location": "Noida",
                "avg_rating": 3.8,
                "stipend_type": "paid",
                "stipend_reliability": "high",
                "ppo_conversion": "medium",
                "layoff_risk": "moderate",
                "flags": [],
            },
            {
                "name": "Gamma Startup",
                "tier": "startup",
                "founded_year": 2024,
                "funding_stage": "seed",
                "location": "Delhi",
                "avg_rating": 2.9,
                "stipend_type": "partial_unpaid",
                "stipend_reliability": "low",
                "ppo_conversion": "low",
                "layoff_risk": "high",
                "flags": ["unpaid_period", "six_day_week"],
            },
            {
                "name": "Delta Unknown",
                "tier": "startup",
                "founded_year": None,
                "funding_stage": "unknown",
                "location": "Remote",
                "avg_rating": None,
                "stipend_type": "paid",
                "stipend_reliability": "unknown",
                "ppo_conversion": "unknown",
                "layoff_risk": "unknown",
                "flags": [],
            },
        ]

    def test_score_ordering(self) -> None:
        alpha = cf.compute_track_record_score(self.sample_companies[0], current_year=2026)
        beta = cf.compute_track_record_score(self.sample_companies[1], current_year=2026)
        gamma = cf.compute_track_record_score(self.sample_companies[2], current_year=2026)
        self.assertGreater(alpha, beta)
        self.assertGreater(beta, gamma)
        self.assertGreaterEqual(alpha, 0)
        self.assertLessEqual(alpha, 100)
        self.assertGreaterEqual(gamma, 0)

    def test_filter_by_tier_and_paid(self) -> None:
        res = cf.filter_companies(
            self.sample_companies,
            tiers={"product", "mnc"},
            paid_only=True,
            current_year=2026,
        )
        self.assertEqual([c["name"] for c in res], ["Alpha Product", "Beta MNC"])

    def test_filter_by_min_rating_excludes_null(self) -> None:
        res = cf.filter_companies(self.sample_companies, min_rating=4.0, current_year=2026)
        self.assertEqual([c["name"] for c in res], ["Alpha Product"])

    def test_filter_by_min_age(self) -> None:
        res = cf.filter_companies(self.sample_companies, min_age=10, current_year=2026)
        self.assertEqual([c["name"] for c in res], ["Alpha Product", "Beta MNC"])

    def test_filter_by_flags_and_layoff_risk(self) -> None:
        res = cf.filter_companies(
            self.sample_companies,
            no_high_layoff_risk=True,
            exclude_flags={"unpaid_period"},
            current_year=2026,
        )
        names = {c["name"] for c in res}
        self.assertNotIn("Gamma Startup", names)
        self.assertIn("Alpha Product", names)

    def test_filter_jobs_strict_and_permissive(self) -> None:
        jobs = [
            {"company": "Alpha Product", "role": "ML Intern"},
            {"company": "Gamma Startup", "role": "Python Intern"},
            {"company": "Brand New Co", "role": "AI Intern"},
        ]
        permissive = cf.filter_jobs_by_track_record(
            jobs,
            self.sample_companies,
            allow_unknown_companies=True,
            paid_only=True,
            no_high_layoff_risk=True,
            current_year=2026,
        )
        self.assertEqual([j["company"] for j in permissive], ["Alpha Product", "Brand New Co"])

        strict = cf.filter_jobs_by_track_record(
            jobs,
            self.sample_companies,
            allow_unknown_companies=False,
            paid_only=True,
            no_high_layoff_risk=True,
            current_year=2026,
        )
        self.assertEqual([j["company"] for j in strict], ["Alpha Product"])

    def test_cli_add_and_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "track_records.json"
            rc = cf.main([
                "--db", str(db),
                "add",
                "--name", "Sarvam AI",
                "--tier", "startup",
                "--founded", "2023",
                "--rating", "4.3",
                "--stipend-type", "paid",
                "--stipend-reliability", "high",
                "--ppo", "medium",
                "--layoff-risk", "low",
            ])
            self.assertEqual(rc, 0)
            data = json.loads(db.read_text(encoding="utf-8"))
            self.assertEqual(len(data["companies"]), 1)
            self.assertEqual(data["companies"][0]["name"], "Sarvam AI")


if __name__ == "__main__":
    unittest.main()
