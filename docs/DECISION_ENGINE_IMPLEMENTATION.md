# Decision Engine - Implementation Guide

This guide explains how the Buy/Hold/Sell decision engine works and how to extend or customize it.

## Quick Start

### Basic Usage

```python
from pipeline.orchestrator import StockResearchAgent
from llm.qwen_client import QwenLLMClient
from data_sources.edgar import EdgarFilingSource
from data_sources.yfinance_source import YFinanceSource
from llm.client import AnthropicLLMClient

# Initialize clients
qwen_client = QwenLLMClient()
llm_client = AnthropicLLMClient()

# Initialize agent
agent = StockResearchAgent(
    filing_source=EdgarFilingSource(),
    fundamentals_source=YFinanceSource(),
    sector_source=YFinanceSource(),
    sentiment_source=YFinanceSource(),
    transcript_source=YFinanceSource(),
    llm_client=llm_client,
    qwen_client=qwen_client,
)

# Run analysis
report = agent.run("AAPL", 2024)

print(f"Recommendation: {report.recommendation.action}")
print(f"Confidence: {report.recommendation.confidence:.1%}")
print(f"Key Drivers: {report.recommendation.key_drivers}")
```

### Direct Decision Engine Usage

```python
from pipeline.decision_engine import generate_recommendation_with_qwen
from models import CompositeSignal

# Create a composite signal from subagent outputs
composite = CompositeSignal(
    component_scores={
        "risk": 70,
        "risk_trend": 75,
        "earnings_momentum": 80,
        "sector_positioning": 75,
        "valuation": 70,
        "analyst_sentiment": 80,
    },
    weighted_score=75.5,
    confidence=0.85,
)

# Generate recommendation
rec = generate_recommendation_with_qwen(
    ticker="AAPL",
    fiscal_year=2024,
    composite=composite,
)

print(f"Action: {rec.action}")              # "buy"
print(f"Confidence: {rec.confidence:.1%}")  # "85%"
print(f"Drivers: {rec.key_drivers}")
```

## Signal Composition

The decision engine combines six signals, each scoring 0-100:

### 1. Risk Profile (15% weight)
**Source**: 10-K filing analysis
**Calculation**: `50 + ((5 - overall_severity) / 4) * 50`

- **0-20**: Severe risks (bankruptcy, major litigation)
- **20-40**: Significant risks (regulatory, operational)
- **40-60**: Moderate risks (competitive, market-related)
- **60-80**: Low risks (some concerning factors)
- **80-100**: Minimal risk profile

**Code in `hooks.py:_risk_component()`**

### 2. Risk Trend (10% weight)
**Source**: 10-Q quarterly delta analysis vs 10-K baseline
**Calculation**: `50 + (avg_trend) * 50` where trend ∈ {-1: deteriorating, 0: stable, 1: improving}

- **0-30**: Risk deteriorating
- **30-70**: Risk stable
- **70-100**: Risk improving

**Code in `hooks.py:_risk_trend_component()`**

### 3. Earnings Momentum (25% weight) - HIGHEST
**Source**: Annual and quarterly earnings trajectory
**Calculation**: `50 + momentum_val * 30 + (quality_score - 0.5) * 40`

- **momentum_val**: up (+1), stable (0), down (-1)
- **quality_score**: 0.0-1.0 (penalized for cost-cutting)

**Range**: 0-100, but typically 20-80
- **0-30**: Declining earnings, poor quality
- **30-60**: Flat earnings or mixed quality
- **60-80**: Growing earnings, good quality
- **80-100**: Strong growth, excellent quality

**Quality penalties**:
- Operating margin expanding while revenue flat/declining = cost-cutting = lower quality
- Persistent pattern across multiple quarters drops quality_score to ≤ 0.3

**Code in `hooks.py:_earnings_component()`**

### 4. Sector Positioning (20% weight)
**Source**: Comparative analysis vs sector peers
**Calculation**: `50 + positioning_val * 30` where positioning ∈ {-1, 0, 1}

