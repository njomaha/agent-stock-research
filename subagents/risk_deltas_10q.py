"""(b) 10-Q Risk Deltas: compare Q1/Q2/Q3 risk factors to the 10-K baseline."""
import config
from data_sources.base import AgentContext
from models import RiskDelta, RiskDeltaReport, RiskProfile10K

_DELTA_THRESHOLD = 0.4  # |delta| below this counts as "stable"

_SYSTEM = f"""You are a financial risk analyst tracking how a company's risk profile
changes quarter to quarter. You will be given the "Risk Factors" section (or a
"no material changes" update) from a 10-Q quarterly report, plus the severity
scores (1-5) that were assigned to each risk category from the prior 10-K
annual report.

Categories: {", ".join(config.RISK_CATEGORIES)}

Re-assess the severity (1-5) of EACH category as of this 10-Q, based on the
text. If the 10-Q states there are no material changes to a category's risks,
keep that category's severity equal to its baseline value. If new or
heightened risks are described for a category, raise its severity
accordingly; if a previously flagged risk was resolved or downplayed, lower
it.

Output a JSON object: {{"category_scores": {{category: severity, ...}} covering
ALL listed categories, "notes": "one sentence summary of what changed"}}."""


def _score_quarter(ctx: AgentContext, text: str, baseline: RiskProfile10K) -> dict:
    baseline_str = "\n".join(f"- {c}: {s:.1f}" for c, s in baseline.category_scores.items())
    prompt = f"Baseline severities from the 10-K:\n{baseline_str}\n\n10-Q risk factors text:\n{text}"
    return ctx.llm_client.extract_json(_SYSTEM, prompt)


def run(ctx: AgentContext, baseline: RiskProfile10K) -> list[RiskDeltaReport]:
    reports: list[RiskDeltaReport] = []
    for quarter in ("Q1", "Q2", "Q3"):
        text = ctx.filing_source.get_10q_risk_text(ctx.ticker, ctx.fiscal_year, quarter)
        if not text:
            ctx.warn(f"10-Q {quarter} risk text unavailable for {ctx.ticker} FY{ctx.fiscal_year}")
            continue

        try:
            raw = _score_quarter(ctx, text, baseline)
        except Exception as exc:
            ctx.warn(f"10-Q {quarter} risk delta extraction failed: {exc}")
            continue

        quarter_scores = raw.get("category_scores", {}) if isinstance(raw, dict) else {}

        deltas: list[RiskDelta] = []
        for category in config.RISK_CATEGORIES:
            base_score = baseline.category_scores.get(category, 0.0)
            q_score = float(quarter_scores.get(category, base_score))
            delta = q_score - base_score
            if delta <= -_DELTA_THRESHOLD:
                direction = "improving"
            elif delta >= _DELTA_THRESHOLD:
                direction = "deteriorating"
            else:
                direction = "stable"
            deltas.append(RiskDelta(category, base_score, q_score, delta, direction))

        avg_delta = sum(d.delta for d in deltas) / len(deltas) if deltas else 0.0
        if avg_delta <= -_DELTA_THRESHOLD:
            trend = "improving"
        elif avg_delta >= _DELTA_THRESHOLD:
            trend = "deteriorating"
        else:
            trend = "stable"

        reports.append(
            RiskDeltaReport(
                ticker=ctx.ticker,
                quarter=quarter,
                deltas=deltas,
                trend=trend,
                source_note=raw.get("notes", "") if isinstance(raw, dict) else "",
            )
        )
    return reports
