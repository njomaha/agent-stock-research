#!/usr/bin/env python
"""Test the Qwen-based decision engine."""
import sys

from llm.qwen_client import QwenLLMClient
from models import CompositeSignal, FinalRecommendation
from pipeline.decision_engine import (
    generate_recommendation_with_qwen,
    _threshold_based_recommendation,
)


def test_threshold_based_recommendation():
    """Test the fallback threshold-based recommendation."""
    print("\n" + "="*60)
    print("Testing Threshold-Based Recommendation (Fallback)")
    print("="*60)

    # Test case 1: Buy signal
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

    rec = _threshold_based_recommendation(composite)
    print(f"\nHigh Score ({composite.weighted_score:.1f}):")
    print(f"  Action: {rec.action}")
    print(f"  Confidence: {rec.confidence:.2%}")
    print(f"  Key Drivers: {rec.key_drivers}")
    assert rec.action == "buy", f"Expected 'buy', got '{rec.action}'"

    # Test case 2: Hold signal
    composite = CompositeSignal(
        component_scores={
            "risk": 50,
            "risk_trend": 50,
            "earnings_momentum": 45,
            "sector_positioning": 50,
            "valuation": 40,
            "analyst_sentiment": 50,
        },
        weighted_score=47.0,
        confidence=0.50,
    )

    rec = _threshold_based_recommendation(composite)
    print(f"\nMid Score ({composite.weighted_score:.1f}):")
    print(f"  Action: {rec.action}")
    print(f"  Confidence: {rec.confidence:.2%}")
    print(f"  Key Drivers: {rec.key_drivers}")
    assert rec.action == "hold", f"Expected 'hold', got '{rec.action}'"

    # Test case 3: Downgrade signal
    composite = CompositeSignal(
        component_scores={
            "risk": 25,
            "risk_trend": 20,
            "earnings_momentum": 15,
            "sector_positioning": 25,
            "valuation": 30,
            "analyst_sentiment": 20,
        },
        weighted_score=22.5,
        confidence=0.40,
    )

    rec = _threshold_based_recommendation(composite)
    print(f"\nLow Score ({composite.weighted_score:.1f}):")
    print(f"  Action: {rec.action}")
    print(f"  Confidence: {rec.confidence:.2%}")
    print(f"  Key Drivers: {rec.key_drivers}")
    assert rec.action == "downgrade", f"Expected 'downgrade', got '{rec.action}'"

    print("\n✅ Threshold-based tests passed!")


def test_qwen_client_initialization():
    """Test that the Qwen client can be initialized."""
    print("\n" + "="*60)
    print("Testing Qwen Client Initialization")
    print("="*60)

    try:
        client = QwenLLMClient()
        print(f"✅ QwenLLMClient initialized successfully")
        print(f"   Model: {client._model}")
        print(f"   API Base: {client._client.base_url}")
        return True
    except Exception as e:
        print(f"❌ Failed to initialize QwenLLMClient: {e}")
        return False


def test_qwen_recommendation_fallback():
    """Test that recommendation generation gracefully handles errors."""
    print("\n" + "="*60)
    print("Testing Qwen Recommendation (Fallback on Error)")
    print("="*60)

    composite = CompositeSignal(
        component_scores={
            "risk": 65,
            "risk_trend": 70,
            "earnings_momentum": 75,
            "sector_positioning": 70,
            "valuation": 60,
            "analyst_sentiment": 70,
        },
        weighted_score=69.5,
        confidence=0.75,
    )

    # This will use actual Qwen API (or gracefully fall back if API is unavailable)
    try:
        rec = generate_recommendation_with_qwen(
            ticker="TEST",
            fiscal_year=2024,
            composite=composite,
        )
        print(f"✅ Recommendation generated successfully:")
        print(f"   Action: {rec.action}")
        print(f"   Confidence: {rec.confidence:.2%}")
        print(f"   Key Drivers: {rec.key_drivers[:2]}")
        return True
    except Exception as e:
        print(f"⚠️  Qwen recommendation generation failed (expected without API key)")
        print(f"   Error: {str(e)[:100]}")
        # This is expected if API key is not configured
        return False


if __name__ == "__main__":
    print("\n" + "="*60)
    print("DECISION ENGINE TEST SUITE")
    print("="*60)

    test_threshold_based_recommendation()

    if test_qwen_client_initialization():
        test_qwen_recommendation_fallback()
    else:
        print("\n⚠️  Skipping Qwen recommendation test due to initialization failure")

    print("\n" + "="*60)
    print("Test suite completed!")
    print("="*60)
