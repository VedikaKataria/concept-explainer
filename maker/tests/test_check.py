import copy
import json
from pathlib import Path

import pytest

from maker.check import check, check_lesson, lesson_fingerprint, list_claims, recalculate, right_answer
from maker.model import PretendModel
from maker.search import found_position, most_checks, positions_checked

LESSON = json.loads((Path(__file__).parents[2] / "web/public/lessons/binary-search.json").read_text(encoding="utf-8"))
RECORD = {"chunks": [{"id": f"notes-p{p}-1", "sourceId": "builder-notes", "kind": "notes", "page": p, "text": "x"}
                     for p in (1, 2, 3)]}


def asked(idea_id, asks, algorithm, numbers=(), found=(), **own):
    n = max(len(numbers), len(found))
    options = [{"number": numbers[i] if numbers else None, "found": found[i] if found else None} for i in range(n)]
    return {"ideaId": idea_id, "asks": asks, "algorithm": algorithm, "values": None, "target": None,
            "length": None, "options": options, **own}


def perfect_reply(lesson=LESSON):
    claims = [{"claimId": c["claimId"], "verdict": "supported", "evidenceIds": [f"computed-{i['id']}"], "reason": "ok"}
              for i in lesson["ideas"] for c in list_claims(i)]
    return {"claims": claims, "questions": [
        asked("one-by-one", "most-checks", "linear", numbers=[8, 4, 1, 9], length=8),
        asked("halving-sorted", "checks-for-target", "binary", numbers=[5, 16, 8, 4]),
        asked("why-sorted", "is-it-found", "binary", found=[False, True, True, None])]}


def run(tmp_path, reply, lesson=LESSON):
    (tmp_path / "check-lesson.json").write_text(json.dumps(reply), encoding="utf-8")
    return check(lesson, RECORD, PretendModel(tmp_path), tmp_path)


# --- the search, in code (the same cases as the web tests) ---

@pytest.mark.parametrize("values,target,algorithm,count,position", [
    (list(range(16)), 15, "linear", 16, 15), (list(range(16)), 15, "binary", 5, 15),
    ([5], 5, "binary", 1, 0), ([], 5, "binary", 0, None), ([], 5, "linear", 0, None),
    ([1, 3, 5], 4, "binary", 2, None), ([2, 2, 2], 2, "binary", 1, 1),
    ([12, 3, 25, 7, 40, 18, 9, 31], 40, "binary", 4, None)])
def test_search(values, target, algorithm, count, position):
    assert len(positions_checked(values, target, algorithm)) == count
    assert found_position(values, target, algorithm) == position


@pytest.mark.parametrize("n", range(0, 40))
def test_most_checks_matches_trying_every_target(n):
    values = list(range(0, 2 * n, 2))
    for algorithm in ("linear", "binary"):
        tried = [len(positions_checked(values, t, algorithm)) for t in range(-1, 2 * n + 1)]
        assert most_checks(n, algorithm) == max(tried)


# --- the report ---

def test_a_good_lesson_is_not_blocked(tmp_path):
    report = run(tmp_path, perfect_reply())
    assert report["blocked"] is False
    assert [q["status"] for q in report["questions"]] == ["right"] * 3
    assert report["counts"]["supported"] == len(report["claims"])


def test_one_unsupported_claim_blocks(tmp_path):
    reply = perfect_reply()
    reply["claims"][2]["verdict"] = "unsupported"
    assert run(tmp_path, reply)["blocked"] is True


def test_a_wrong_marked_answer_blocks_even_if_the_model_is_happy(tmp_path):
    lesson = copy.deepcopy(LESSON)
    options = lesson["ideas"][1]["question"]["options"]
    options[0]["correct"], options[3]["correct"] = False, True  # says 4 checks; it is 5
    report = run(tmp_path, perfect_reply(lesson), lesson)
    assert report["counts"]["unsupported"] == 0 and report["blocked"] is True
    assert report["questions"][1] == {"ideaId": "halving-sorted", "status": "miscalculated", "calculated": 5, "marked": 4}


def test_skipped_claims_and_made_up_evidence_are_unclear(tmp_path):
    reply = perfect_reply()
    skipped = reply["claims"].pop(0)["claimId"]
    reply["claims"][0]["evidenceIds"] = ["transcript-999"]
    report = run(tmp_path, reply)
    assert report["counts"]["unclear"] == 2 and report["blocked"] is False
    assert report["claims"][0]["claimId"] == skipped


def test_evidence_from_another_idea_does_not_count(tmp_path):
    reply = perfect_reply()
    reply["claims"][0]["evidenceIds"] = ["notes-p3-1"]
    assert run(tmp_path, reply)["claims"][0]["verdict"] == "unclear"


def test_questions_that_cannot_be_calculated_say_so():
    idea = LESSON["ideas"][0]
    assert recalculate(idea, None)["status"] == "not-calculated"
    assert recalculate(idea, asked("one-by-one", "other", "linear", numbers=[8, 4, 1, 9]))["status"] == "not-calculated"
    assert recalculate(idea, asked("one-by-one", "most-checks", "linear", numbers=[8]))["status"] == "not-calculated"


def test_a_question_with_its_own_numbers():
    q = asked("x", "position", "linear", values=[4, 6], target=6)
    assert right_answer(q, LESSON["ideas"][0]["graphic"]["data"]) == 1
    assert right_answer({**q, "target": 0, "values": [0, 6]}, LESSON["ideas"][0]["graphic"]["data"]) == 0


def test_fingerprint_ignores_the_licence_but_not_the_words():
    other = copy.deepcopy(LESSON)
    other["sources"][0]["licence"] = "CC0"
    assert lesson_fingerprint(other) == lesson_fingerprint(LESSON)
    other["ideas"][0]["title"] += "!"
    assert lesson_fingerprint(other) != lesson_fingerprint(LESSON)


def test_check_lesson_writes_the_report(tmp_path):
    (tmp_path / "lesson.json").write_text(json.dumps(LESSON), encoding="utf-8")
    (tmp_path / "sources.json").write_text(json.dumps(RECORD), encoding="utf-8")
    (tmp_path / "check-lesson.json").write_text(json.dumps(perfect_reply()), encoding="utf-8")
    check_lesson(tmp_path, PretendModel(tmp_path), 5)
    assert json.loads((tmp_path / "check.json").read_text(encoding="utf-8"))["blocked"] is False
