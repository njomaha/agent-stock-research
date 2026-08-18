"""(a) 10-K Risk Profile: extract, categorize, and severity-score annual risk factors."""
import config
from data_sources.base import AgentContext
from models import RiskFactor, RiskProfile10K

_SYSTEM = f"""You are a financial risk analyst. Given the "Risk Factors" section of a
company's 10-K annual report, extract each distinct risk factor discussed.

Categorize each risk into EXACTLY ONE of these categories:
{", ".join(config.RISK_CATEGORIES)}

Score each risk's severity from 1 (minor/boilerplate) to 5 (severe, could
materially impair the business). Consider specificity, magnitude, and
immediacy of the risk as described in the text -- generic boilerplate risks
that apply to nearly any company score lower than risks specific and
material to this company.

Output a JSON array of objects: [{{"category": str, "description": str (one
sentence summary), "severity": int}}]. Extract at most 25 of the most
material risks if there are more."""


def run(ctx: AgentContext) -> RiskProfile10K:
    text = ctx.filing_source.get_10k_risk_text(ctx.ticker, ctx.fiscal_year)
    if not text:
        ctx.warn(f"10-K risk factors text unavailable for {ctx.ticker} FY{ctx.fiscal_year}")
        return RiskProfile10K(
            ticker=ctx.ticker, fiscal_year=ctx.fiscal_year, source_note="unavailable"
        )

    try:
        raw = ctx.llm_client.extract_json(_SYSTEM, text)
    except Exception as exc:
        ctx.warn(f"10-K risk extraction failed: {exc}")
        return RiskProfile10K(
            ticker=ctx.ticker, fiscal_year=ctx.fiscal_year, source_note="extraction_failed"
        )

    risk_factors = [
        RiskFactor(
            category=item.get("category", "Operational"),
            description=item.get("description", ""),
            severity=int(item.get("severity", 3)),
        )
        for item in raw
        if isinstance(item, dict)
    ]

    category_scores: dict[str, float] = {}
    for category in config.RISK_CATEGORIES:
        matches = [rf.severity for rf in risk_factors if rf.category == category]
        category_scores[category] = sum(matches) / len(matches) if matches else 0.0

    overall_severity = (
        sum(rf.severity for rf in risk_factors) / len(risk_factors) if risk_factors else 0.0
    )

    return RiskProfile10K(
        ticker=ctx.ticker,
        fiscal_year=ctx.fiscal_year,
        risk_factors=risk_factors,
        category_scores=category_scores,
        overall_severity=overall_severity,
        source_note="10-K Item 1A",
    )
