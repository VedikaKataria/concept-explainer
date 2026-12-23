import json

import pytest

from maker.gemini import GeminiModel, build_body, estimate, read_key
from maker.model import ModelError, ask

SETTINGS = {"name": "gemini-test", "max_calls": 3, "max_output_tokens": 1000, "thinking_level": "low",
            "input_usd_per_million": 1.5, "output_usd_per_million": 7.5}
SCHEMA = {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}
KEY = "secret-key-123"


def answer(text='{"ok": true}', reason="STOP"):
    return 200, {"candidates": [{"finishReason": reason, "content": {"parts": [
        {"text": "let me think", "thought": True}, {"text": text}]}}],
        "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 7, "thoughtsTokenCount": 20}}


class FakeGoogle:
    """Stands in for the internet: gives saved replies and remembers what was sent."""

    def __init__(self, *replies):
        self.replies, self.sent, self.waits = list(replies), [], []

    def send(self, url, headers, body):
        self.sent.append((url, headers, body))
        return self.replies.pop(0)

    def model(self, approve=lambda e: True, **changes):
        return GeminiModel({**SETTINGS, **changes}, approve=approve, get_key=lambda: KEY,
                           send=self.send, sleep=self.waits.append)


def test_a_good_reply_with_tokens(tmp_path):
    google, log = FakeGoogle(answer()), tmp_path / "calls.jsonl"
    assert ask(google.model(), "t", "be brief", "hello", SCHEMA, log_path=log) == {"ok": True}
    url, headers, body = google.sent[0]
    assert KEY not in url and headers["x-goog-api-key"] == KEY
    assert body["systemInstruction"]["parts"][0]["text"] == "be brief"
    entry = json.loads(log.read_text())
    assert (entry["inputTokens"], entry["outputTokens"]) == (50, 27)  # thinking counts as output


def test_nothing_is_sent_without_a_yes():
    google, shown = FakeGoogle(answer()), []
    with pytest.raises(ModelError, match="nothing was sent"):
        ask(google.model(approve=lambda e: shown.append(e)), "t", "i", "hello", SCHEMA)
    assert google.sent == [] and shown[0]["maxCalls"] == 3


def test_it_asks_only_once_per_run():
    google, asked = FakeGoogle(answer(), answer()), []
    model = google.model(approve=lambda e: asked.append(e) or True)
    ask(model, "t", "i", "x", SCHEMA)
    ask(model, "t", "i", "x", SCHEMA)
    assert len(asked) == 1


def test_the_call_limit_counts_every_request():
    google = FakeGoogle(answer(), (503, {}), (503, {}))
    model = google.model()
    ask(model, "t", "i", "x", SCHEMA)
    with pytest.raises(ModelError, match="limit of 3 model calls"):
        ask(model, "t", "i", "x", SCHEMA)
    assert len(google.sent) == 3


def test_busy_is_tried_again_after_a_wait():
    google = FakeGoogle((429, {}), answer())
    assert ask(google.model(), "t", "i", "x", SCHEMA) == {"ok": True}
    assert google.waits == [20]


def test_a_request_that_stalls_is_tried_again_and_counted():
    google = FakeGoogle((0, {}), answer())
    model = google.model()
    assert ask(model, "t", "i", "x", SCHEMA) == {"ok": True}
    assert model.calls == 2


def test_the_daily_limit_stops_at_once():
    google = FakeGoogle((429, {"error": {"message": "requests per day limit exceeded"}}))
    with pytest.raises(ModelError, match="used up"):
        ask(google.model(), "t", "i", "x", SCHEMA)
    assert len(google.sent) == 1 and google.waits == []


def test_a_refusal_is_not_retried_hides_the_key_and_is_logged(tmp_path):
    google, log = FakeGoogle((400, {"error": {"message": f"API key not valid: {KEY}"}})), tmp_path / "c.jsonl"
    with pytest.raises(ModelError) as e:
        ask(google.model(), "t", "i", "x", SCHEMA, log_path=log)
    assert "API key not valid" in str(e.value) and KEY not in str(e.value)
    assert len(google.sent) == 1
    assert KEY not in log.read_text() and '"ok": false' in log.read_text()


def test_a_cut_off_answer_says_so():
    with pytest.raises(ModelError, match="cut off"):
        ask(FakeGoogle(answer("{", "MAX_TOKENS")).model(), "t", "i", "x", SCHEMA)


def test_images_are_labelled_with_their_chunk_id(tmp_path):
    image = tmp_path / "still-004.jpg"
    image.write_bytes(b"jpeg")
    parts = build_body(SETTINGS, "i", "t", [image], SCHEMA)["contents"][0]["parts"]
    assert parts[1] == {"text": "Picture still-004:"}
    assert parts[2]["inlineData"] == {"mimeType": "image/jpeg", "data": "anBlZw=="}


def test_estimate():
    e = estimate(SETTINGS, characters=4000, image_count=2)
    assert e["inputTokens"] == 1000 + 2200
    assert e["mostDollars"] == round(3 * (3200 * 1.5 + 1000 * 7.5) / 1e6, 2)


def test_read_key(tmp_path):
    env = tmp_path / ".env"
    with pytest.raises(ModelError, match="No GEMINI_API_KEY found"):
        read_key(env, {})
    env.write_text("OTHER=1\nGEMINI_API_KEY=\n")
    with pytest.raises(ModelError):
        read_key(env, {})
    env.write_text('OTHER=1\nGEMINI_API_KEY="abc"\n', encoding="utf-8-sig")
    assert read_key(env, {}) == "abc"
    assert read_key(env, {"GEMINI_API_KEY": "from-environment"}) == "from-environment"
