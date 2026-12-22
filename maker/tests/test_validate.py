import copy
import json
from pathlib import Path

import pytest

from maker.validate import main, validate_lesson

REAL_LESSON = Path(__file__).resolve().parents[2] / "web" / "public" / "lessons" / "binary-search.json"


@pytest.fixture
def lesson():
    """A fresh copy of the hand-written lesson for each test to break."""
    with open(REAL_LESSON, encoding="utf-8") as f:
        return copy.deepcopy(json.load(f))


def one_error_containing(errors, text):
    assert len(errors) == 1, errors
    assert text in errors[0], errors[0]


def test_hand_written_lesson_is_valid(lesson):
    assert validate_lesson(lesson) == []


# --- schema problems ---

def test_missing_title_is_reported_with_its_place(lesson):
    del lesson["ideas"][1]["title"]
    one_error_containing(validate_lesson(lesson), "ideas[1]: 'title' is a required property")


def test_seven_ideas_is_too_many(lesson):
    lesson["ideas"] = [copy.deepcopy(lesson["ideas"][0]) for _ in range(7)]
    for n, idea in enumerate(lesson["ideas"]):
        idea["id"] = f"idea-{n}"
    one_error_containing(validate_lesson(lesson), "ideas")


def test_no_source_refs_is_rejected(lesson):
    lesson["ideas"][0]["sourceRefs"] = []
    one_error_containing(validate_lesson(lesson), "ideas[0].sourceRefs")


def test_one_option_is_too_few(lesson):
    lesson["ideas"][0]["question"]["options"] = lesson["ideas"][0]["question"]["options"][:1]
    one_error_containing(validate_lesson(lesson), "ideas[0].question.options")


def test_unknown_algorithm_is_rejected(lesson):
    lesson["ideas"][0]["graphic"]["data"]["algorithm"] = "guess"
    one_error_containing(validate_lesson(lesson), "ideas[0].graphic.data.algorithm")


def test_unknown_source_kind_is_rejected(lesson):
    lesson["sources"][0]["kind"] = "podcast"
    one_error_containing(validate_lesson(lesson), "sources[0].kind")


# --- rules the schema cannot express ---

def test_deleted_source_is_named(lesson):
    lesson["sources"] = [
        {"id": "other", "kind": "notes", "title": "Something else"}
    ]
    errors = validate_lesson(lesson)
    assert len(errors) == 3  # one for each idea that pointed at it
    assert all("sourceId 'builder-notes' does not match any source" in e for e in errors)


def test_duplicate_idea_ids(lesson):
    lesson["ideas"][2]["id"] = lesson["ideas"][0]["id"]
    one_error_containing(validate_lesson(lesson), "the id 'one-by-one' is used more than once")


def test_duplicate_source_ids(lesson):
    lesson["sources"].append(copy.deepcopy(lesson["sources"][0]))
    one_error_containing(validate_lesson(lesson), "the id 'builder-notes' is used more than once")


def test_two_correct_options(lesson):
    lesson["ideas"][0]["question"]["options"][1]["correct"] = True
    one_error_containing(validate_lesson(lesson), "exactly one option must be correct, found 2")


def test_no_correct_option(lesson):
    lesson["ideas"][0]["question"]["options"][0]["correct"] = False
    one_error_containing(validate_lesson(lesson), "exactly one option must be correct, found 0")


def test_unsorted_values_for_binary_search(lesson):
    lesson["ideas"][1]["graphic"]["data"]["values"] = [5, 1, 3]
    one_error_containing(validate_lesson(lesson), "values must be sorted for binary search")


def test_unsorted_is_allowed_when_flagged(lesson):
    data = lesson["ideas"][1]["graphic"]["data"]
    data["values"] = [5, 1, 3]
    data["allowUnsorted"] = True
    assert validate_lesson(lesson) == []


def test_unsorted_is_fine_for_linear_search(lesson):
    lesson["ideas"][0]["graphic"]["data"]["values"] = [5, 1, 3]
    assert validate_lesson(lesson) == []


def test_repeated_sorted_values_count_as_sorted(lesson):
    lesson["ideas"][1]["graphic"]["data"]["values"] = [1, 2, 2, 3]
    assert validate_lesson(lesson) == []


def test_notes_ref_needs_a_page(lesson):
    lesson["ideas"][0]["sourceRefs"] = [{"sourceId": "builder-notes", "startSeconds": 30}]
    one_error_containing(validate_lesson(lesson), "is notes, so give page")


def test_video_ref_needs_start_seconds(lesson):
    lesson["sources"].append({"id": "lecture", "kind": "video", "title": "Lecture 3"})
    lesson["ideas"][0]["sourceRefs"].append({"sourceId": "lecture", "page": 2})
    one_error_containing(validate_lesson(lesson), "is a video, so give startSeconds")


def test_video_ref_with_start_seconds_is_valid(lesson):
    lesson["sources"].append({"id": "lecture", "kind": "video", "title": "Lecture 3",
                              "url": "https://example.org/lecture-3"})
    lesson["ideas"][0]["sourceRefs"].append({"sourceId": "lecture", "startSeconds": 125})
    assert validate_lesson(lesson) == []


# --- the command ---

def test_command_passes_real_lesson(capsys):
    assert main([str(REAL_LESSON)]) == 0
    assert "valid" in capsys.readouterr().out


def test_command_reports_problems(tmp_path, lesson, capsys):
    lesson["sources"] = [{"id": "other", "kind": "notes", "title": "Something else"}]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(lesson), encoding="utf-8")
    assert main([str(bad)]) == 1
    out = capsys.readouterr().out
    assert "3 problem(s)" in out
    assert "builder-notes" in out


def test_command_reports_broken_json(tmp_path, capsys):
    bad = tmp_path / "broken.json"
    bad.write_text("{ not json", encoding="utf-8")
    assert main([str(bad)]) == 1
    assert "not valid JSON" in capsys.readouterr().out


def test_command_reports_missing_file(tmp_path, capsys):
    assert main([str(tmp_path / "nope.json")]) == 1
    assert "file not found" in capsys.readouterr().out
