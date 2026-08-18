"""Wires the six subagents together with hooks and loops into one report.

StockResearchAgent.run() is the "main agent" from the spec: it takes a ticker
+ fiscal year, drives every subagent, and returns one StockResearchReport.
Each stage is wrapped so a single data-source hiccup degrades gracefully
(default dataclass + a warning) instead of aborting the whole run.
"""
import logging

from data_sources.base import AgentContext, FilingSource, FundamentalsSource, SectorSource, SentimentSource, TranscriptSource, LLMClient
from llm.qwen_client import QwenLLMClient
from models import (
    AnalystSentiment,
    EarningsTrajectory,
    RiskProfile10K,
    SectorBenchmark,
    StockResearchReport,
    ValuationProfile,
)
from pipeline import hooks, loops, decision_engine
from subagents import (
    analyst_sentiment,
    earnings_margin_trajectory,
    fundamentals_valuation,
    risk_deltas_10q,
    risk_profile_10k,
    sector_benchmarking,
)

logger = logging.getLogger(__name__)


class StockResearchAgent:
    def __init__(
        self,
        filing_source: FilingSource,
        fundamentals_source: FundamentalsSource,
        sector_source: SectorSource,
        sentiment_source: SentimentSource,
        transcript_source: TranscriptSource,
        llm_client: LLMClient,
        qwen_client: QwenLLMClient = None,
    ):
        self._filing_source = filing_source
        self._fundamentals_source = fundamentals_source
        self._sector_source = sector_source
        self._sentiment_source = sentiment_source
        self._transcript_source = transcript_source
        self._llm_client = llm_client
        self._qwen_client = qwen_client or QwenLLMClient()

    def _stage(self, ctx: AgentContext, label: str, fn, default):
        try:
            return fn()
        except Exception as exc:
            logger.exception("Stage failed: %s", label)
            ctx.warn(f"{label} failed: {exc}")
            return default

    def run(self, ticker: str, fiscal_year: int) -> StockResearchReport:
        ctx = AgentContext(
            ticker=ticker,
            fiscal_year=fiscal_year,
            filing_source=self._filing_source,
            fundamentals_source=self._fundamentals_source,
            sector_source=self._sector_source,
            sentiment_source=self._sentiment_source,
            transcript_source=self._transcript_source,
            llm_client=self._llm_client,
        )

        # (a) 10-K risk profile
        risk_profile = self._stage(
            ctx, "risk_profile_10k", lambda: risk_profile_10k.run(ctx),
            RiskProfile10K(ticker=ticker, fiscal_year=fiscal_year),
        )

        # (b) 10-Q risk deltas vs. (a) baseline
        risk_deltas = self._stage(
            ctx, "risk_deltas_10q", lambda: risk_deltas_10q.run(ctx, risk_profile), [],
        )

        # (c) earnings & margin trajectory -> post hooks -> earnings_quality_loop
        earnings = self._stage(
            ctx, "earnings_margin_trajectory", lambda: earnings_margin_trajectory.run(ctx),
            EarningsTrajectory(ticker=ticker, fiscal_year=fiscal_year),
        )
        earnings = hooks.post_extract_earnings_10k(earnings)
        earnings = hooks.post_extract_earnings_10q(earnings)
        earnings = loops.earnings_quality_loop(earnings)

        # (d) sector benchmarking -> post hook -> sector/maturity loops (need (c))
        sector = self._stage(
            ctx, "sector_benchmarking", lambda: sector_benchmarking.run(ctx),
            SectorBenchmark(ticker=ticker, sector="Unknown", industry="Unknown"),
        )
        sector = hooks.post_sector_benchmark(sector)
        sector = loops.sector_benchmark_loop(sector, earnings)
        sector = loops.maturity_mismatch_loop(sector, earnings)

        # (e) fundamentals & valuation, (f) analyst sentiment -- independent
        valuation = self._stage(
            ctx, "fundamentals_valuation", lambda: fundamentals_valuation.run(ctx),
            ValuationProfile(ticker=ticker),
        )
        sentiment = self._stage(
            ctx, "analyst_sentiment", lambda: analyst_sentiment.run(ctx),
            AnalystSentiment(ticker=ticker),
        )

        # aggregate_signals -> confidence_loop -> qwen decision engine
        composite = hooks.aggregate_signals(risk_profile, risk_deltas, earnings, sector, valuation, sentiment)
        composite, confidence_note = loops.confidence_loop(composite, ctx)
        if confidence_note:
            ctx.warnings.append(confidence_note)
        recommendation = decision_engine.generate_recommendation_with_qwen(
            ticker=ticker,
            fiscal_year=fiscal_year,
            composite=composite,
            llm_client=self._qwen_client,
        )

        return StockResearchReport(
            ticker=ticker,
            fiscal_year=fiscal_year,
            risk_profile=risk_profile,
            risk_deltas=risk_deltas,
            earnings=earnings,
            sector=sector,
            valuation=valuation,
            sentiment=sentiment,
            composite=composite,
            recommendation=recommendation,
            warnings=ctx.warnings,
        )
