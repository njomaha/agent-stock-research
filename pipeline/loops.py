"""Conditional re-evaluation loops: re-check signals that look inconsistent or thin.

Distinct from pipeline/hooks.py -- hooks run unconditionally right after a
subagent to normalize/flag; loops run conditionally, sometimes reaching for
extra data (confidence_loop) or cross-checking one subagent's output against
another's (maturity_mismatch_loop) before the composite is trusted.
"""
import config
from data_sources.base import AgentContext
from models import CompositeSignal, EarningsTrajectory, SectorBenchmark

_PERSISTENT_FLAG = (
    "Persistent margin-expansion-without-growth pattern across multiple quarters "
    "-- earnings quality materially weak"
)


def earnings_quality_loop(earnings: EarningsTrajectory) -> EarningsTrajectory:
    """Re-check the QoQ (sequential) series for the same cost-cut pattern the
    post_extract_earnings_10q hook already checked YoY -- catches cases where YoY
    comparisons are unavailable, and escalates severity if the pattern repeats."""
    persistent_flags = 0
    for entry in earnings.qoq_deltas:
        margin_delta = entry.get("operating_margin_qoq_delta_pts")
        revenue_growth = entry.get("revenue_qoq_pct")
        if margin_delta is not None and margin_delta > 1 and (
            revenue_growth is None or revenue_growth < config.MARGIN_EXPANSION_FLAT_REVENUE_PCT
        ):
            persistent_flags += 1
            flag = f"{entry['period']}: sequential (QoQ) margin expansion without revenue growth"
            if flag not in earnings.quality_flags:
                earnings.quality_flags.append(flag)

    if persistent_flags >= 2:
        earnings.quality_score = min(earnings.quality_score, 0.3)
        if _PERSISTENT_FLAG not in earnings.quality_flags:
            earnings.quality_flags.append(_PERSISTENT_FLAG)
    return earnings


def sector_benchmark_loop(sector: SectorBenchmark, earnings: EarningsTrajectory) -> SectorBenchmark:
    """If the stock is a big sector outperformer, require the lead to show up across
    multiple quarters before trusting it -- a single strong quarter isn't sustainable
    outperformance."""
    if sector.positioning != "outperformer":
        return sector

    big_lead = (
        (sector.revenue_growth_relative or 0) > config.OUTPERFORMER_MARGIN_PCT
        or (sector.margin_relative or 0) > config.OUTPERFORMER_MARGIN_PCT
    )
    if not big_lead:
        return sector

    quarters_with_data = [e for e in earnings.qoq_deltas if "revenue_yoy_pct" in e]
    consistent_quarters = sum(1 for e in quarters_with_data if e["revenue_yoy_pct"] > 0)
    if len(quarters_with_data) >= 2 and consistent_quarters < 2:
        sector.positioning = "in-line"
        sector.flags.append(
            "Large sector outperformance is not confirmed across multiple quarters "
            "-- downgraded from outperformer to in-line pending more data"
        )
    return sector


def maturity_mismatch_loop(sector: SectorBenchmark, earnings: EarningsTrajectory) -> SectorBenchmark:
    """A stock classified high-growth on revenue-growth alone, but with declining
    earnings momentum, is mid-transition rather than a clean growth story."""
    if sector.maturity == "high-growth" and earnings.momentum == "down":
        sector.maturity = "transitional"
        sector.flags.append(
            "Revenue growth implies high-growth phase but earnings momentum is declining "
            "-- reclassified as transitional"
        )
    return sector


_COMMENTARY_SYSTEM = """You are a financial analyst. Given recent news headlines about a
company, assess the overall tone. Output JSON: {"sentiment_score": int 0-100
(0=very negative, 50=neutral, 100=very positive), "summary": "one sentence why"}."""


def confidence_loop(composite: CompositeSignal, ctx: AgentContext) -> tuple[CompositeSignal, str | None]:
    """Low-conviction composite -> pull recent commentary/news and fold in a
    lightweight sentiment signal rather than shipping a low-confidence call blind."""
    if composite.confidence >= config.CONFIDENCE_LOOP_THRESHOLD:
        return composite, None

    commentary = ctx.transcript_source.get_recent_commentary(ctx.ticker)
    if not commentary:
        ctx.warn("confidence_loop triggered but no supplementary commentary/news was available")
        return composite, None

    try:
        raw = ctx.llm_client.extract_json(_COMMENTARY_SYSTEM, commentary)
    except Exception as exc:
        ctx.warn(f"confidence_loop commentary summarization failed: {exc}")
        return composite, None

    sentiment_score = raw.get("sentiment_score") if isinstance(raw, dict) else None
    if sentiment_score is None:
        return composite, None

    new_component_scores = dict(composite.component_scores)
    new_component_scores["recent_news_sentiment"] = float(sentiment_score)
    blended_score = composite.weighted_score * 0.9 + float(sentiment_score) * 0.1
    updated = CompositeSignal(
        component_scores=new_component_scores,
        weighted_score=blended_score,
        confidence=min(1.0, composite.confidence + 0.1),
    )
    note = (
        f"Low confidence ({composite.confidence:.2f}) triggered confidence_loop: pulled recent "
        f"news/commentary, sentiment {sentiment_score}/100 -- {raw.get('summary', '')}"
    )
    return updated, note
