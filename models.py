"""Shared dataclasses passed between subagents, hooks, and loops."""
from dataclasses import dataclass, field
from typing import Literal, Optional


@dataclass
class RiskFactor:
    category: str
    description: str
    severity: int  # 1 (minor) - 5 (severe)


@dataclass
class RiskProfile10K:
    ticker: str
    fiscal_year: int
    risk_factors: list[RiskFactor] = field(default_factory=list)
    category_scores: dict[str, float] = field(default_factory=dict)
    overall_severity: float = 0.0
    source_note: str = ""


@dataclass
class RiskDelta:
    category: str
    baseline_score: float
    quarter_score: float
    delta: float
    direction: Literal["improving", "stable", "deteriorating"]


@dataclass
class RiskDeltaReport:
    ticker: str
    quarter: str
    deltas: list[RiskDelta] = field(default_factory=list)
    trend: Literal["improving", "stable", "deteriorating"] = "stable"
    source_note: str = ""


@dataclass
class EarningsMetrics:
    period_label: str
    revenue: Optional[float] = None
    gross_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    net_margin: Optional[float] = None
    eps: Optional[float] = None


@dataclass
class EarningsTrajectory:
    ticker: str
    fiscal_year: int
    annual: Optional[EarningsMetrics] = None
    quarters: list[EarningsMetrics] = field(default_factory=list)
    yoy_deltas: dict[str, float] = field(default_factory=dict)
    qoq_deltas: list[dict[str, float]] = field(default_factory=list)
    momentum: Literal["up", "stable", "down"] = "stable"
    margin_health: Literal["expanding", "stable", "contracting"] = "stable"
    quality_score: float = 0.5
    quality_flags: list[str] = field(default_factory=list)


@dataclass
class SectorBenchmark:
    ticker: str
    sector: str
    industry: str
    peers: list[str] = field(default_factory=list)
    stock_metrics: dict[str, float] = field(default_factory=dict)
    sector_metrics: dict[str, float] = field(default_factory=dict)
    revenue_growth_relative: Optional[float] = None
    margin_relative: Optional[float] = None
    earnings_quality_relative: Optional[float] = None
    maturity: Literal["high-growth", "mature", "transitional"] = "mature"
    positioning: Literal["outperformer", "underperformer", "in-line"] = "in-line"
    flags: list[str] = field(default_factory=list)


@dataclass
class ValuationProfile:
    ticker: str
    market_cap: Optional[float] = None
    pe_trailing: Optional[float] = None
    pe_forward: Optional[float] = None
    ev_ebitda: Optional[float] = None
    total_debt: Optional[float] = None
    free_cash_flow: Optional[float] = None
    debt_to_fcf: Optional[float] = None
    fcf_yield: Optional[float] = None


@dataclass
class AnalystSentiment:
    ticker: str
    consensus_rating: Optional[str] = None
    mean_target: Optional[float] = None
    current_price: Optional[float] = None
    num_analysts: Optional[int] = None
    recent_changes: list[str] = field(default_factory=list)


@dataclass
class CompositeSignal:
    component_scores: dict[str, float] = field(default_factory=dict)  # each 0-100
    weighted_score: float = 0.0  # 0-100
    confidence: float = 0.5  # 0-1


@dataclass
class FinalRecommendation:
    action: Literal["buy", "accumulate", "hold", "downgrade"] = "hold"
    confidence: float = 0.5
    key_drivers: list[str] = field(default_factory=list)


@dataclass
class StockResearchReport:
    ticker: str
    fiscal_year: int
    risk_profile: RiskProfile10K
    risk_deltas: list[RiskDeltaReport]
    earnings: EarningsTrajectory
    sector: SectorBenchmark
    valuation: ValuationProfile
    sentiment: AnalystSentiment
    composite: CompositeSignal
    recommendation: FinalRecommendation
    warnings: list[str] = field(default_factory=list)
