"""Optional bonus: summarise recent failures with Gemini's free tier.
The key comes from the GEMINI_API_KEY environment variable (never committed)."""
import httpx

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def summarize_failures(failures, api_key, model="gemini-2.5-flash"):
    lines = "\n".join(
        f"- event {f['id']} (type {f['type']}): {f['attempts']} attempts, last error: {f['last_error']}"
        for f in failures)
    prompt = ("These webhook events permanently failed delivery. Summarise in plain English, in a "
              "short paragraph, what is going wrong, any pattern, and what to check first.\n" + lines)
    resp = httpx.post(URL.format(model=model), headers={"x-goog-api-key": api_key},
                      json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=30)
    resp.raise_for_status()
    return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
