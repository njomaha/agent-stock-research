import os
from dotenv import load_dotenv
load_dotenv()

from openai import OpenAI

client = OpenAI(
    api_key = "sk-2921d931b0a24451bed94ddfee6a753c" ,
    base_url = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
)

try:
    response = client.chat.completions.create(
        model="qwen-turbo",
        messages=[{"role": "user", "content": "Say 'Hello from Qwen'"}]
    )
    print("✅ API Connection successful!")
    print(f"Response: {response.choices[0].message.content}")
except Exception as e:
    print(f"❌ API Error: {e}")