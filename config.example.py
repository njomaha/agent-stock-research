"""Configuration template - copy to config.py and fill in your API keys.

This file shows the expected configuration structure.
Never commit actual API keys to the repository.
"""
import os

# --- LLM Models ---
# Primary: Alibaba Cloud DashScope - Qwen models (used for decision engine and analysis)
QWEN_MODEL = os.environ.get("STOCK_AGENT_MODEL", "qwen-turbo")
DASHSCOPE_API_KEY = os.environ.get("DASHSCOPE_API_KEY")  # Required: Set via environment variable
DASHSCOPE_BASE_URL = os.environ.get(
    "DASHSCOPE_BASE_URL",
    "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
)

# Secondary: Anthropic Claude (used for risk extraction and legacy compatibility)
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")

# --- SEC EDGAR ---
# SEC requires a descriptive User-Agent with contact info on every request.
# Set SEC_EDGAR_USER_AGENT="Your Name your@email.com" in the environment.
SEC_EDGAR_USER_AGENT = os.environ.get(
    "SEC_EDGAR_USER_AGENT", "Stock Research Agent research@example.com"
)

# --- Risk taxonomy shared by 10-K and 10-Q risk subagents ---
RISK_CATEGORIES = [
    "Legal & Regulatory",
    "Market & Macroeconomic",
    "Operational",
    "Financial & Liquidity",
    "Competitive",
    "Technology & Cybersecurity",
    "Human Capital",
]

# --- Composite signal weights (must sum to 1.0) ---
SIGNAL_WEIGHTS = {
    "risk": 0.15,
    "risk_trend": 0.10,
    "earnings_momentum": 0.25,
    "sector_positioning": 0.20,
    "valuation": 0.20,
    "analyst_sentiment": 0.10,
}

# --- decision_threshold cutoffs on a 0-100 composite score ---
DECISION_THRESHOLDS = {
    "buy": 75,
    "accumulate": 60,
    "hold": 40,
    # below "hold" cutoff -> downgrade
}

# --- Loop trigger thresholds ---
CONFIDENCE_LOOP_THRESHOLD = 0.55        # confidence_loop fires below this
MARGIN_EXPANSION_FLAT_REVENUE_PCT = 2.0  # revenue growth below this % is "flat" for quality flag
OUTPERFORMER_MARGIN_PCT = 15.0          # stock beats sector by this many pts -> sustainability re-check
