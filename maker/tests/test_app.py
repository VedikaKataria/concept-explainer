import http.client
import io
import json
import threading
import time

import pytest

from maker.app import Lectures, make_server
from maker.check import check_lesson
from maker.files import write_json_atomic
from maker.model import PretendModel
from maker.publish import publish, reasons_not_to_publish
from maker.run import run_job
from maker.video import MakerError
from test_check import LESSON, RECORD, perfect_reply

SETTINGS = {"app": {"port": 0, "max_video_mb": 1, "max_notes_mb": 1}}
ESTIMATE = {"model": "m", "images": 0, "inputTokens": 10, "maxCalls": 2, "maxOutputTokensPerCall": 5, "mostDollars": 0.1}


def pretend_maker(video, notes, lecture_id, settings, approve, work_root):
    """Makes the saved lesson, after asking for a yes like the real one."""
    folder = work_root / lecture_id

    def write():
        if not approve(ESTIMATE):
            raise MakerError("Not approved")
        write_json_atomic(folder / "lesson.json", {**LESSON, "id": lecture_id})
        write_json_atomic(folder / "sources.json", RECORD)

    def check():
        write_json_atomic(folder / "check-lesson.json", perfect_reply())
        check_lesson(folder, PretendModel(folder), 5)
    run_job(lecture_id, [
        {"name": "write", "parts": {}, "action": write, "outputs": [folder / "lesson.json"]},
        {"name": "check", "parts": {}, "action": check, "outputs": [folder / "check.json"]}], work_root)


@pytest.fixture
def lectures(tmp_path):
    (tmp_path / "site").mkdir()
    return Lectures(SETTINGS, tmp_path / "work", tmp_path / "site", pretend_maker)


def upload(lectures, lecture_id, kind="video", extension=".mp4", data=b"video"):
    lectures.save_upload(lecture_id, kind, extension, io.BytesIO(data), len(data))


def wait_until(test):
    end = time.time() + 5
    while not test():
        assert time.time() < end, "waited too long"
        time.sleep(0.01)


def make(lectures, yes=True, **details):
    lecture_id = lectures.create({"title": "My Lecture", **details})
    upload(lectures, lecture_id)
    lectures.start(lecture_id)
    wait_until(lambda: lectures.question)
    assert "at most 2 calls" in lectures.state(lecture_id)["question"]
    lectures.reply_to_question(lecture_id, yes)
    wait_until(lambda: not lectures.running)
    return lecture_id


def test_from_upload_to_published_to_deleted(lectures, tmp_path):
    lecture_id = make(lectures)
    state = lectures.state(lecture_id)
    assert state["finished"] and state["notPublishable"] == ["the licence is not filled in"]
    with pytest.raises(MakerError, match="licence is not filled in"):
        lectures.publish(lecture_id)

    lectures.change_details(lecture_id, {"licence": "CC BY 4.0"})
    lectures.publish(lecture_id)
    assert json.loads((tmp_path / "site" / "my-lecture.json").read_text(encoding="utf-8"))["sources"][0]["licence"]

    lectures.delete(lecture_id)
    assert not (tmp_path / "work" / lecture_id).exists()
    assert lectures.all() == []


def test_saying_no_stops_the_job_and_it_can_be_started_again(lectures):
    lecture_id = make(lectures, yes=False)
    assert lectures.state(lecture_id)["steps"][0] | {"startedAt": 0, "finishedAt": 0} == {
        "name": "write", "state": "failed", "error": "Not approved", "startedAt": 0, "finishedAt": 0}
    lectures.start(lecture_id)
    wait_until(lambda: lectures.question)
    for refused in (lambda: lectures.delete(lecture_id), lambda: lectures.start(lecture_id),
                    lambda: upload(lectures, lecture_id)):
        with pytest.raises(MakerError):
            refused()
    lectures.reply_to_question(lecture_id, True)
    wait_until(lambda: not lectures.running)
    assert lectures.state(lecture_id)["finished"]


def test_folder_names_come_from_the_title_and_never_clash(lectures, tmp_path):
    (tmp_path / "site" / "a-b.json").write_text("{}")
    assert lectures.create({"title": "../../A  B"}) == "a-b-2"
    assert lectures.create({"title": "A b"}) == "a-b-3"
    assert lectures.create({"title": "日本"}) == "lecture"
    with pytest.raises(MakerError):
        lectures.create({"title": " "})
    for bad in ("..", "../site", "nope"):
        with pytest.raises(MakerError):
            lectures.delete(bad)


