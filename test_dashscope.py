import os
from dotenv import load_dotenv

load_dotenv()

api_key = "sk-2921d931b0a24451bed94ddfee6a753c"
base_url = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"

print("=" * 50)
print("DASHSCOPE CONFIGURATION CHECK")
print("=" * 50)
print(f"API Key exists: {bool(api_key)}")
print(f"API Key (first 20 chars): {api_key[:20] if api_key else 'MISSING'}")
print(f"Base URL: {base_url}")
print()

if not api_key:
    print("❌ DASHSCOPE_API_KEY is missing in .env file!")
    exit(1)

if not base_url:
    print("❌ DASHSCOPE_BASE_URL is missing in .env file!")
    exit(1)

from openai import OpenAI

client = OpenAI(api_key=api_key, base_url=base_url)

# Try different models
models_to_test = [
    "qwen-turbo",
    "qwen-plus",
    "qwen-max",
    "qwen3.5-turbo",
    "qwen3.5-flash",
]

print("Testing available models...")
for model in models_to_test:
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Say 'Hello from Qwen'"}],
            max_tokens=10
        )
        print(f"✅ {model} - Works!")
        break
    except Exception as e:
        print(f"❌ {model} - {str(e)[:50]}...")
