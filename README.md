# Stock Research Agent

A composable, multi-agent stock research pipeline. Given a ticker and fiscal
year, six independent subagents assess risk, earnings quality, sector
positioning, valuation, and analyst sentiment; hooks post-process each
result for anomalies; loops re-check signals that look inconsistent or
low-conviction; everything rolls up into one weighted recommendation.

## Setup

```
pip install -r requirements.txt
```

Environment variables:

- `ANTHROPIC_API_KEY` — required. Used only for extracting/categorizing
  unstructured 10-K/10-Q risk-factor text and summarizing news sentiment for
  the confidence loop. All numeric analysis (margins, deltas, multiples,
  benchmarking, weighting, thresholds) is deterministic Python — no LLM in
  that path.
- `SEC_EDGAR_USER_AGENT` — recommended. SEC requires a descriptive
  User-Agent with contact info on every request, e.g.
  `"Your Name your@email.com"`. Falls back to a placeholder if unset.
- `STOCK_AGENT_MODEL` — optional, overrides the default Claude model.

## Usage

```
python main.py AAPL 2024
python main.py TSLA 2023 --json-only
```

Console output covers: risk trajectory (by category + net trend), earnings
momentum (revenue/margin/EPS trends + quality flags), sector positioning
(outperformer/underperformer, growth/mature), and a final
buy/accumulate/hold/downgrade recommendation with confidence and key
drivers. A JSON report is always written to `reports/<TICKER>_<YEAR>.json`.

## Architecture

```
main.py                CLI entry point
config.py               weights, thresholds, model name, SEC identity
models.py                shared dataclasses used by every layer
data_sources/            pluggable data providers (Protocols in base.py)
  edgar.py                SEC EDGAR: filing text + XBRL companyfacts
  yfinance_source.py       yfinance: prices, fundamentals, sector peers, analyst data
  xbrl_utils.py             XBRL fact-picking helpers (duration filtering etc.)
  text_utils.py             HTML->text, Item 1A section extraction
llm/client.py             thin Anthropic wrapper (extract_json), used only
                            by the two risk subagents + confidence_loop
subagents/                one run(ctx, ...) function per subagent (a-f)
pipeline/
  hooks.py                 post_extract_earnings_10k/10q, post_sector_benchmark,
                            aggregate_signals, decision_threshold
  loops.py                  earnings_quality_loop, sector_benchmark_loop,
                             maturity_mismatch_loop, confidence_loop
  orchestrator.py            StockResearchAgent: wires it all together
output/formatter.py       console + JSON rendering
```

### Swapping a data source

Every subagent depends only on the Protocols in `data_sources/base.py`
(`FilingSource`, `FundamentalsSource`, `SectorSource`, `SentimentSource`,
`TranscriptSource`), injected via `AgentContext`. To swap one out, write a
class satisfying the relevant Protocol and pass an instance of it into
`StockResearchAgent(...)` in `main.py` — no subagent code changes.

### Notes on data quality

- `TranscriptSource` currently uses `yfinance`'s recent news headlines as a
  free stand-in for a real earnings-call-transcript API — swap in a real one
  by implementing `get_recent_commentary` against it.
- `SectorSource.get_sector_averages` peer-fetches from Yahoo Finance's
  undocumented sector/industry endpoints, with a small curated peer list per
  GICS-style sector as a fallback if that call fails.
- XBRL fact extraction filters by reporting-period duration (quarter vs.
  year-to-date) to avoid picking up cumulative figures, but tag names vary
  by filer — `xbrl_utils.py` tries a short list of common alternate tags per
  metric and returns `None` (surfaced as a warning, not a crash) if none match.
