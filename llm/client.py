"""Thin Anthropic API wrapper used only for unstructured-text extraction.

Numeric subagents never touch this module -- only risk-factor extraction
(subagents/risk_profile_10k.py, subagents/risk_deltas_10q.py) and the
confidence_loop's commentary summarization call it.
"""
import json
import re

import anthropic

import config


class AnthropicLLMClient:
    """Implements data_sources.base.LLMClient."""

    def __init__(self, model: str = config.ANTHROPIC_MODEL):
        self._client = anthropic.Anthropic()
        self._model = model

    def extract_json(self, system: str, user_prompt: str):
        response = self._client.messages.create(
            model=self._model,
            max_tokens=4096,
            system=system + "\n\nRespond with ONLY valid JSON. No prose, no markdown code fences.",
            messages=[{"role": "user", "content": user_prompt}],
        )
        raw = "".join(block.text for block in response.content if block.type == "text")
        return _parse_json_loose(raw)


def _parse_json_loose(raw: str):
    raw = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)```", raw, re.DOTALL)
    if fence_match:
        raw = fence_match.group(1).strip()
    return json.loads(raw)
