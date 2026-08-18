# Stock Research Agent - Decision Engine

## Overview

The decision engine generates Buy/Hold/Sell investment recommendations for stocks based on quantitative signals analyzed by six specialized subagents. It combines signal aggregation, LLM-based reasoning via Qwen/DashScope, and falls back to deterministic thresholds when the LLM is unavailable.

## Architecture

### Signal Pipeline

```
┌─────────────────────────────────────────┐
│ Six Parallel Subagents                  │
├─────────────────────────────────────────┤
│ • Risk Profile (10-K)                   │
│ • Risk Deltas (10-Q)                    │
│ • Earnings Momentum                     │
│ • Sector Benchmarking                   │
│ • Valuation Analysis                    │
│ • Analyst Sentiment                     │
└──────────────────┬──────────────────────┘
                   │
                   ▼
         ┌─────────────────────┐
         │ Signal Aggregation  │
         │ (hooks.py)          │
         └──────────┬──────────┘
                    │
         ┌──────────▼──────────┐
         │ Confidence Loop     │
         │ (loops.py)          │
         └──────────┬──────────┘
                    │
         ┌──────────▼──────────────────┐
         │ Decision Engine             │
         │ (decision_engine.py)        │
         │ - Qwen LLM Analysis         │
         │ - Threshold Fallback        │
         └──────────┬──────────────────┘
                    │
                    ▼
         ┌─────────────────────────────┐
         │ Final Recommendation        │
         │ (action, confidence, drivers)
         └─────────────────────────────┘
```

## Signal Weights

The decision engine considers six signals with the following weights (sum = 1.0):

| Signal | Weight | Component |
|--------|--------|-----------|
| Earnings Momentum | 25% | Growth trajectory, quality of earnings |
| Sector Positioning | 20% | Relative performance vs. sector |
| Valuation | 20% | P/E ratio, FCF yield, debt ratios |
| Risk Profile | 15% | Baseline risk from 10-K filing |
| Risk Trend | 10% | Risk delta changes from 10-Q filings |
| Analyst Sentiment | 10% | Consensus rating from research community |

**Total weighted score range: 0-100**

## Decision Thresholds

The composite score determines the recommendation:

| Score Range | Action | Typical Conviction |
|-------------|--------|-------------------|
| ≥ 75 | **BUY** | High (upgrade or initiate) |
| 60-74 | **ACCUMULATE** | Medium-High (overweight) |
| 40-59 | **HOLD** | Medium (equal weight) |
| < 40 | **DOWNGRADE** | Low (underweight or reduce) |

Confidence scoring considers:
- **Completeness**: What % of signals were available
- **Agreement**: How much do signals agree (low spread = high agreement)
- **Final confidence**: 30% base + 40% × completeness + 30% × agreement

## Module Architecture

### `llm/qwen_client.py`

**QwenLLMClient** - Interfaces with Alibaba DashScope API to access Qwen models.

```python
client = QwenLLMClient(model="qwen-turbo")
result = client.extract_json(system_prompt, user_prompt)
recommendation = client.generate_recommendation(
    ticker="AAPL",
    fiscal_year=2024,
    composite_signal=signal,
    component_scores=scores
)
```

**Key Features:**
- OpenAI-compatible SDK wrapper for DashScope
- JSON extraction with flexible parsing
- Structured recommendation generation

**Configuration** (from `config.py`):
```python
QWEN_MODEL = "qwen-turbo"  # or "qwen-plus", "qwen-max"
DASHSCOPE_API_KEY = "sk-..."
DASHSCOPE_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
```

### `pipeline/decision_engine.py`

**Main entry point** for recommendation generation.

```python
from pipeline.decision_engine import generate_recommendation_with_qwen
from llm.qwen_client import QwenLLMClient

rec = generate_recommendation_with_qwen(
    ticker="AAPL",
    fiscal_year=2024,
    composite=composite_signal,
    llm_client=qwen_client  # optional, creates default if None
)

print(rec.action)        # "buy", "accumulate", "hold", "downgrade"
print(rec.confidence)    # 0.0-1.0
print(rec.key_drivers)   # ["Earnings momentum: 80/100", ...]
```

**Workflow:**
1. Call `generate_recommendation_with_qwen()` with composite signal
2. LLM client sends signal analysis to Qwen
3. Qwen returns structured recommendation (action, conviction, rationale)
4. Blend LLM confidence with signal confidence
5. Build key drivers from LLM output
6. **On LLM failure**: Gracefully fall back to threshold-based logic

### `pipeline/orchestrator.py`

**StockResearchAgent** orchestrates the full pipeline:

```python
agent = StockResearchAgent(
    filing_source=edgar,
    fundamentals_source=yfinance,
    sector_source=yfinance,
    sentiment_source=yfinance,
    transcript_source=yfinance,
    llm_client=anthropic_client,  # for risk extraction
    qwen_client=qwen_client,       # for decision engine
)

report = agent.run("AAPL", 2024)
```

**Key changes:**
- Added `qwen_client` parameter to constructor
- Uses `decision_engine.generate_recommendation_with_qwen()` instead of `hooks.decision_threshold()`

## Qwen LLM Reasoning

When Qwen is called, it receives:

1. **System prompt** - Financial analyst persona + signal weights + thresholds
2. **User prompt** - Composite score, confidence, and component scores

