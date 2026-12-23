import json

import pytest

from maker.details import save_details
from maker.model import PretendModel
from maker.validate import validate_lesson
from maker.video import MakerError
from maker.write import build_lesson, option_order, source_refs, write_lesson

CHUNKS = [
    {"id": "still-000", "sourceId": "video", "kind": "still", "time": 0, "image": "stills/still-000.jpg"},
    {"id": "transcript-000", "sourceId": "video", "kind": "transcript", "start": 0, "end": 9, "text": "Halve it."},
    {"id": "notes-p2-1", "sourceId": "notes", "kind": "notes", "page": 2, "text": "Sorted."}]
RECORD = {"lectureId": "lec", "chunks": CHUNKS, "sources": [
    {"id": "video", "kind": "video", "title": "video", "file": "video.mp4"},
    {"id": "notes", "kind": "notes", "title": "notes", "file": "notes.pdf"}]}


def planned(id):
    return {"id": id, "title": id, "summary": "s", "dependsOn": [], "chunkIds": ["transcript-000", "notes-p2-1"],
            "reason": "r", "likelyMistakes": ["m"]}


def written(id, values=(1, 2, 3), fits=True):
    graphic = {"values": list(values), "target": 3, "algorithm": "binary", "allowUnsorted": False}
    return {"ideaId": id, "title": id, "explanation": "Look in the middle.", "graphic": graphic if fits else None,
            "noGraphicReason": "" if fits else "it is about memory",
            "question": {"prompt": "How many checks?", "options": [
                {"text": "2", "correct": True, "feedback": "Yes."}, {"text": "3", "correct": False, "feedback": "No."}]}}


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "lec"
    folder.mkdir()
    save(folder / "sources.json", RECORD)
    save(folder / "plan.json", {"ideas": [planned("halving"), planned("memory")]})
    save_details(folder, title="Search", credit="A. Teacher", licence="CC BY 4.0", url="https://example.org/v")
    return folder


def save(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_lesson_is_valid_and_credits_the_lecture(folder):
    save(folder / "write-lesson.json", {"title": "T", "ideas": [written("halving"), written("memory", fits=False)]})
    write_lesson(folder, PretendModel(folder), 5)
    lesson = load(folder / "lesson.json")
    assert validate_lesson(lesson) == []
    video, notes = lesson["sources"]
    assert (video["title"], video["credit"], video["licence"]) == ("Search", "A. Teacher", "CC BY 4.0")
    assert video["url"] == "https://example.org/v" and "url" not in notes
    assert lesson["ideas"][0]["sourceRefs"] == [{"sourceId": "video", "startSeconds": 0}, {"sourceId": "notes", "page": 2}]
    # The idea with no fitting graphic is left out and reported.
    assert [i["id"] for i in lesson["ideas"]] == ["halving"]
    assert "it is about memory" in load(folder / "dropped.json")[0]["reason"]


def test_validator_errors_are_sent_back_once(folder):
    save(folder / "write-lesson.json", {"title": "T", "ideas": [written("halving", values=(3, 1, 2))]})
    save(folder / "fix-lesson.json", {"title": "T", "ideas": [written("halving")]})
    model = PretendModel(folder)
    write_lesson(folder, model, 5)
    assert "values must be sorted" in model.requests[1]["text"]
    assert load(folder / "lesson.json")["ideas"][0]["graphic"]["data"]["values"] == [1, 2, 3]


def test_still_wrong_after_one_fix_fails_without_writing_a_lesson(folder):
    bad = {"title": "T", "ideas": [written("halving", values=(3, 1, 2))]}
    save(folder / "write-lesson.json", bad)
    save(folder / "fix-lesson.json", bad)
    with pytest.raises(MakerError, match="after one fix"):
        write_lesson(folder, PretendModel(folder), 5)
    assert not (folder / "lesson.json").exists()


def test_no_fitting_idea_fails_clearly(folder):
    save(folder / "write-lesson.json", {"title": "T", "ideas": [written("halving", fits=False)]})
    with pytest.raises(MakerError, match="No idea in this lecture fits"):
        write_lesson(folder, PretendModel(folder), 5)


def test_ideas_the_plan_does_not_have_are_ignored():
    lesson, dropped = build_lesson("lec", {"title": "T", "ideas": [written("invented")]},
                                   {"ideas": [planned("halving")]}, RECORD, {})
    assert lesson["ideas"] == [] and dropped[0]["reason"] == "the model did not write it"


def test_refs_are_not_repeated():
    assert source_refs(["still-000", "transcript-000"], CHUNKS) == [{"sourceId": "video", "startSeconds": 0}]


def test_option_order_is_mixed_but_steady():
    options = [{"text": t} for t in "abcd"]
    assert option_order("x", options) == option_order("x", options[::-1])
    firsts = {option_order(str(n), options)[0]["text"] for n in range(40)}
    assert firsts == set("abcd")


def test_changing_the_licence_updates_a_written_lesson(folder):
    save(folder / "write-lesson.json", {"title": "T", "ideas": [written("halving")]})
    write_lesson(folder, PretendModel(folder), 5)
    save_details(folder, licence="CC0")
    assert {s["licence"] for s in load(folder / "lesson.json")["sources"]} == {"CC0"}
    with pytest.raises(MakerError, match="must start with http"):
        save_details(folder, url="javascript:alert(1)")
