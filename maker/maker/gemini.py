"""The connector for Google's Gemini models.

It has the one method maker.model needs: reply(...). It adds three safeguards:
  - before the first call of a run it shows the size and cost and asks for a yes
  - it counts every request and stops at a limit
  - the key is read from maker/.env (or the environment) and never printed

It uses plain HTTPS from Python's standard library, so there is no new package.
"""

import base64
import json
import math
import os
import time
import urllib.error
import urllib.request

from maker.model import ModelError, Reply
from maker.settings import MAKER_DIR

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
KEY_NAME = "GEMINI_API_KEY"
TRY_AGAIN = {0, 429, 500, 503, 504}  # no answer in time, too many requests, or a problem at Google's end
WAITS = (20, 60)  # seconds to wait before each new try
CHARS_PER_TOKEN = 4  # rough rule for English
TOKENS_PER_IMAGE = 1100  # about four 768x768 tiles of 258 tokens


def read_key(env_file=MAKER_DIR / ".env", environ=os.environ):
    """Find the key in the environment or in maker/.env."""
    if environ.get(KEY_NAME):
        return environ[KEY_NAME].strip()
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == KEY_NAME and value.strip(" \"'"):
                return value.strip(" \"'")
    raise ModelError(f"No {KEY_NAME} found. Put a line {KEY_NAME}=your-key in {env_file}")


def post_json(url, headers, body, timeout=150):
    """Send JSON, return (status, reply as a dict). Status 0 means no connection."""
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        return 0, {"error": {"message": f"could not reach Google: {e}"}}


def estimate(settings, characters, image_count):
    """Size and cost of the first call, and the most the whole run could use."""
    input_tokens = math.ceil(characters / CHARS_PER_TOKEN) + image_count * TOKENS_PER_IMAGE
    calls = settings["max_calls"]
    output_tokens = settings["max_output_tokens"]
    dollars = calls * (input_tokens * settings["input_usd_per_million"]
                       + output_tokens * settings["output_usd_per_million"]) / 1_000_000
    return {"model": settings["name"], "inputTokens": input_tokens, "images": image_count,
            "maxCalls": calls, "maxOutputTokensPerCall": output_tokens, "mostDollars": round(dollars, 2)}


def describe_estimate(e):
    return (f"About to send this lecture's text and {e['images']} still(s) to Google's {e['model']}.\n"
            f"  First call: about {e['inputTokens']:,} tokens in.\n"
            f"  Whole run:  at most {e['maxCalls']} calls of up to {e['maxOutputTokensPerCall']:,} tokens out.\n"
            f"  Cost: free on the free tier. With billing on, at most about ${e['mostDollars']:.2f}.\n"
            "  On the free tier Google may use what is sent to improve its products.")


def ask_in_terminal(e):
    print(describe_estimate(e))
    try:
        return input("Send it? Type yes to go ahead: ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def build_body(settings, instructions, text, images, schema):
    parts = [{"text": text}]
    for image in images:
        parts.append({"text": f"Picture {image.stem}:"})  # the file name is the chunk id
        parts.append({"inlineData": {"mimeType": "image/jpeg",
                                     "data": base64.b64encode(image.read_bytes()).decode("ascii")}})
    return {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "maxOutputTokens": settings["max_output_tokens"],
            "thinkingConfig": {"thinkingLevel": settings["thinking_level"]},
        },
    }


def read_reply(data):
    """Take the text and token counts out of Gemini's reply."""
    candidates = data.get("candidates") or []
    if not candidates:
        raise ModelError(f"Gemini gave no answer: {data.get('promptFeedback', 'no reason given')}")
    reason = candidates[0].get("finishReason")
    if reason == "MAX_TOKENS":
        raise ModelError("Gemini's answer was cut off. Raise max_output_tokens in settings.toml.")
    if reason != "STOP":
        raise ModelError(f"Gemini stopped without finishing its answer ({reason}).")
    parts = candidates[0].get("content", {}).get("parts", [])
    usage = data.get("usageMetadata", {})
    output = usage.get("candidatesTokenCount")
    if output is not None:
        output += usage.get("thoughtsTokenCount", 0)  # thinking is charged as output
    return Reply("".join(p.get("text", "") for p in parts if not p.get("thought")),
                 usage.get("promptTokenCount"), output)


class GeminiModel:
    def __init__(self, settings, approve=ask_in_terminal, get_key=read_key, send=post_json, sleep=time.sleep):
        self.settings = settings
        self.name = settings["name"]
        self.approve = approve
        self.get_key = get_key
        self.send = send
        self.sleep = sleep
        self.calls = 0
        self.approved = False

    def reply(self, task, instructions, text, images, schema):
        key = self.get_key()
        if not self.approved:
            characters = len(instructions) + len(text) + len(json.dumps(schema))
            if not self.approve(estimate(self.settings, characters, len(images))):
                raise ModelError("Not approved, so nothing was sent to the model.")
            self.approved = True

        body = build_body(self.settings, instructions, text, images, schema)
        for wait in (*WAITS, None):
            if self.calls >= self.settings["max_calls"]:
                raise ModelError(f"Stopped at the limit of {self.settings['max_calls']} model calls per run "
                                 "(max_calls in settings.toml).")
            self.calls += 1
            print(f"    asking {self.name}: {task} (call {self.calls} of at most {self.settings['max_calls']})")
            status, data = self.send(URL.format(model=self.name), {"x-goog-api-key": key}, body)
            if status == 200:
                return read_reply(data)
            message = data.get("error", {}).get("message", "no details given").replace(key, "(key hidden)")
            if status == 429 and "per day" in message:
                raise ModelError("Today's free Gemini requests are used up. They come back at midnight Pacific "
                                 "time. Run the same command again then: finished steps are kept.")
            if status not in TRY_AGAIN or wait is None:
                break
            print(f"    Gemini is busy, limiting requests or not answering ({status or 'no answer'}). Trying again in {wait} s.")
            self.sleep(wait)

        raise ModelError(f"Gemini refused the request ({status or 'no connection'}): {message}")
