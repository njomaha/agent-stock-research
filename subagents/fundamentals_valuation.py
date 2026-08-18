"""(e) Fundamentals & Valuation: debt/FCF and standard multiples."""
from data_sources.base import AgentContext
from models import ValuationProfile


def run(ctx: AgentContext) -> ValuationProfile:
    raw = ctx.fundamentals_source.get_valuation_inputs(ctx.ticker)
    if not raw:
        ctx.warn(f"Valuation inputs unavailable for {ctx.ticker}")
        return ValuationProfile(ticker=ctx.ticker)

    total_debt = raw.get("total_debt")
    fcf = raw.get("free_cash_flow")
    market_cap = raw.get("market_cap")

    debt_to_fcf = (total_debt / fcf) if total_debt is not None and fcf else None
    fcf_yield = (fcf / market_cap * 100.0) if fcf is not None and market_cap else None

    return ValuationProfile(
        ticker=ctx.ticker,
        market_cap=market_cap,
        pe_trailing=raw.get("pe_trailing"),
        pe_forward=raw.get("pe_forward"),
        ev_ebitda=raw.get("ev_ebitda"),
        total_debt=total_debt,
        free_cash_flow=fcf,
        debt_to_fcf=debt_to_fcf,
        fcf_yield=fcf_yield,
    )
