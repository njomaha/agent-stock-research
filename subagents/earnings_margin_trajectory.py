"""(c) Earnings & Margin Trajectory: revenue/margin/EPS trends, YoY + QoQ, quality flags.

Pure deterministic math against SEC XBRL structured facts -- no LLM involved,
so results are reproducible and auditable.
"""
from typing import Optional

import config
from data_sources.base import AgentContext
from data_sources.xbrl_utils import get_period_metrics
from models import EarningsMetrics, EarningsTrajectory

_FLAT_REVENUE_PCT = config.MARGIN_EXPANSION_FLAT_REVENUE_PCT
_QUARTERS = ["Q1", "Q2", "Q3"]


def _pct_change(new: Optional[float], old: Optional[float]) -> Optional[float]:
    if new is None or old is None or old == 0:
        return None
    return (new - old) / abs(old) * 100.0


def _pt_change(new: Optional[float], old: Optional[float]) -> Optional[float]:
    if new is None or old is None:
        return None
    return new - old


def _to_metrics(label: str, raw: dict) -> EarningsMetrics:
    revenue = raw.get("revenue")
    gross_profit = raw.get("gross_profit")
    operating_income = raw.get("operating_income")
    net_income = raw.get("net_income")
    return EarningsMetrics(
        period_label=label,
        revenue=revenue,
        gross_margin=(gross_profit / revenue * 100.0) if revenue and gross_profit is not None else None,
        operating_margin=(operating_income / revenue * 100.0) if revenue and operating_income is not None else None,
        net_margin=(net_income / revenue * 100.0) if revenue and net_income is not None else None,
        eps=raw.get("eps_diluted"),
    )


def run(ctx: AgentContext) -> EarningsTrajectory:
    facts = ctx.filing_source.get_company_facts(ctx.ticker)
    if not facts:
        ctx.warn(f"XBRL company facts unavailable for {ctx.ticker}")
        return EarningsTrajectory(ticker=ctx.ticker, fiscal_year=ctx.fiscal_year)

    annual_raw = get_period_metrics(facts, ctx.fiscal_year, "FY", "10-K")
    prior_annual_raw = get_period_metrics(facts, ctx.fiscal_year - 1, "FY", "10-K")
    annual = _to_metrics(f"FY{ctx.fiscal_year}", annual_raw) if annual_raw.get("revenue") is not None else None
    prior_annual = (
        _to_metrics(f"FY{ctx.fiscal_year - 1}", prior_annual_raw)
        if prior_annual_raw.get("revenue") is not None
        else None
    )
    if annual is None:
        ctx.warn(f"Annual (10-K) earnings figures unavailable for {ctx.ticker} FY{ctx.fiscal_year}")

    quarters: list[EarningsMetrics] = []
    quarter_yoy_raw: dict[str, dict] = {}
    for q in _QUARTERS:
        raw_q = get_period_metrics(facts, ctx.fiscal_year, q, "10-Q")
        if raw_q.get("revenue") is None:
            continue
        quarters.append(_to_metrics(q, raw_q))
        prior_q_raw = get_period_metrics(facts, ctx.fiscal_year - 1, q, "10-Q")
        quarter_yoy_raw[q] = prior_q_raw

    if not quarters:
        ctx.warn(f"No 10-Q earnings figures found for {ctx.ticker} FY{ctx.fiscal_year}")

    # annual-level YoY
    yoy_deltas: dict[str, float] = {}
    if annual and prior_annual:
        for key, a, b in [
            ("revenue_growth_pct", _pct_change(annual.revenue, prior_annual.revenue), None),
            ("eps_growth_pct", _pct_change(annual.eps, prior_annual.eps), None),
            ("gross_margin_delta_pts", _pt_change(annual.gross_margin, prior_annual.gross_margin), None),
            ("operating_margin_delta_pts", _pt_change(annual.operating_margin, prior_annual.operating_margin), None),
            ("net_margin_delta_pts", _pt_change(annual.net_margin, prior_annual.net_margin), None),
        ]:
            if a is not None:
                yoy_deltas[key] = a

    # per-quarter QoQ (sequential) and YoY (vs. same quarter prior year)
    qoq_deltas: list[dict[str, float]] = []
    for i, qm in enumerate(quarters):
        entry: dict[str, float] = {"period": qm.period_label}
        if i > 0:
            prev = quarters[i - 1]
            for key, val in [
                ("revenue_qoq_pct", _pct_change(qm.revenue, prev.revenue)),
                ("eps_qoq_pct", _pct_change(qm.eps, prev.eps)),
                ("operating_margin_qoq_delta_pts", _pt_change(qm.operating_margin, prev.operating_margin)),
            ]:
                if val is not None:
                    entry[key] = val
        prior_year_raw = quarter_yoy_raw.get(qm.period_label, {})
        if prior_year_raw.get("revenue") is not None:
            prior_year_q = _to_metrics(f"{qm.period_label} PY", prior_year_raw)
            for key, val in [
                ("revenue_yoy_pct", _pct_change(qm.revenue, prior_year_q.revenue)),
                ("eps_yoy_pct", _pct_change(qm.eps, prior_year_q.eps)),
                ("operating_margin_yoy_delta_pts", _pt_change(qm.operating_margin, prior_year_q.operating_margin)),
            ]:
                if val is not None:
                    entry[key] = val
        qoq_deltas.append(entry)

    # momentum + margin health from the most recent quarter's YoY figures,
    # falling back to annual YoY if no quarterly data is available.
    latest = qoq_deltas[-1] if qoq_deltas else {}
    revenue_growth = latest.get("revenue_yoy_pct", yoy_deltas.get("revenue_growth_pct"))
    margin_delta = latest.get("operating_margin_yoy_delta_pts", yoy_deltas.get("operating_margin_delta_pts"))

    if revenue_growth is None:
        momentum = "stable"
    elif revenue_growth > 5:
        momentum = "up"
    elif revenue_growth < -5:
        momentum = "down"
    else:
        momentum = "stable"

    if margin_delta is None:
        margin_health = "stable"
    elif margin_delta > 1:
        margin_health = "expanding"
    elif margin_delta < -1:
        margin_health = "contracting"
    else:
        margin_health = "stable"

    quality_flags: list[str] = []
    if margin_health == "expanding" and (revenue_growth is None or revenue_growth < _FLAT_REVENUE_PCT):
        quality_flags.append(
            "Margins expanding while revenue is flat/declining -- likely cost cuts, lower-quality earnings"
        )
        quality_score = 0.35 if momentum == "down" else 0.5
    elif momentum == "up" and margin_health == "expanding":
        quality_score = 0.9
    elif momentum == "up":
        quality_score = 0.75
    elif momentum == "down" and margin_health == "contracting":
        quality_score = 0.2
    else:
        quality_score = 0.6

    return EarningsTrajectory(
        ticker=ctx.ticker,
        fiscal_year=ctx.fiscal_year,
        annual=annual,
        quarters=quarters,
        yoy_deltas=yoy_deltas,
        qoq_deltas=qoq_deltas,
        momentum=momentum,
        margin_health=margin_health,
        quality_score=quality_score,
        quality_flags=quality_flags,
    )
