import json

import pytest

from maker.files import file_fingerprint, replace_file, write_json_atomic
from maker.run import run_job
from maker.video import MakerError


class PretendSteps:
    """Three steps that write a file each and remember how often they ran."""

    def __init__(self, folder):
        self.folder = folder
        self.ran = []
        self.settings = {"a": {"size": "small"}, "b": {"threshold": 0.02}, "c": {}}
        self.fail_in = None  # name of a step that should go wrong
        self.interrupt_in = None  # name of a step that "gets Ctrl+C"

    def action(self, name):
        def work():
            if name == self.fail_in:
                raise MakerError(f"{name} went wrong")
            if name == self.interrupt_in:
                raise KeyboardInterrupt
            self.ran.append(name)
            write_json_atomic(self.folder / f"{name}.json", {"made by": name})
        return work

    def steps(self):
        return [{"name": n, "parts": {"settings": self.settings[n]}, "action": self.action(n),
                 "outputs": [self.folder / f"{n}.json"]} for n in ("a", "b", "c")]


@pytest.fixture
def job(tmp_path):
    return PretendSteps(tmp_path / "lec")


def states(tmp_path):
    data = json.loads((tmp_path / "lec" / "job.json").read_text(encoding="utf-8"))
    return {s["name"]: s["state"] for s in data["steps"]}


def run(job, tmp_path):
    return run_job("lec", job.steps(), work_root=tmp_path)


def test_first_run_does_every_step(job, tmp_path):
    run(job, tmp_path)
    assert job.ran == ["a", "b", "c"]
    assert states(tmp_path) == {"a": "done", "b": "done", "c": "done"}


def test_second_run_skips_finished_steps(job, tmp_path):
    run(job, tmp_path)
    job.ran.clear()
    run(job, tmp_path)
    assert job.ran == []


def test_changed_setting_redoes_that_step_and_later_ones(job, tmp_path):
    run(job, tmp_path)
    job.ran.clear()
    job.settings["b"]["threshold"] = 0.05
    run(job, tmp_path)
    assert job.ran == ["b", "c"]


def test_changed_first_input_redoes_everything(job, tmp_path):
    run(job, tmp_path)
    job.ran.clear()
    job.settings["a"]["size"] = "base"
    run(job, tmp_path)
    assert job.ran == ["a", "b", "c"]


def test_deleted_output_redoes_that_step_and_later_ones(job, tmp_path):
    run(job, tmp_path)
    job.ran.clear()
    (tmp_path / "lec" / "b.json").unlink()
    run(job, tmp_path)
    assert job.ran == ["b", "c"]


def test_a_failed_step_is_recorded_and_the_next_run_carries_on(job, tmp_path):
    job.fail_in = "b"
    with pytest.raises(MakerError):
        run(job, tmp_path)
    assert states(tmp_path) == {"a": "done", "b": "failed", "c": "waiting"}
    data = json.loads((tmp_path / "lec" / "job.json").read_text(encoding="utf-8"))
    assert data["steps"][1]["error"] == "b went wrong"

    job.fail_in, job.ran = None, []
    run(job, tmp_path)
    assert job.ran == ["b", "c"]  # "a" is not done again
    assert states(tmp_path) == {"a": "done", "b": "done", "c": "done"}


def test_ctrl_c_is_recorded_and_the_next_run_carries_on(job, tmp_path):
    job.interrupt_in = "c"
    with pytest.raises(KeyboardInterrupt):
        run(job, tmp_path)
    data = json.loads((tmp_path / "lec" / "job.json").read_text(encoding="utf-8"))
    assert data["steps"][2] | {"startedAt": 0, "finishedAt": 0, "key": 0} == {
        "name": "c", "state": "failed", "error": "stopped with Ctrl+C", "startedAt": 0, "finishedAt": 0, "key": 0}

    job.interrupt_in, job.ran = None, []
    run(job, tmp_path)
    assert job.ran == ["c"]


def test_a_hard_crash_leaves_running_which_counts_as_not_done(job, tmp_path):
    run(job, tmp_path)
    path = tmp_path / "lec" / "job.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["steps"][1]["state"] = "running"  # as if the computer turned off during "b"
    path.write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "lec" / "b.partial.json").write_text('{"half": ')  # its half-written file

    job.ran.clear()
    run(job, tmp_path)
    assert job.ran == ["b", "c"]
    assert not (tmp_path / "lec" / "b.partial.json").exists()


def test_write_json_atomic_never_leaves_half_a_file(tmp_path):
    path = tmp_path / "data.json"
    write_json_atomic(path, {"version": 1})
    with pytest.raises(TypeError):
        write_json_atomic(path, {"version": 2, "bad": object()})  # cannot be written as JSON
    assert json.loads(path.read_text(encoding="utf-8")) == {"version": 1}  # old file intact
    assert list(tmp_path.iterdir()) == [path]


def test_file_fingerprint_changes_with_the_bytes(tmp_path):
    f = tmp_path / "video.mp4"
    f.write_bytes(b"one")
    first = file_fingerprint(f)
    assert file_fingerprint(f) == first
    f.write_bytes(b"two")
    assert file_fingerprint(f) != first


class LockedFile:
    """A file another program holds open for the first few tries."""

    def __init__(self, locked_tries):
        self.locked_tries, self.tries = locked_tries, 0

    def replace(self, path):
        self.tries += 1
        if self.tries <= self.locked_tries:
            raise PermissionError("in use")


def test_a_file_locked_for_a_moment_is_tried_again():
    waits = []
    replace_file(LockedFile(2), "x", sleep=waits.append)
    assert len(waits) == 2
    with pytest.raises(PermissionError):
        replace_file(LockedFile(99), "x", tries=3, sleep=waits.append)
