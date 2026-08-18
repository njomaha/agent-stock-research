"""Post-processing hooks run by the orchestrator immediately after each subagent."""
import statistics

import config
from models import (
    AnalystSentiment,
    CompositeSignal,
    EarningsTrajectory,
    FinalRecommendation,
    RiskDeltaReport,
    RiskProfile10K,
    SectorBenchmark,
    ValuationProfile,
)

_MAX_PLAUSIBLE_MARGIN_PTS = 300.0


def post_extract_earnings_10k(trajectory: EarningsTrajectory) -> EarningsTrajectory:
    """Normalize the annual figures: an out-of-range margin almost certainly means
    the XBRL duration filter picked a mismatched fact -- null it rather than trust it."""
    if trajectory.annual is None:
        return trajectory
    for field in ("gross_margin", "operating_margin", "net_margin"):
        val = getattr(trajectory.annual, field)
        if val is not None and abs(val) > _MAX_PLAUSIBLE_MARGIN_PTS:
            setattr(trajectory.annual, field, None)
    return trajectory


def post_extract_earnings_10q(trajectory: EarningsTrajectory) -> EarningsTrajectory:
    """Flag margin-quality anomalies: margin expanding YoY while revenue is flat/declining."""
    for entry in trajectory.qoq_deltas:
        margin_delta = entry.get("operating_margin_yoy_delta_pts")
        revenue_growth = entry.get("revenue_yoy_pct")
        if margin_delta is not None and margin_delta > 1 and (
            revenue_growth is None or revenue_growth < config.MARGIN_EXPANSION_FLAT_REVENUE_PCT
        ):
            flag = (
                f"{entry['period']}: operating margin expanded {margin_delta:+.1f}pts YoY "
                f"while revenue grew only {revenue_growth if revenue_growth is not None else 'N/A'}% "
                "-- cost-cutting driven, lower quality"
            )
            if flag not in trajectory.quality_flags:
                trajectory.quality_flags.append(flag)
    return trajectory


def post_sector_benchmark(benchmark: SectorBenchmark) -> SectorBenchmark:
    """Flag outlier over/under-performance vs. the sector so it gets scrutinized downstream."""
    stock_growth = benchmark.stock_metrics.get("revenue_growth")
    sector_growth = benchmark.sector_metrics.get("revenue_growth")
    if stock_growth is not None and sector_growth and sector_growth > 0 and stock_growth > 2 * sector_growth:
        benchmark.flags.append(
            f"Revenue growth ({stock_growth:.1f}%) is more than 2x the sector average ({sector_growth:.1f}%)"
        )
    if benchmark.margin_relative is not None and benchmark.margin_relative < 0:
        sector_net = benchmark.sector_metrics.get("net_margin")
        stock_net = benchmark.stock_metrics.get("net_margin")
        if sector_net and stock_net is not None and stock_net < sector_net / 2:
            benchmark.flags.append(
                f"Net margin ({stock_net:.1f}%) is less than half the sector median ({sector_net:.1f}%)"
            )
    return benchmark


def _risk_component(risk: RiskProfile10K) -> tuple[float, bool]:
    if not risk.risk_factors:
        return 50.0, True
    score = max(0.0, min(100.0, (5 - risk.overall_severity) / 4 * 100.0))
    return score, False


def _risk_trend_component(risk_deltas: list[RiskDeltaReport]) -> tuple[float, bool]:
    if not risk_deltas:
        return 50.0, True
    trend_val = {"improving": 1, "stable": 0, "deteriorating": -1}
    avg = sum(trend_val[r.trend] for r in risk_deltas) / len(risk_deltas)
    return max(0.0, min(100.0, 50 + avg * 50)), False


def _earnings_component(earnings: EarningsTrajectory) -> tuple[float, bool]:
    if earnings.annual is None and not earnings.quarters:
        return 50.0, True
    momentum_val = {"up": 1, "stable": 0, "down": -1}[earnings.momentum]
    score = 50 + momentum_val * 30 + (earnings.quality_score - 0.5) * 40
    return max(0.0, min(100.0, score)), False


