import json
import shutil
import subprocess
import wave

import pytest

from maker.transcribe import (
    MakerError,
    check_tools,
    lecture_id_from_path,
    main,
    parse_max_volume,
    to_segments,
    transcribe_video,
)

has_ffmpeg = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not has_ffmpeg, reason="ffmpeg is not installed")


# --- pure helpers ---

def test_lecture_id_from_file_name():
    assert lecture_id_from_path("videos/Lecture 3 - Binary Search.mp4") == "lecture-3-binary-search"
    assert lecture_id_from_path("CS50_week3.MKV") == "cs50-week3"
    assert lecture_id_from_path("###.mp4") == "lecture"


def test_parse_max_volume():
    out = "[Parsed_volumedetect_0 @ 000001] mean_volume: -20.1 dB\n[Parsed_volumedetect_0 @ 000001] max_volume: -3.2 dB\n"
    assert parse_max_volume(out) == -3.2
    assert parse_max_volume("max_volume: 0.0 dB") == 0.0
    assert parse_max_volume("max_volume: -inf dB") == float("-inf")
    assert parse_max_volume("no audio here") is None


def test_to_segments_keeps_times_and_text():
    result = {
        "language": "en",
        "segments": [
            {"id": 0, "start": 0.0, "end": 4.123, "text": " Today we search a list.", "tokens": [1, 2]},
            {"id": 1, "start": 4.123, "end": 5.0, "text": "   "},
            {"id": 2, "start": 5.0, "end": 9.876, "text": " Halve it each time. "},
        ],
    }
    assert to_segments(result) == [
        {"id": 0, "start": 0.0, "end": 4.12, "text": "Today we search a list."},
        {"id": 1, "start": 5.0, "end": 9.88, "text": "Halve it each time."},
    ]


def test_to_segments_with_nothing():
    assert to_segments({"segments": []}) == []


# --- clear messages ---

def test_missing_ffmpeg_says_how_to_install():
    with pytest.raises(MakerError, match="(?s)ffmpeg and ffprobe not found.*winget install"):
        check_tools(which=lambda name: None)


def test_missing_video(tmp_path):
    with pytest.raises(MakerError, match="No such file"):
        transcribe_video(tmp_path / "nope.mp4", work_root=tmp_path)


def test_bad_lecture_id(tmp_path):
    video = tmp_path / "a.mp4"
    video.write_bytes(b"x")
    with pytest.raises(MakerError, match="not a valid lecture id"):
        transcribe_video(video, lecture_id="../escape", work_root=tmp_path)


def test_command_prints_error_and_fails(tmp_path, capsys):
    assert main([str(tmp_path / "nope.mp4")]) == 1
    assert "error: No such file" in capsys.readouterr().out


# --- with real ffmpeg, on tiny generated clips ---

def make_clip(path, audio):
    """A 2-second test video. audio: 'tone', 'silent' or None (no audio track)."""
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=5:duration=2"]
    if audio == "tone":
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:duration=2"]
    elif audio == "silent":
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=2"]
    cmd += ["-shortest", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True)
    return path


def fake_whisper(wav, model, language, word_timestamps):
    """Stands in for Whisper so the test is fast and needs no model."""
    assert wav.exists()
    return {"language": "en", "segments": [{"start": 0.0, "end": 2.0, "text": " A beep. "}]}


@needs_ffmpeg
def test_whole_command_with_a_tone(tmp_path):
    video = make_clip(tmp_path / "My Lecture.mp4", "tone")
    out = transcribe_video(video, model="base", work_root=tmp_path / "work", transcriber=fake_whisper)

    assert out == tmp_path / "work" / "my-lecture" / "transcript.json"
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data == {
        "lectureId": "my-lecture",
        "video": "My Lecture.mp4",
        "model": "base",
        "language": "en",
        "wordTimestamps": True,
        "segments": [{"id": 0, "start": 0.0, "end": 2.0, "text": "A beep."}],
    }

    # The extracted audio is what Whisper expects: mono, 16 kHz.
    with wave.open(str(out.parent / "audio.wav")) as w:
        assert w.getnchannels() == 1
        assert w.getframerate() == 16000
        assert 1.9 < w.getnframes() / 16000 < 2.1
    assert not list(out.parent.glob("*.partial.*"))  # no half-written files left


@needs_ffmpeg
def test_video_without_audio_track(tmp_path):
    video = make_clip(tmp_path / "mute.mp4", None)
    with pytest.raises(MakerError, match="has no audio track"):
        transcribe_video(video, work_root=tmp_path / "work", transcriber=fake_whisper)


@needs_ffmpeg
def test_video_with_silent_audio(tmp_path):
    video = make_clip(tmp_path / "quiet.mp4", "silent")
    with pytest.raises(MakerError, match="it is silent"):
        transcribe_video(video, work_root=tmp_path / "work", transcriber=fake_whisper)


@needs_ffmpeg
def test_not_a_video(tmp_path):
    fake = tmp_path / "notes.mp4"
    fake.write_text("this is not a video")
    with pytest.raises(MakerError, match="ffprobe could not read notes.mp4"):
        transcribe_video(fake, work_root=tmp_path / "work", transcriber=fake_whisper)


@needs_ffmpeg
def test_no_speech_found(tmp_path):
    video = make_clip(tmp_path / "tone.mp4", "tone")
    with pytest.raises(MakerError, match="no speech"):
        transcribe_video(video, work_root=tmp_path / "work",
                         transcriber=lambda wav, m, lang, wt: {"segments": []})
