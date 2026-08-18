"""Abstract interfaces for every external dependency the pipeline uses.

Subagents type-hint against these Protocols only -- never against a concrete
provider class (edgar.py / yfinance_source.py). Swapping a data source means
writing a new class that satisfies the relevant Protocol and passing it into
AgentContext; no subagent code changes.
"""
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

from models import AnalystSentiment


class FilingSource(Protocol):
    """SEC filing text + structured XBRL numeric facts."""

    def get_10k_risk_text(self, ticker: str, fiscal_year: int) -> str:
        """Return the Item 1A 'Risk Factors' section text of the 10-K, or '' if unavailable."""
        ...

    def get_10q_risk_text(self, ticker: str, fiscal_year: int, quarter: str) -> str:
        """Return the Part II Item 1A risk factors text of the given 10-Q ('Q1'/'Q2'/'Q3')."""
        ...

    def get_company_facts(self, ticker: str) -> dict[str, Any]:
        """Return the raw SEC XBRL companyfacts JSON for the ticker."""
        ...


class FundamentalsSource(Protocol):
    """Prices, valuation multiples, balance sheet / cash flow data."""

    def get_valuation_inputs(self, ticker: str) -> dict[str, Any]:
        ...


class SectorSource(Protocol):
    """Sector/industry classification, peer basket, peer-averaged metrics."""

    def get_sector_info(self, ticker: str) -> dict[str, Any]:
        """Return {'sector':..., 'industry':..., 'peers': [tickers]}."""
        ...

    def get_sector_averages(self, ticker: str, peers: list[str]) -> dict[str, float]:
        ...


class SentimentSource(Protocol):
    def get_analyst_data(self, ticker: str) -> AnalystSentiment:
        ...


class TranscriptSource(Protocol):
    def get_recent_commentary(self, ticker: str) -> str:
        """Best-effort recent qualitative commentary (news headlines, transcript excerpt, etc.)."""
        ...


class LLMClient(Protocol):
    def extract_json(self, system: str, user_prompt: str) -> Any:
        ...


@dataclass
class AgentContext:
    ticker: str
    fiscal_year: int
    filing_source: FilingSource
    fundamentals_source: FundamentalsSource
    sector_source: SectorSource
    sentiment_source: SentimentSource
    transcript_source: TranscriptSource
    llm_client: LLMClient
    cache: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def warn(self, message: str) -> None:
        self.warnings.append(message)