@pytest.mark.parametrize("kind,extension,data", [
    ("video", ".exe", b"x"), ("video", "./../x.mp4", b"x"), ("video", ".mp4", b""), ("video", ".mp4", b"x" * 1_100_000),
    ("notes", ".docx", b"%PDF-"), ("notes", ".pdf", b"not a pdf")])
def test_bad_uploads_are_refused_and_leave_nothing(lectures, tmp_path, kind, extension, data):
    lecture_id = lectures.create({"title": "t"})
    with pytest.raises(MakerError):
        upload(lectures, lecture_id, kind, extension, data)
    assert list((tmp_path / "work").rglob("*.*")) == [tmp_path / "work" / "t" / "lecture.json"]


def test_a_cut_off_upload_is_refused(lectures):
    lecture_id = lectures.create({"title": "t"})
    with pytest.raises(MakerError, match="cut off"):
        lectures.save_upload(lecture_id, "video", ".mp4", io.BytesIO(b"half"), 100)


def test_a_step_left_running_by_a_closed_app_shows_as_stopped(lectures, tmp_path):
    lecture_id = lectures.create({"title": "t"})
    write_json_atomic(tmp_path / "work" / "t" / "job.json", {"steps": [{"name": "stills", "state": "running"}]})
    assert lectures.state(lecture_id)["steps"][0]["error"] == "the app was closed"


def test_publish_refuses_a_lesson_changed_after_its_check(lectures, tmp_path):
    lecture_id = make(lectures, licence="CC BY 4.0")
    folder = tmp_path / "work" / lecture_id
    lectures.change_details(lecture_id, {"licence": "CC BY 4.0"})
    assert reasons_not_to_publish(folder) == []
    lesson = json.loads((folder / "lesson.json").read_text(encoding="utf-8"))
    lesson["ideas"][0]["title"] = "Changed"
    write_json_atomic(folder / "lesson.json", lesson)
    assert reasons_not_to_publish(folder) == ["the lesson changed after it was checked"]


def test_publish_does_not_overwrite_another_lesson_unasked(lectures, tmp_path):
    lecture_id = make(lectures)
    lectures.change_details(lecture_id, {"licence": "CC BY 4.0"})
    (tmp_path / "site" / f"{lecture_id}.json").write_text("{}")
    with pytest.raises(MakerError, match="already on the site"):
        publish(lecture_id, False, tmp_path / "work", tmp_path / "site")
    publish(lecture_id, True, tmp_path / "work", tmp_path / "site")


# --- over real HTTP ---

@pytest.fixture
def ask(lectures):
    server = make_server(lectures, 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def request(method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request(method, path, body, {"X-Concept-Maker": "1", **(headers or {})})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data
    yield request
    assert server.server_address[0] == "127.0.0.1"
    server.shutdown()
    server.server_close()


def test_http_upload_and_state(ask):
    status, data = ask("POST", "/api/lectures", json.dumps({"title": "Over HTTP"}))
    assert (status, json.loads(data)) == (200, {"id": "over-http"})
    assert ask("PUT", "/api/lectures/over-http/video/mp4", b"video bytes")[0] == 200
    status, data = ask("GET", "/api/lectures/over-http")
    assert status == 200 and json.loads(data)["title"] == "Over HTTP"
    assert b"My lessons" in ask("GET", "/")[1]


def test_http_refuses_other_websites(ask):
    assert ask("POST", "/api/lectures", "{}", {"X-Concept-Maker": "0"})[0] == 403
    assert ask("GET", "/api/lectures", None, {"Host": "evil.example"})[0] == 403


@pytest.mark.parametrize("path", ["/maker/../maker/gemini.py", "/maker/%2e%2e/.env", "/maker/..%5c.env", "/../maker/.env",
                                  "/maker/C:/Windows/win.ini", "/api/lectures/..%2f..", "/lessons/..%2f.env.json"])
def test_http_never_serves_files_from_elsewhere(ask, path):
    assert ask("GET", path)[0] in (400, 404)


def test_http_bad_requests_are_explained(ask):
    assert ask("POST", "/api/lectures", "not json")[0] == 400
    assert ask("POST", "/api/lectures", "[]")[0] == 400
    assert ask("GET", "/api/nothing")[0] == 404
