import requests
from noticebot import config

url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent"
r = requests.post(
    url,
    headers={"x-goog-api-key": config.GEMINI_API_KEY},
    json={"contents": [{"parts": [{"text": "Say hello in one short sentence."}]}],
          "generationConfig": {"thinkingConfig": {"thinkingLevel": "low"}}},
    timeout=120,
)
print(r.status_code)
print(r.text[:600])