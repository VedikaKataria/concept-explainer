import json
import shutil
import subprocess

import numpy as np
import pytest

from maker.stills import choose_stills, extract_stills, frame_difference, is_blank
from maker.video import MakerError

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")

H, W = 36, 64


def slide(seed):
    """A made-up slide: a random pattern, different for each seed."""
    return np.random.default_rng(seed).integers(0, 256, (H, W), dtype=np.uint8)


def with_person(frame, x):
    """Draw a dark 'person', 20 wide and 18 tall (about 16% of the picture), at column x."""
    f = frame.copy()
    f[H - 18:, x:x + 20] = 0
    return f


def timeline(*frames, interval=2):
    return [(i * interval, f) for i, f in enumerate(frames)]


def times(chosen):
    return [c["time"] for c in chosen]


A, B = slide(1), slide(2)


def test_difference_of_same_and_different_pictures():
    assert frame_difference(A, A) == 0.0
    assert frame_difference(A, B) > 0.5
    assert 0.1 < frame_difference(A, with_person(A, 0)) < 0.2


def test_blank_frame():
    assert is_blank(np.zeros((H, W), dtype=np.uint8))
    assert not is_blank(A)


def test_one_slide_gives_one_still():
    chosen = choose_stills(timeline(A, A, A, A, A))
    assert times(chosen) == [0]
    assert chosen[0]["frame_time"] == 4  # saved once calm for 3 frames


def test_slide_change_gives_a_still_dated_when_it_appeared():
    assert times(choose_stills(timeline(A, A, A, A, B, B, B, B))) == [0, 8]


def test_a_slide_shown_too_briefly_is_skipped():
    # B is on screen for only 2 frames, never settling.
    assert times(choose_stills(timeline(A, A, A, B, B, A, A, A))) == [0]


def test_walk_past_does_not_make_a_slide_look_later():
    walk = [with_person(B, 0), with_person(B, 22), with_person(B, 44)]
    frames = timeline(A, A, A, B, B, *walk, B, B, B)
    assert times(choose_stills(frames)) == [0, 6]  # B appeared at 6, before the walk


def test_lecturer_walking_past_gives_no_still():
    frames = timeline(A, A, A, A, with_person(A, 0), with_person(A, 22), with_person(A, 44), A, A, A)
    assert times(choose_stills(frames)) == [0]


def test_lecturer_standing_still_is_a_known_failure_but_leaving_adds_nothing():
    # Standing in front of the slide for 8 s does look like a new picture.
    stand = with_person(A, 22)
    frames = timeline(A, A, A, stand, stand, stand, stand, A, A, A, A)
    assert times(choose_stills(frames)) == [0, 6]  # the extra still has the person in it
    # ...and when they leave, the slide matches the first still, so no third copy.


def test_compression_noise_gives_no_new_still():
    rng = np.random.default_rng(0)
    noisy = [np.clip(A.astype(int) + rng.integers(-10, 11, (H, W)), 0, 255).astype(np.uint8) for _ in range(10)]
    assert times(choose_stills(timeline(*noisy))) == [0]


def test_black_start_is_skipped():
    black = np.zeros((H, W), dtype=np.uint8)
    assert times(choose_stills(timeline(black, black, black, black, A, A, A))) == [8]


def test_going_back_to_an_earlier_slide_is_not_saved_again():
    assert times(choose_stills(timeline(A, A, A, B, B, B, A, A, A))) == [0, 6]


def board_being_written(steps, rows_per_step):
    """A board that gains a few rows of writing every frame."""
    frames, board = [], A.copy()
    for i in range(steps):
        board = board.copy()
        board[i * rows_per_step:(i + 1) * rows_per_step, :] = 255 - board[i * rows_per_step:(i + 1) * rows_per_step, :]
        frames.append(board)
    return frames


def test_board_filling_slowly_gets_new_stills():
    # With a 10% threshold, each frame changes 1 row of 36 (under 3%): always
    # "calm", but it adds up.
    frames = board_being_written(30, 1)
    chosen = choose_stills(timeline(*frames), change_threshold=0.10)
    assert len(chosen) >= 3
    assert all(c["change"] >= 0.10 for c in chosen[1:])


def test_max_gap_catches_small_changes():
    # Only 1 row changes, once: about 3% of the picture, under a 10% threshold.
    changed = A.copy()
    changed[0, :] = 255 - changed[0, :]
    frames = timeline(*([A] * 5 + [changed] * 30))
    assert times(choose_stills(frames, change_threshold=0.10)) == [0]
    with_gap = choose_stills(frames, change_threshold=0.10, max_gap_seconds=30)
    assert len(with_gap) == 2
    assert with_gap[1]["frame_time"] >= 30  # saved once the gap is due...
    assert with_gap[1]["time"] == 10  # ...but dated when the change happened


def test_max_gap_with_default_threshold_catches_one_chalk_line():
    # Under 1% of the picture changes (one short line): below the 2% threshold,
    # but max gap only needs 0.5%.
    line = A.copy()
    line[0, :20] = 255 - line[0, :20]
    frames = timeline(*([A] * 5 + [line] * 15))
    assert len(choose_stills(frames)) == 1
    assert len(choose_stills(frames, max_gap_seconds=20)) == 2


def test_threshold_is_a_setting():
    half = A.copy()
    half[:, :8] = 255 - half[:, :8]  # 8 of 64 columns, about 12%
    frames = timeline(A, A, A, half, half, half)
    assert len(choose_stills(frames, change_threshold=0.10)) == 2
    assert len(choose_stills(frames, change_threshold=0.20)) == 1


def test_missing_video(tmp_path):
    with pytest.raises(MakerError, match="No such file"):
        extract_stills(tmp_path / "nope.mp4", work_root=tmp_path)


@needs_ffmpeg
def test_real_video_with_three_slides(tmp_path):
    video = tmp_path / "Three Slides.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", "smptebars=size=320x180:rate=10:duration=8",
        "-f", "lavfi", "-i", "rgbtestsrc=size=320x180:rate=10:duration=8",
        # (not testsrc: it is animated, so it never settles, like a video playing in a lecture)
        "-f", "lavfi", "-i", "color=c=0x336699:size=320x180:rate=10:duration=8,drawgrid=w=40:h=30:t=4:c=white",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1[v]", "-map", "[v]",
        "-pix_fmt", "yuv420p", str(video)], check=True)

    out = extract_stills(video, work_root=tmp_path / "work")
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["lectureId"] == "three-slides"
    assert [s["time"] for s in data["stills"]] == [0, 8, 16]
    for s in data["stills"]:
        assert (out.parent / s["file"]).stat().st_size > 1000
    assert not list(out.parent.glob("*.partial.*"))

    # Running again replaces the stills rather than piling up more.
    extract_stills(video, work_root=tmp_path / "work")
    assert len(list((out.parent / "stills").glob("*.jpg"))) == 3


@needs_ffmpeg
def test_a_picture_that_never_settles_gives_no_stills_but_does_not_stop_the_job(tmp_path, capsys):
    video = tmp_path / "moving.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=black:size=160x90:rate=5:duration=8",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    out = extract_stills(video, work_root=tmp_path / "work")
    assert json.loads(out.read_text(encoding="utf-8"))["stills"] == []
    assert "no stills were saved" in capsys.readouterr().out
