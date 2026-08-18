"""Qwen/DashScope LLM client for decision engine and analysis."""
import json
import re

from openai import OpenAI

import config


class QwenLLMClient:
    """Implements decision engine calls using Qwen via DashScope API."""

    def __init__(self, model: str = None):
        self._client = OpenAI(
            api_key=config.DASHSCOPE_API_KEY,
            base_url=config.DASHSCOPE_BASE_URL,
        )
        self._model = model or config.QWEN_MODEL

    def extract_json(self, system: str, user_prompt: str):
        """Extract structured JSON from LLM response."""
        response = self._client.chat.completions.create(
            model=self._model,
            max_tokens=4096,
            messages=[
                {"role": "system", "content": system + "\n\nRespond with ONLY valid JSON. No prose, no markdown code fences."},
                {"role": "user", "content": user_prompt},
            ],
        )
        raw = response.choices[0].message.content
        return _parse_json_loose(raw)

    def generate_recommendation(
        self,
        ticker: str,
        fiscal_year: int,
        composite_signal,
        component_scores,
    ) -> dict:
        """Generate a Buy/Hold/Sell recommendation using the composite signal."""
        system_prompt = f"""You are an expert equity research analyst at a major investment bank.
You are making a Buy/Hold/Sell recommendation for {ticker} (fiscal year {fiscal_year}) based on quantitative signals.

Consider the following signal weights (which reflect the importance of each factor):
- Risk profile: 15%
- Risk trend: 10%
- Earnings momentum: 25%
- Sector positioning: 20%
- Valuation: 20%
- Analyst sentiment: 10%

Decision thresholds (composite score 0-100):
- Buy: >= 75
- Accumulate: >= 60
- Hold: >= 40
- Downgrade: < 40

Respond with ONLY valid JSON (no markdown, no prose) with these exact fields:
{{
  "action": "buy|accumulate|hold|downgrade",
  "conviction": "high|medium|low",
  "rationale": "2-3 sentence explanation",
  "key_driver": "name of most influential signal",
  "risk_assessment": "1 sentence on key risks"
}}"""

        # Format component scores for analysis
        scores_text = "\n".join(
            f"- {name}: {score:.1f}/100"
            for name, score in component_scores.items()
        )

        user_prompt = f"""Composite Signal Analysis for {ticker} (FY{fiscal_year}):

Weighted Score: {composite_signal.weighted_score:.1f}/100
Confidence: {composite_signal.confidence:.1%}

Component Scores:
{scores_text}

Based on the signal weights and thresholds, provide your recommendation."""

        return self.extract_json(system_prompt, user_prompt)


def _parse_json_loose(raw: str):
    """Parse JSON from response, handling various formatting."""
    raw = raw.strip()
    # Try to extract JSON from code fences
    fence_match = re.search(r"```(?:json)?\s*(.*?)```", raw, re.DOTALL)
    if fence_match:
        raw = fence_match.group(1).strip()
    # Try to find JSON object or array
    if not raw.startswith(("{", "[")):
        # Look for first { or [
        start = max(raw.find("{"), raw.find("["))
        if start != -1:
            raw = raw[start:]
    return json.loads(raw)
