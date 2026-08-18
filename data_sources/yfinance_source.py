"""yfinance-backed FundamentalsSource, SectorSource, SentimentSource, TranscriptSource.

yfinance is a free wrapper around Yahoo Finance endpoints. Coverage of some
fields (sector top-companies, upgrades/downgrades) varies by ticker and can
change with Yahoo's undocumented API, so every accessor here degrades to
None/empty rather than raising.
"""
from typing import Any, Optional

import yfinance as yf

from models import AnalystSentiment

# Small fallback peer basket used only if yfinance's live sector/industry
# lookup fails (undocumented Yahoo endpoint, occasionally flaky).
_FALLBACK_SECTOR_PEERS = {
    "Technology": ["AAPL", "MSFT", "GOOGL", "NVDA", "META"],
    "Healthcare": ["UNH", "JNJ", "LLY", "PFE", "ABBV"],
    "Financial Services": ["JPM", "BAC", "WFC", "GS", "MS"],
    "Consumer Cyclical": ["AMZN", "TSLA", "HD", "MCD", "NKE"],
    "Consumer Defensive": ["WMT", "PG", "KO", "PEP", "COST"],
    "Industrials": ["GE", "HON", "UNP", "CAT", "BA"],
    "Energy": ["XOM", "CVX", "COP", "SLB", "EOG"],
    "Communication Services": ["GOOGL", "META", "NFLX", "DIS", "TMUS"],
    "Utilities": ["NEE", "DUK", "SO", "D", "AEP"],
    "Basic Materials": ["LIN", "SHW", "FCX", "NEM", "APD"],
    "Real Estate": ["PLD", "AMT", "EQIX", "SPG", "O"],
}


def _safe_info(ticker_obj: "yf.Ticker") -> dict[str, Any]:
    try:
        return ticker_obj.info or {}
    except Exception:
        return {}


class YFinanceSource:
    """Implements FundamentalsSource, SectorSource, SentimentSource, TranscriptSource."""

    def __init__(self):
        self._ticker_cache: dict[str, yf.Ticker] = {}

    def _ticker(self, symbol: str) -> "yf.Ticker":
        if symbol not in self._ticker_cache:
            self._ticker_cache[symbol] = yf.Ticker(symbol)
        return self._ticker_cache[symbol]

    # ---- FundamentalsSource --------------------------------------------------
    def get_valuation_inputs(self, ticker: str) -> dict[str, Any]:
        t = self._ticker(ticker)
        info = _safe_info(t)
        result: dict[str, Any] = {
            "market_cap": info.get("marketCap"),
            "pe_trailing": info.get("trailingPE"),
            "pe_forward": info.get("forwardPE"),
            "ev_ebitda": info.get("enterpriseToEbitda"),
            "total_debt": info.get("totalDebt"),
        }
        try:
            cf = t.cashflow
            if cf is not None and not cf.empty:
                latest = cf.iloc[:, 0]
                ocf = latest.get("Operating Cash Flow") or latest.get("Total Cash From Operating Activities")
                capex = latest.get("Capital Expenditure") or latest.get("Capital Expenditures")
                if ocf is not None and capex is not None:
                    result["free_cash_flow"] = float(ocf) + float(capex)  # capex is negative
        except Exception:
            pass
        return result

    # ---- SectorSource ---------------------------------------------------------
    def get_sector_info(self, ticker: str) -> dict[str, Any]:
        t = self._ticker(ticker)
        info = _safe_info(t)
        sector = info.get("sector") or "Unknown"
        industry = info.get("industry") or "Unknown"
        peers: list[str] = []

        sector_key = info.get("sectorKey")
        try:
            if sector_key:
                sector_obj = yf.Sector(sector_key)
                top = sector_obj.top_companies
                if top is not None and not top.empty:
                    peers = [sym for sym in top.index.tolist() if sym.upper() != ticker.upper()][:6]
        except Exception:
            peers = []

        if not peers:
            peers = [p for p in _FALLBACK_SECTOR_PEERS.get(sector, []) if p.upper() != ticker.upper()]

        return {"sector": sector, "industry": industry, "peers": peers}

    def get_sector_averages(self, ticker: str, peers: list[str]) -> dict[str, float]:
        fields = {
            "revenue_growth": "revenueGrowth",
            "gross_margin": "grossMargins",
            "operating_margin": "operatingMargins",
            "net_margin": "profitMargins",
            "earnings_growth": "earningsGrowth",
        }
        sums: dict[str, float] = {k: 0.0 for k in fields}
        counts: dict[str, int] = {k: 0 for k in fields}
        for peer in peers:
            info = _safe_info(self._ticker(peer))
            for out_key, yf_key in fields.items():
                val = info.get(yf_key)
                if isinstance(val, (int, float)):
                    sums[out_key] += val * 100.0
                    counts[out_key] += 1
        return {k: (sums[k] / counts[k]) for k in fields if counts[k] > 0}

    # ---- SentimentSource --------------------------------------------------
    def get_analyst_data(self, ticker: str) -> AnalystSentiment:
        t = self._ticker(ticker)
        info = _safe_info(t)
        recent_changes: list[str] = []
        try:
            ud = t.upgrades_downgrades
            if ud is not None and not ud.empty:
                recent = ud.sort_index(ascending=False).head(5)
                for idx, row in recent.iterrows():
                    date_str = idx.date().isoformat() if hasattr(idx, "date") else str(idx)
                    firm = row.get("Firm", "?")
                    action = row.get("Action", "?")
                    to_grade = row.get("ToGrade", "?")
                    recent_changes.append(f"{date_str}: {firm} {action} -> {to_grade}")
        except Exception:
            pass

        return AnalystSentiment(
            ticker=ticker,
            consensus_rating=info.get("recommendationKey"),
            mean_target=info.get("targetMeanPrice"),
            current_price=info.get("currentPrice") or info.get("regularMarketPrice"),
            num_analysts=info.get("numberOfAnalystOpinions"),
            recent_changes=recent_changes,
        )

    # ---- TranscriptSource (placeholder for a real transcript API) ------------
    def get_recent_commentary(self, ticker: str) -> str:
        t = self._ticker(ticker)
        try:
            news = t.news or []
        except Exception:
            news = []
        headlines = []
        for item in news[:8]:
            content = item.get("content", item)  # yfinance news schema has shifted over versions
            title = content.get("title") if isinstance(content, dict) else None
            if title:
                headlines.append(title)
        return "\n".join(headlines)
