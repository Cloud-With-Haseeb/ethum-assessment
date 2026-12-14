# Bonus: ask an AI (Google Gemini, free tier) to summarize failed events in plain English.
# The API key is NOT written in the code. It is read from the GEMINI_API_KEY
# environment variable by main.py, so it never ends up on GitHub.

import httpx


def summarize_failures(failures, api_key, model="gemini-2.5-flash"):
    # STEP 1: turn the list of failed events into plain text, one line per event
    lines = ""
    for event in failures:
        lines += ("- event " + event["id"] + " (type " + event["type"] + "): "
                  + str(event["attempts"]) + " attempts, last error: "
                  + str(event["last_error"]) + "\n")

    # STEP 2: write the question we send to the AI
    question = ("These webhook events failed to be delivered. In plain English, in one short "
                "paragraph, say what is going wrong, whether there is a pattern, and what to "
                "check first:\n" + lines)

    # STEP 3: send the question to Gemini
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent"
    response = httpx.post(
        url,
        headers={"x-goog-api-key": api_key},
        json={"contents": [{"parts": [{"text": question}]}]},
        timeout=30,
    )
    response.raise_for_status()      # raises an error if Gemini answered with a failure code

    # STEP 4: pull the answer text out of Gemini's reply
    data = response.json()
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()