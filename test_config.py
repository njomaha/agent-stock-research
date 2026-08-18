from config import (
    QWEN_MODEL, DASHSCOPE_API_KEY, DASHSCOPE_BASE_URL,
    SEC_EDGAR_USER_AGENT, RISK_CATEGORIES, SIGNAL_WEIGHTS
)

print("✅ Config loaded successfully!")
print(f"Model: {QWEN_MODEL}")
print(f"API Key set: {'Yes' if DASHSCOPE_API_KEY else 'No'}")
print(f"Base URL: {DASHSCOPE_BASE_URL}")
print(f"Risk categories: {len(RISK_CATEGORIES)}")
print(f"Signal weights sum: {sum(SIGNAL_WEIGHTS.values())}")