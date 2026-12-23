import json

import pytest

from maker.measure import make_copies, measure
from maker.model import Reply
from maker.video import MakerError
from test_check import LESSON, RECORD, perfect_reply


class ScriptedChecker:
    """A checker that notices one kind of mistake and misses the rest."""
    name = "scripted"
    calls = 0

    def reply(self, task, instructions, text, images, schema):
        self.calls += 1
        reply = perfect_reply()
        if "never needs a sorted list" in text:
            reply["claims"][0]["verdict"] = "unsupported"
            reply["claims"][0]["claimId"] = "one-by-one/explanation-1"
        return Reply(json.dumps(reply))


def mistake(idea, find, new):
    return {"lesson": "binary-search", "ideaId": idea, "in": "explanation", "find": find, "replace": new}


MISTAKES = [
    mistake("one-by-one", "The simplest way", "It never needs a sorted list. The simplest way"),
    mistake("one-by-one", "that can mean n checks", "that can mean 2n checks"),
    {"lesson": "binary-search", "ideaId": "halving-sorted", "markCorrect": 4},
]


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "binary-search"
    folder.mkdir()
    (folder / "lesson.json").write_text(json.dumps(LESSON), encoding="utf-8")
    (folder / "sources.json").write_text(json.dumps(RECORD), encoding="utf-8")
    return tmp_path


def test_a_copy_never_has_two_mistakes_in_one_idea():
    copies = make_copies(MISTAKES)
    assert [[m["ideaId"] for m in group] for _, group in copies] == [["one-by-one", "halving-sorted"], ["one-by-one"]]


def test_counts(work):
    model = ScriptedChecker()
    report = measure(MISTAKES, model, work)
    # The wrong marked answer is caught by the calculation, even though the model said nothing.
    assert [r["result"] for r in report["results"]] == ["caught", "caught", "missed"]
    assert (report["mistakes"], report["caught"], report["missed"]) == (3, 2, 1)
    assert report["wronglyFlagged"] == 0 and report["correctClaims"] > 20
    calls = model.calls
    assert calls == 3  # two copies and the untouched lesson
    measure(MISTAKES, model, work)
    assert model.calls == calls  # finished checks are kept


def test_a_mistake_that_does_not_fit_costs_no_calls(work):
    model = ScriptedChecker()
    with pytest.raises(MakerError, match="exactly once"):
        measure([mistake("one-by-one", "not in the text", "x")], model, work)
    assert model.calls == 0