- **-1 (underperformer)**: Score 20
- **0 (in-line)**: Score 50
- **1 (outperformer)**: Score 80

**Validation loop**: Outperformers must show consistent performance across 2+ quarters to confirm (vs. single-quarter fluke)

**Code in `hooks.py:_sector_component()` and `loops.py:sector_benchmark_loop()`**

### 5. Valuation (20% weight)
**Source**: Fundamental multiples and cash flow metrics
**Calculation**: 
```
score = 50.0
score -= (pe_trailing - 20) * 1.5      # Rich P/E penalized
score += fcf_yield * 2                 # Free cash flow rewarded
score -= max(0, debt_to_fcf - 3) * 3   # High debt penalized
```

**Typical ranges**:
- **0-30**: Expensive multiples, high debt
- **30-60**: Fair valuation, moderate debt
- **60-90**: Cheap multiples, strong cash flow
- **90-100**: Deep value (rare, requires strong fundamental support)

**Code in `hooks.py:_valuation_component()`**

### 6. Analyst Sentiment (10% weight)
**Source**: Consensus rating from 50+ equity research analysts
**Calculation**: Map consensus to score

| Rating | Score |
|--------|-------|
| Strong Buy | 90 |
| Buy / Overweight / Outperform | 75 |
| Hold / Neutral | 50 |
| Underperform / Underweight | 30 |
| Sell / Strong Sell | 10-15 |

**Code in `hooks.py:_sentiment_component()`**

## Weighted Score Calculation

```python
# From hooks.py:aggregate_signals()
weighted_score = sum(
    component_scores[k] * SIGNAL_WEIGHTS[k]
    for k in SIGNAL_WEIGHTS
)

# Example: All signals at 60
# = 60 * 0.25 + 60 * 0.20 + 60 * 0.20 + 60 * 0.15 + 60 * 0.10 + 60 * 0.10
# = 60.0 (perfectly neutral)
```

## Confidence Scoring

From `hooks.py:aggregate_signals()`:

```python
completeness = 1 - (missing_signals / 6)
spread = stddev(all_scores)            # how spread out are the scores?
agreement = max(0.0, 1 - spread / 50)  # 0-1, higher = more agreement

confidence = min(1.0, 0.3 + 0.4 * completeness + 0.3 * agreement)
```

**Examples**:
- All signals present, high agreement: 0.3 + 0.4 + 0.3 = 1.0 (100%)
- 5/6 signals, moderate agreement: 0.3 + 0.33 + 0.25 = 0.88 (88%)
- 4/6 signals, low agreement: 0.3 + 0.27 + 0.1 = 0.67 (67%)

## Decision Engine Workflow

### Step 1: Signal Aggregation
```
hooks.aggregate_signals(
    risk, risk_deltas, earnings, sector, valuation, sentiment
) → CompositeSignal
```

### Step 2: Confidence Loop (optional)
```python
if confidence < 0.55:
    # Pull recent news/commentary
    # Add sentiment from news as additional signal
    # Blend 10% news sentiment into composite
    confidence += 0.1
```

### Step 3: Qwen Decision Engine
```python
decision_engine.generate_recommendation_with_qwen(
    ticker, fiscal_year, composite, qwen_client
)
```

**Inside decision_engine**:
1. Call `qwen_client.generate_recommendation()`
2. LLM sends formatted signal analysis to Qwen
3. Qwen returns: `{action, conviction, rationale, key_driver, risk_assessment}`
4. Validate action is in {buy, accumulate, hold, downgrade}
5. Map conviction (high/medium/low) → confidence (0.85/0.65/0.45)
6. Blend with signal confidence: `(llm_conf + signal_conf) / 2`
7. Build key_drivers array from LLM output

### Step 4: Fallback if Needed
```python
if LLM_FAILS:
    return _threshold_based_recommendation(composite)
```

## Customizing Thresholds

To adjust buy/hold/sell cutoffs:

