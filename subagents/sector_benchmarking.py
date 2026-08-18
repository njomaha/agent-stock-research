"""(d) Sector Earnings Maturity & Benchmarking: compare stock to sector peers."""
from typing import Optional

from data_sources.base import AgentContext
from models import SectorBenchmark

_HIGH_GROWTH_PCT = 15.0
_MATURE_PCT = 3.0


def _relative(stock: Optional[float], sector: Optional[float]) -> Optional[float]:
    if stock is None or sector is None:
        return None
    return stock - sector


def run(ctx: AgentContext) -> SectorBenchmark:
    info = ctx.sector_source.get_sector_info(ctx.ticker)
    sector, industry, peers = info.get("sector", "Unknown"), info.get("industry", "Unknown"), info.get("peers", [])

    if not peers:
        ctx.warn(f"No sector peers found for {ctx.ticker} ({sector}); benchmarking will be incomplete")

    # Reuse the same peer-averaging accessor for a single-ticker "average" to
    # get the stock's own metrics on an identical basis (no dependency on the
    # earnings subagent -- keeps this subagent independently swappable).
    stock_metrics = ctx.sector_source.get_sector_averages(ctx.ticker, [ctx.ticker])
    sector_metrics = ctx.sector_source.get_sector_averages(ctx.ticker, peers) if peers else {}

    revenue_growth_relative = _relative(stock_metrics.get("revenue_growth"), sector_metrics.get("revenue_growth"))
    margin_points = [
        _relative(stock_metrics.get(k), sector_metrics.get(k))
        for k in ("gross_margin", "operating_margin", "net_margin")
    ]
    margin_points = [m for m in margin_points if m is not None]
    margin_relative = sum(margin_points) / len(margin_points) if margin_points else None
    earnings_quality_relative = _relative(stock_metrics.get("earnings_growth"), sector_metrics.get("earnings_growth"))

    signals = [revenue_growth_relative, margin_relative, earnings_quality_relative]
    positive = sum(1 for s in signals if s is not None and s > 0)
    negative = sum(1 for s in signals if s is not None and s < 0)
    if positive > negative:
        positioning = "outperformer"
    elif negative > positive:
        positioning = "underperformer"
    else:
        positioning = "in-line"

    stock_growth = stock_metrics.get("revenue_growth")
    if stock_growth is None:
        maturity = "mature"
    elif stock_growth > _HIGH_GROWTH_PCT:
        maturity = "high-growth"
    elif stock_growth < _MATURE_PCT:
        maturity = "mature"
    else:
        maturity = "transitional"

    return SectorBenchmark(
        ticker=ctx.ticker,
        sector=sector,
        industry=industry,
        peers=peers,
        stock_metrics=stock_metrics,
        sector_metrics=sector_metrics,
        revenue_growth_relative=revenue_growth_relative,
        margin_relative=margin_relative,
        earnings_quality_relative=earnings_quality_relative,
        maturity=maturity,
        positioning=positioning,
    )
