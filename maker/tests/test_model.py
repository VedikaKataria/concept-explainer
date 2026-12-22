import json
import socket

import pytest

from maker.model import ModelError, PretendModel, Reply, ask, parse_and_check

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["ideas"],
    "properties": {
        "ideas": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["title", "chunkIds"],
                "properties": {"title": {"type": "string"}, "chunkIds": {"type": "array", "items": {"type": "string"}}},
            },
        }
    },
}
GOOD = {"ideas": [{"title": "Checking one by one", "chunkIds": ["transcript-000"]}]}


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    """Every test here runs with the network switched off."""
    def refuse(*args, **kwargs):
        raise OSError("network is off in these tests")
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def save(folder, name, content):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")


def read_log(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_network_really_is_off():
    with pytest.raises(OSError):
        socket.create_connection(("example.org", 80))


def test_good_reply_comes_back_as_data_and_is_logged(tmp_path):
    save(tmp_path / "answers", "list-ideas.json", GOOD)
    model = PretendModel(tmp_path / "answers")
    log = tmp_path / "calls.jsonl"

    data = ask(model, "list-ideas", "Find the ideas.", "lecture text", SCHEMA, log_path=log)

    assert data == GOOD
    [entry] = read_log(log)
    assert entry["task"] == "list-ideas" and entry["model"] == "pretend"
    assert entry["attempt"] == 1 and entry["ok"] is True
    assert entry["seconds"] >= 0
    assert entry["inputTokens"] is None  # the pretend model reports no tokens


def test_bad_reply_is_retried_once_with_the_error(tmp_path):
    save(tmp_path / "answers", "list-ideas.json", '{"ideas": [{"title": "No chunk ids"}]}')
    save(tmp_path / "answers", "list-ideas.attempt2.json", GOOD)
    model = PretendModel(tmp_path / "answers")
    log = tmp_path / "calls.jsonl"

    assert ask(model, "list-ideas", "Find the ideas.", "lecture text", SCHEMA, log_path=log) == GOOD

    retry_text = model.requests[1]["text"]
    assert retry_text.startswith("lecture text")
    assert "'chunkIds' is a required property" in retry_text
    assert [(e["attempt"], e["ok"]) for e in read_log(log)] == [(1, False), (2, True)]


def test_two_bad_replies_fail_clearly(tmp_path):
    save(tmp_path / "answers", "list-ideas.json", "Sure! Here are the ideas: binary search.")
    model = PretendModel(tmp_path / "answers")
    log = tmp_path / "calls.jsonl"
    with pytest.raises(ModelError, match="'list-ideas' was still unusable after one retry: the reply is not valid JSON"):
        ask(model, "list-ideas", "Find the ideas.", "text", SCHEMA, log_path=log)
    assert model.attempts["list-ideas"] == 2  # exactly one retry
    assert len(read_log(log)) == 2


def test_json_inside_a_code_fence_is_accepted(tmp_path):
    save(tmp_path / "answers", "list-ideas.json", "```json\n" + json.dumps(GOOD) + "\n```")
    assert ask(PretendModel(tmp_path / "answers"), "list-ideas", "i", "t", SCHEMA) == GOOD


def test_no_saved_answer(tmp_path):
    with pytest.raises(ModelError, match="no saved answer for 'write-lesson'"):
        ask(PretendModel(tmp_path / "answers"), "write-lesson", "i", "t", SCHEMA)


def test_images_are_passed_and_must_exist(tmp_path):
    save(tmp_path / "answers", "describe.json", GOOD)
    image = tmp_path / "still-000.jpg"
    image.write_bytes(b"\xff\xd8 not really a jpeg")
    model = PretendModel(tmp_path / "answers")
    ask(model, "describe", "i", "t", SCHEMA, images=[image])
    assert model.requests[0]["images"] == [str(image)]
    with pytest.raises(ModelError, match="Image not found"):
        ask(model, "describe", "i", "t", SCHEMA, images=[tmp_path / "missing.jpg"])


class CountingModel:
    """Stands in for a real provider that reports tokens."""
    name = "counting"

    def reply(self, task, instructions, text, images, schema):
        return Reply(json.dumps(GOOD), input_tokens=1200, output_tokens=85)


def test_tokens_are_logged_when_the_provider_reports_them(tmp_path):
    log = tmp_path / "calls.jsonl"
    ask(CountingModel(), "list-ideas", "i", "t", SCHEMA, log_path=log)
    [entry] = read_log(log)
    assert (entry["inputTokens"], entry["outputTokens"]) == (1200, 85)


def test_parse_and_check_names_the_place_of_the_problem():
    data, error = parse_and_check('{"ideas": [{"title": 5, "chunkIds": []}]}', SCHEMA)
    assert data is None
    assert error == "at ideas/0/title: 5 is not of type 'string'"
