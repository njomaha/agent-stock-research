"""Render a StockResearchReport as console text or JSON."""
import dataclasses
import json

from models import StockResearchReport

_ARROW = {"improving": "improving (+)", "deteriorating": "deteriorating (-)", "stable": "stable (=)",
          "up": "up (+)", "down": "down (-)"}


def _fmt(val, suffix=""):
    return f"{val:.1f}{suffix}" if isinstance(val, (int, float)) else "N/A"


def render_console(report: StockResearchReport) -> str:
    lines: list[str] = []
    lines.append(f"=== Stock Research Report: {report.ticker} (FY{report.fiscal_year}) ===\n")

    # --- Risk trajectory (by category + net) ---
    lines.append("--- Risk Trajectory ---")
    lines.append(f"10-K baseline overall severity: {_fmt(report.risk_profile.overall_severity)}/5")
    for category, score in report.risk_profile.category_scores.items():
        latest_delta = None
        for q_report in reversed(report.risk_deltas):
            match = next((d for d in q_report.deltas if d.category == category), None)
            if match:
                latest_delta = match
                break
        if latest_delta:
            lines.append(
                f"  {category}: baseline {score:.1f} -> latest {latest_delta.quarter_score:.1f} "
                f"({latest_delta.delta:+.1f}, {latest_delta.direction})"
            )
        else:
            lines.append(f"  {category}: baseline {score:.1f} (no quarterly data)")
    if report.risk_deltas:
        net_trend = report.risk_deltas[-1].trend
        lines.append(f"Net risk trend (latest quarter): {_ARROW.get(net_trend, net_trend)}")
    else:
        lines.append("Net risk trend: N/A (no 10-Q data)")
    lines.append("")

    # --- Earnings momentum ---
    lines.append("--- Earnings Momentum ---")
    if report.earnings.annual:
        a = report.earnings.annual
        lines.append(
            f"Annual: revenue {_fmt(a.revenue)}  gross margin {_fmt(a.gross_margin, '%')}  "
            f"operating margin {_fmt(a.operating_margin, '%')}  net margin {_fmt(a.net_margin, '%')}  "
            f"EPS {_fmt(a.eps)}"
        )
    for q in report.earnings.quarters:
        lines.append(
            f"  {q.period_label}: revenue {_fmt(q.revenue)}  gross {_fmt(q.gross_margin, '%')}  "
            f"op {_fmt(q.operating_margin, '%')}  net {_fmt(q.net_margin, '%')}  EPS {_fmt(q.eps)}"
        )
    lines.append(f"Revenue momentum: {_ARROW.get(report.earnings.momentum, report.earnings.momentum)}")
    lines.append(f"Margin health: {report.earnings.margin_health}")
    lines.append(f"Earnings quality score: {report.earnings.quality_score:.2f}/1.0")
    for flag in report.earnings.quality_flags:
        lines.append(f"  [!] {flag}")
    lines.append("")

    # --- Sector positioning ---
    lines.append("--- Sector Positioning ---")
    lines.append(f"Sector: {report.sector.sector} / Industry: {report.sector.industry}")
    lines.append(f"Peers benchmarked: {', '.join(report.sector.peers) or 'N/A'}")
    lines.append(
        f"Revenue growth vs. sector: {_fmt(report.sector.revenue_growth_relative, 'pts')}  "
        f"Margin vs. sector: {_fmt(report.sector.margin_relative, 'pts')}  "
        f"Earnings quality vs. sector: {_fmt(report.sector.earnings_quality_relative, 'pts')}"
    )
    lines.append(f"Maturity: {report.sector.maturity}   Positioning: {report.sector.positioning}")
    for flag in report.sector.flags:
        lines.append(f"  [!] {flag}")
    lines.append("")

    # --- Valuation & Sentiment (supporting detail) ---
    v, s = report.valuation, report.sentiment
    lines.append("--- Valuation & Sentiment ---")
    lines.append(
        f"P/E (trailing/forward): {_fmt(v.pe_trailing)}/{_fmt(v.pe_forward)}  EV/EBITDA: {_fmt(v.ev_ebitda)}  "
        f"Debt/FCF: {_fmt(v.debt_to_fcf)}  FCF yield: {_fmt(v.fcf_yield, '%')}"
    )
    lines.append(
        f"Analyst consensus: {s.consensus_rating or 'N/A'}  Mean target: {_fmt(s.mean_target)}  "
        f"Current price: {_fmt(s.current_price)}  Analysts: {s.num_analysts or 'N/A'}"
    )
    for change in s.recent_changes:
        lines.append(f"  {change}")
    lines.append("")

    # --- Final recommendation ---
    lines.append("--- Final Recommendation ---")
    lines.append(f"Action: {report.recommendation.action.upper()}")
    lines.append(f"Confidence: {report.recommendation.confidence:.0%}")
    lines.append("Key drivers:")
    for driver in report.recommendation.key_drivers:
        lines.append(f"  - {driver}")
    lines.append(f"Composite score: {report.composite.weighted_score:.1f}/100")

    if report.warnings:
        lines.append("")
        lines.append("--- Warnings ---")
        for w in report.warnings:
            lines.append(f"  * {w}")

    return "\n".join(lines)


def render_json(report: StockResearchReport) -> str:
    return json.dumps(dataclasses.asdict(report), indent=2, default=str)
