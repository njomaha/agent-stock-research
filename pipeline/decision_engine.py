"""Decision engine for generating Buy/Hold/Sell recommendations using Qwen.

This module combines quantitative signal analysis with LLM-based reasoning
to generate investment recommendations with conviction levels and risk assessment.
"""
import logging

import config
from llm.qwen_client import QwenLLMClient
from models import CompositeSignal, FinalRecommendation

logger = logging.getLogger(__name__)

# Fallback mapping if LLM call fails
_FALLBACK_ACTION_MAP = {
    "buy": "buy",
    "accumulate": "accumulate",
    "hold": "hold",
    "downgrade": "downgrade",
}


def generate_recommendation_with_qwen(
    ticker: str,
    fiscal_year: int,
    composite: CompositeSignal,
    llm_client: QwenLLMClient = None,
) -> FinalRecommendation:
    """Generate a recommendation using Qwen LLM analysis of the composite signal.

    Falls back to threshold-based logic if LLM call fails.

    Args:
        ticker: Stock ticker
        fiscal_year: Fiscal year for the analysis
        composite: CompositeSignal with weighted_score and component_scores
        llm_client: QwenLLMClient instance (creates one if not provided)

    Returns:
        FinalRecommendation with action, confidence, and key drivers
    """
    if llm_client is None:
        llm_client = QwenLLMClient()

    try:
        llm_result = llm_client.generate_recommendation(
            ticker=ticker,
            fiscal_year=fiscal_year,
            composite_signal=composite,
            component_scores=composite.component_scores,
        )

        # Extract LLM output
        action = llm_result.get("action", "hold").lower()
        conviction = llm_result.get("conviction", "medium").lower()
        rationale = llm_result.get("rationale", "No rationale provided")
        key_driver = llm_result.get("key_driver", "Multiple factors")
        risk_note = llm_result.get("risk_assessment", "")

        # Validate action
        if action not in _FALLBACK_ACTION_MAP:
            logger.warning(f"Invalid action '{action}' from Qwen, falling back to threshold")
            return _threshold_based_recommendation(composite)

        # Confidence mapping
        confidence_map = {"high": 0.85, "medium": 0.65, "low": 0.45}
        confidence = confidence_map.get(conviction, 0.65)

        # Blend LLM confidence with signal confidence
        blended_confidence = min(1.0, (confidence + composite.confidence) / 2)

        # Build key drivers from LLM output
        key_drivers = [
            f"{key_driver}: {composite.component_scores.get(key_driver, 0):.0f}/100",
            f"Rationale: {rationale[:60]}...",
        ]
        if risk_note:
            key_drivers.append(f"Risk: {risk_note[:60]}...")

        return FinalRecommendation(
            action=action,
            confidence=blended_confidence,
            key_drivers=key_drivers,
        )

    except Exception as exc:
        logger.exception("Qwen recommendation generation failed, using fallback")
        return _threshold_based_recommendation(composite)


def _threshold_based_recommendation(composite: CompositeSignal) -> FinalRecommendation:
    """Fallback to threshold-based decision logic.

    Uses DECISION_THRESHOLDS from config to determine action.
    """
    score = composite.weighted_score
    thresholds = config.DECISION_THRESHOLDS

    if score >= thresholds["buy"]:
        action = "buy"
    elif score >= thresholds["accumulate"]:
        action = "accumulate"
    elif score >= thresholds["hold"]:
        action = "hold"
    else:
        action = "downgrade"

    # Identify key drivers
    ranked = sorted(
        composite.component_scores.items(),
        key=lambda kv: abs(kv[1] - 50),
        reverse=True
    )
    _COMPONENT_LABELS = {
        "risk": "Risk profile",
        "risk_trend": "Risk trend",
        "earnings_momentum": "Earnings momentum",
        "sector_positioning": "Sector positioning",
        "valuation": "Valuation",
        "analyst_sentiment": "Analyst sentiment",
    }
    key_drivers = [
        f"{_COMPONENT_LABELS.get(k, k)}: {v:.0f}/100"
        for k, v in ranked[:3]
    ]

    return FinalRecommendation(
        action=action,
        confidence=composite.confidence,
        key_drivers=key_drivers,
    )