def _sector_component(sector: SectorBenchmark) -> tuple[float, bool]:
    if not sector.sector_metrics:
        return 50.0, True
    positioning_val = {"outperformer": 1, "in-line": 0, "underperformer": -1}[sector.positioning]
    return max(0.0, min(100.0, 50 + positioning_val * 30)), False


def _valuation_component(valuation: ValuationProfile) -> tuple[float, bool]:
    if valuation.pe_trailing is None and valuation.market_cap is None:
        return 50.0, True
    score = 50.0
    if valuation.pe_trailing:
        score -= (valuation.pe_trailing - 20) * 1.5
    if valuation.fcf_yield is not None:
        score += valuation.fcf_yield * 2
    if valuation.debt_to_fcf is not None:
        score -= max(0.0, valuation.debt_to_fcf - 3) * 3
    return max(0.0, min(100.0, score)), False


_RATING_SCORE = {
    "strong_buy": 90, "buy": 75, "overweight": 75, "outperform": 75,
    "hold": 50, "neutral": 50,
    "underperform": 30, "underweight": 30, "sell": 15, "strong_sell": 10,
}


def _sentiment_component(sentiment: AnalystSentiment) -> tuple[float, bool]:
    if sentiment.consensus_rating is None:
        return 50.0, True
    rating = sentiment.consensus_rating.lower().replace(" ", "_")
    return float(_RATING_SCORE.get(rating, 50.0)), False


def aggregate_signals(
    risk: RiskProfile10K,
    risk_deltas: list[RiskDeltaReport],
    earnings: EarningsTrajectory,
    sector: SectorBenchmark,
    valuation: ValuationProfile,
    sentiment: AnalystSentiment,
) -> CompositeSignal:
    computed = {
        "risk": _risk_component(risk),
        "risk_trend": _risk_trend_component(risk_deltas),
        "earnings_momentum": _earnings_component(earnings),
        "sector_positioning": _sector_component(sector),
        "valuation": _valuation_component(valuation),
        "analyst_sentiment": _sentiment_component(sentiment),
    }
    component_scores = {k: v[0] for k, v in computed.items()}
    missing_count = sum(1 for _, missing in computed.values() if missing)

    weighted_score = sum(component_scores[k] * w for k, w in config.SIGNAL_WEIGHTS.items())

    completeness = 1 - missing_count / len(computed)
    spread = statistics.pstdev(component_scores.values()) if len(component_scores) > 1 else 0.0
    agreement = max(0.0, 1 - spread / 50.0)
    confidence = max(0.0, min(1.0, 0.3 + 0.4 * completeness + 0.3 * agreement))

    return CompositeSignal(component_scores=component_scores, weighted_score=weighted_score, confidence=confidence)


_COMPONENT_LABELS = {
    "risk": "Risk profile",
    "risk_trend": "Risk trend",
    "earnings_momentum": "Earnings momentum",
    "sector_positioning": "Sector positioning",
    "valuation": "Valuation",
    "analyst_sentiment": "Analyst sentiment",
}


def decision_threshold(composite: CompositeSignal) -> FinalRecommendation:
    score = composite.weighted_score
    thresholds = config.DECISION_THRESHOLDS
    if score >= thresholds["buy"]:
        action = "buy"
    elif score >= thresholds["accumulate"]:
        action = "accumulate"
    elif score >= thresholds["hold"]:
        action = "hold"
    else:
        action = "downgrade"

    ranked = sorted(composite.component_scores.items(), key=lambda kv: abs(kv[1] - 50), reverse=True)
    key_drivers = [f"{_COMPONENT_LABELS[k]}: {v:.0f}/100" for k, v in ranked[:3]]

    return FinalRecommendation(action=action, confidence=composite.confidence, key_drivers=key_drivers)
