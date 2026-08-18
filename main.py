"""CLI entry point: python main.py TICKER FISCAL_YEAR"""
import argparse
import os
import sys
from pathlib import Path

import config
from data_sources.edgar import EdgarFilingSource
from data_sources.yfinance_source import YFinanceSource
from llm.client import AnthropicLLMClient
from output.formatter import render_console, render_json
from pipeline.orchestrator import StockResearchAgent


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-agent stock research pipeline")
    parser.add_argument("ticker", help="Stock ticker, e.g. AAPL")
    parser.add_argument("fiscal_year", type=int, help="Fiscal year, e.g. 2024")
    parser.add_argument("--json-only", action="store_true", help="Print JSON only, skip console report")
    parser.add_argument("--model", default=None, help=f"Override Anthropic model (default: {config.ANTHROPIC_MODEL})")
    parser.add_argument("--out-dir", default="reports", help="Directory to write the JSON report to")
    args = parser.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY is not set. Risk-factor extraction requires it.", file=sys.stderr)
        return 1

    llm_client = AnthropicLLMClient(model=args.model or config.ANTHROPIC_MODEL)
    yfinance_source = YFinanceSource()

    agent = StockResearchAgent(
        filing_source=EdgarFilingSource(),
        fundamentals_source=yfinance_source,
        sector_source=yfinance_source,
        sentiment_source=yfinance_source,
        transcript_source=yfinance_source,
        llm_client=llm_client,
    )

    report = agent.run(args.ticker.upper(), args.fiscal_year)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{report.ticker}_{report.fiscal_year}.json"
    out_path.write_text(render_json(report), encoding="utf-8")

    if args.json_only:
        print(render_json(report))
    else:
        print(render_console(report))
        print(f"\n(JSON report written to {out_path})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
