"""(f) Analyst Sentiment: consensus ratings, target price, recent changes."""
from data_sources.base import AgentContext
from models import AnalystSentiment


def run(ctx: AgentContext) -> AnalystSentiment:
    sentiment = ctx.sentiment_source.get_analyst_data(ctx.ticker)
    if sentiment.consensus_rating is None and sentiment.mean_target is None:
        ctx.warn(f"Analyst sentiment data unavailable for {ctx.ticker}")
    return sentiment