Qwen returns structured JSON:
```json
{
  "action": "buy",
  "conviction": "high",
  "rationale": "Strong earnings momentum (80/100) combined with sector outperformance (75/100) and reasonable valuation (70/100) support an upgrade.",
  "key_driver": "earnings_momentum",
  "risk_assessment": "Legal regulatory risks are elevated but stable; monitor for near-term headwinds."
}
```

**Qwen's role:**
- Interprets the signals in financial context
- Considers relative weights and industry norms
- Provides narrative reasoning and risk assessment
- Adjusts conviction based on signal agreement

## Fallback Logic

If the Qwen API fails (API error, network issue, invalid key):

1. Log the exception at WARNING level
2. Return `_threshold_based_recommendation(composite)`
3. Use deterministic logic to map score → action
4. Identify key drivers from component_scores
5. Maintain the original confidence score

**Result:** Users always get a recommendation, even if LLM is unavailable.

## Integration Points

### In Orchestrator (`pipeline/orchestrator.py`)

```python
# After confidence_loop, before returning report
recommendation = decision_engine.generate_recommendation_with_qwen(
    ticker=ticker,
    fiscal_year=fiscal_year,
    composite=composite,
    llm_client=self._qwen_client,
)
```

### Data Flow

```
risk_profile_10k ─────────┐
risk_deltas_10q ──────────┤
earnings_trajectory ──────┤
sector_benchmark ─────────┼─► hooks.aggregate_signals() ─► composite
valuation ────────────────┤
analyst_sentiment ────────┘

composite ─► loops.confidence_loop() ─► composite (enriched)

composite + ticker + fiscal_year ─► decision_engine.generate_recommendation_with_qwen()
                                     ├─► llm_client.generate_recommendation()
                                     │   ├─► Qwen analysis → JSON
                                     │   └─► fallback to threshold logic
                                     └─► FinalRecommendation
```

## Configuration Options

**Environment Variables** (optional, defaults in `config.py`):

```bash
# Qwen/DashScope
export STOCK_AGENT_MODEL="qwen-plus"  # default: qwen-turbo
export DASHSCOPE_API_KEY="sk-..."
export DASHSCOPE_BASE_URL="https://dashscope-intl.aliyuncs.com/compatible-mode/v1"

# Anthropic (for risk extraction)
export ANTHROPIC_API_KEY="sk-ant-..."
export ANTHROPIC_MODEL="claude-3-5-sonnet-20241022"

# SEC Edgar
export SEC_EDGAR_USER_AGENT="Your Name your@email.com"
```

**Decision Thresholds** (in `config.py`):

```python
DECISION_THRESHOLDS = {
    "buy": 75,           # score >= 75 → BUY
    "accumulate": 60,    # score >= 60 → ACCUMULATE
    "hold": 40,          # score >= 40 → HOLD
    # score < 40 → DOWNGRADE
}
```

## Testing

Run the decision engine test suite:

```bash
python test_decision_engine.py
```

**Test Coverage:**
- ✅ Threshold-based recommendations (buy, hold, downgrade)
- ✅ Qwen client initialization
- ✅ Recommendation generation with fallback
- ✅ JSON parsing from LLM response
- ✅ Confidence blending

## Key Drivers Identification

The recommendation includes top 3 "key drivers" - the signals most deviating from neutral (50/100):

**Example output:**
```python
rec.key_drivers = [
    "Earnings momentum: 80/100",        # 30 pts above neutral
    "Analyst sentiment: 80/100",        # 30 pts above neutral  
    "Risk trend: 75/100",               # 25 pts above neutral
]
```

When LLM is used, key drivers include:
1. LLM-identified most influential signal
2. Rationale excerpt from LLM
3. Risk assessment excerpt from LLM

## Error Handling

| Error | Behavior |
|-------|----------|
| Qwen API unavailable | Log exception, use threshold fallback |
| Invalid JSON from Qwen | Log and catch, use fallback |
| Network timeout | Fail gracefully, use fallback |
| Bad signal input | Default to score 50 for that component |

**Result:** Robust recommendations always delivered.

## Future Enhancements

Potential improvements to the decision engine:

1. **Multi-analyst consensus** - Average recommendations from multiple Qwen model sizes
2. **Temporal weighting** - Give more weight to recent signals
3. **Scenario analysis** - Generate bull/bear case scenarios via Qwen
4. **Peer comparison** - Include peer recommendation distributions
5. **Industry-specific thresholds** - Adjust decision thresholds by sector
6. **Confidence triggers** - Require higher confidence for strong recommendations
7. **Conviction tracking** - Monitor if LLM and threshold logic align

## Troubleshooting

### "Connection error" / 403 Forbidden
- **Cause**: Invalid DashScope API key or insufficient API quota
- **Fix**: Verify DASHSCOPE_API_KEY in environment or config.py
- **Fallback**: Will use threshold-based recommendations

### "Invalid action from Qwen"
- **Cause**: Qwen returned action not in [buy, accumulate, hold, downgrade]
- **Fix**: Check Qwen system prompt constraints
- **Fallback**: Uses threshold-based logic

### Low confidence scores
- **Cause**: Missing signals or high disagreement between signals
- **Fix**: Ensure all six subagents are returning data
- **Confidence loop**: Pulls additional news/commentary if confidence < 0.55

---

For questions or issues, see the main README or CLAUDE.md.