**config.py**:
```python
DECISION_THRESHOLDS = {
    "buy": 75,        # Change for more/less aggressive buying
    "accumulate": 60, # Intermediate tier
    "hold": 40,       # Neutral threshold
    # < 40 → downgrade
}
```

**Effect on typical cases**:
- Increase `buy` to 80 → fewer buy ratings, higher bar
- Decrease `hold` to 35 → more aggressive selling
- Add new tier for "strong_buy" at 85

## Customizing Signal Weights

**config.py**:
```python
SIGNAL_WEIGHTS = {
    "risk": 0.15,              # Must sum to 1.0
    "risk_trend": 0.10,
    "earnings_momentum": 0.25, # Currently highest weight
    "sector_positioning": 0.20,
    "valuation": 0.20,
    "analyst_sentiment": 0.10,
}

# Example: Growth-focused vs. Value-focused
# Growth: earnings 35%, sector 20%, valuation 10%, others 35%
# Value: valuation 35%, earnings 15%, sector 25%, others 25%
```

## Customizing Qwen Prompts

The system and user prompts are in `pipeline/decision_engine.py:generate_recommendation_with_qwen()`:

**System prompt** defines:
- Financial analyst persona
- Signal weights and thresholds
- Expected JSON structure
- Instructions for no prose

**User prompt** provides:
- Composite score
- Confidence
- Component scores with labels

**To customize**:
1. Edit the prompt strings in decision_engine.py
2. Ensure JSON structure matches what's expected
3. Re-test with `test_decision_engine.py`

Example customization - add risk tolerance:
```python
system_prompt = f"""You are an equity research analyst focusing on {risk_profile} risk tolerance.
Risk Profile: {risk_profile}
...
"""
```

## Performance Metrics

### Signal Reliability

Track how often each signal aligns with outcome:

```python
def evaluate_signal(actual_return, recommendation):
    if recommendation.action == "buy" and actual_return > 10%:
        return "correct"
    # ... etc
```

### Confidence Calibration

Confidence should predict accuracy:
- High confidence (>80%) recs → >75% accuracy
- Medium confidence (60-80%) → 60-70% accuracy
- Low confidence (<60%) → 50-55% accuracy

## Debugging

### Print signal breakdown
```python
composite = hooks.aggregate_signals(...)
for name, score in composite.component_scores.items():
    print(f"{name:20s}: {score:6.1f}/100")
print(f"Weighted score: {composite.weighted_score:.1f}/100")
print(f"Confidence: {composite.confidence:.1%}")
```

### Trace decision logic
```python
# In decision_engine.py, uncomment logging
logger.info(f"LLM recommendation: {llm_result}")
logger.info(f"Blended confidence: {blended_confidence}")
logger.info(f"Final action: {action}")
```

### Test with known signals
```python
# Use test_decision_engine.py scenarios
# Modify component scores to stress-test thresholds
```

## Integration with Production

### API Endpoint Example
```python
from flask import Flask, jsonify

app = Flask(__name__)

@app.route("/analyze/<ticker>/<int:year>", methods=["GET"])
def analyze(ticker, year):
    agent = StockResearchAgent(...)
    report = agent.run(ticker, year)
    return jsonify({
        "ticker": report.ticker,
        "year": report.fiscal_year,
        "recommendation": report.recommendation.action,
        "confidence": report.recommendation.confidence,
        "score": report.composite.weighted_score,
        "components": report.composite.component_scores,
        "drivers": report.recommendation.key_drivers,
        "warnings": report.warnings,
    })
```

### Batch Analysis
```python
tickers = ["AAPL", "MSFT", "GOOGL", "AMZN"]
results = []
for ticker in tickers:
    report = agent.run(ticker, 2024)
    results.append({
        "ticker": report.ticker,
        "action": report.recommendation.action,
        "confidence": report.recommendation.confidence,
    })
```

---

For more details, see DECISION_ENGINE.md and the inline code comments.
