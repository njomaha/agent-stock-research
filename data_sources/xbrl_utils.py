"""Helpers for picking the right value out of SEC XBRL companyfacts JSON.

companyfacts entries look like:
    {"start": "2023-10-01", "end": "2023-12-31", "val": 123456000,
     "accn": "...", "fy": 2024, "fp": "Q1", "form": "10-Q", "filed": "..."}

The same concept (e.g. revenue) is reported multiple times with different
start/end spans (quarter-only vs. year-to-date), so we filter by duration to
get the standalone period figure rather than a cumulative one.
"""
from datetime import date
from typing import Any, Optional

REVENUE_TAGS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
]
GROSS_PROFIT_TAGS = ["GrossProfit"]
OPERATING_INCOME_TAGS = ["OperatingIncomeLoss"]
NET_INCOME_TAGS = ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"]
EPS_DILUTED_TAGS = ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"]

QUARTER_DAY_RANGE = (60, 100)
ANNUAL_DAY_RANGE = (340, 380)


def _duration_days(entry: dict[str, Any]) -> Optional[int]:
    try:
        start = date.fromisoformat(entry["start"])
        end = date.fromisoformat(entry["end"])
        return (end - start).days
    except (KeyError, ValueError):
        return None


def _pick_best(
    entries: list[dict[str, Any]], fy: int, fp: str, form: str, day_range: tuple[int, int]
) -> Optional[float]:
    candidates = []
    for e in entries:
        if e.get("fy") != fy or e.get("fp") != fp or e.get("form") != form:
            continue
        days = _duration_days(e)
        if days is None or not (day_range[0] <= days <= day_range[1]):
            continue
        candidates.append(e)
    if not candidates:
        return None
    candidates.sort(key=lambda e: e.get("filed", ""), reverse=True)
    return candidates[0].get("val")


def get_metric(
    facts: dict[str, Any], tag_candidates: list[str], fy: int, fp: str, form: str,
    day_range: tuple[int, int],
) -> Optional[float]:
    us_gaap = facts.get("facts", {}).get("us-gaap", {})
    for tag in tag_candidates:
        node = us_gaap.get(tag)
        if not node:
            continue
        entries = node.get("units", {}).get("USD") or node.get("units", {}).get("USD/shares")
        if not entries:
            continue
        val = _pick_best(entries, fy, fp, form, day_range)
        if val is not None:
            return val
    return None


def get_period_metrics(facts: dict[str, Any], fiscal_year: int, fp: str, form: str) -> dict[str, Optional[float]]:
    """fp: 'FY' for the 10-K, 'Q1'/'Q2'/'Q3' for 10-Qs. form: '10-K' or '10-Q'."""
    day_range = ANNUAL_DAY_RANGE if fp == "FY" else QUARTER_DAY_RANGE
    return {
        "revenue": get_metric(facts, REVENUE_TAGS, fiscal_year, fp, form, day_range),
        "gross_profit": get_metric(facts, GROSS_PROFIT_TAGS, fiscal_year, fp, form, day_range),
        "operating_income": get_metric(facts, OPERATING_INCOME_TAGS, fiscal_year, fp, form, day_range),
        "net_income": get_metric(facts, NET_INCOME_TAGS, fiscal_year, fp, form, day_range),
        "eps_diluted": get_metric(facts, EPS_DILUTED_TAGS, fiscal_year, fp, form, day_range),
    }
