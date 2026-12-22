"""Turn a lecture video into a transcript with times, on this computer.

Usage:
    python -m maker.transcribe path/to/lecture.mp4 [--id lecture-id] [--model base] [--language en]

Steps:
  1. Check that ffmpeg is installed and that the video has sound.
  2. Extract the audio with ffmpeg (mono, 16 kHz: what Whisper expects).
  3. Transcribe it with the open-source Whisper package, running locally.
  4. Save work/<lecture-id>/transcript.json: segments with start, end and text.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from maker.settings import WORK_ROOT, load_settings
from maker.video import MakerError, check_lecture_id, check_tools, lecture_id_from_path, run

SILENT_BELOW_DB = -50.0  # loudest point quieter than this counts as no sound


# --- small pure helpers (easy to test) ---

def parse_max_volume(ffmpeg_output):
    """Read the loudest point (dB) from ffmpeg's volumedetect output, or None."""
    match = re.search(r"max_volume:\s*(-?inf|-?\d+(?:\.\d+)?) dB", ffmpeg_output)
    if not match:
        return None
    return float(match.group(1))  # float() understands "-inf"


def to_segments(whisper_result):
    """Keep only what the lesson needs from Whisper's result: start, end, text."""
    segments = []
    for seg in whisper_result.get("segments", []):
        text = seg["text"].strip()
        if not text:
            continue
        segments.append({
            "id": len(segments),
            "start": round(float(seg["start"]), 2),
            "end": round(float(seg["end"]), 2),
            "text": text,
        })
    return segments


# --- ffmpeg ---

def count_audio_streams(video):
    result = run(["ffprobe", "-v", "error", "-select_streams", "a",
                  "-show_entries", "stream=index", "-of", "csv=p=0", str(video)])
    if result.returncode != 0:
        last_line = (result.stderr.strip().splitlines() or ["(no message)"])[-1]
        raise MakerError(f"ffprobe could not read {video.name}. Is it a video file? It said: {last_line}")
    return len([line for line in result.stdout.splitlines() if line.strip()])


def measure_max_volume(video):
    result = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
                  "-vn", "-af", "volumedetect", "-f", "null", "-"])
    return parse_max_volume(result.stderr)


def check_has_sound(video):
    if count_audio_streams(video) == 0:
        raise MakerError(f"{video.name} has no audio track, so there is nothing to transcribe.")
    loudest = measure_max_volume(video)
    if loudest is None or loudest < SILENT_BELOW_DB:
        raise MakerError(
            f"{video.name} has an audio track, but it is silent (loudest point: {loudest} dB). "
            "Check that this is the right file."
        )


def extract_audio(video, wav):
    temp = wav.with_name(wav.stem + ".partial.wav")
    result = run(["ffmpeg", "-y", "-v", "error", "-i", str(video),
                  "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(temp)])
    if result.returncode != 0:
        raise MakerError(f"ffmpeg could not extract the audio: {result.stderr.strip()[-300:]}")
    temp.replace(wav)


# --- Whisper ---

def run_whisper(wav, model_size, language, word_timestamps=True):
    """Transcribe with the open-source Whisper package, on this computer."""
    try:
        import whisper
    except ImportError:
        raise MakerError("The Whisper package is not installed. Run: pip install -r requirements.txt")

    if model_size not in whisper.available_models():
        raise MakerError(
            f"'{model_size}' is not a Whisper model. Choose one of: {', '.join(whisper.available_models())}"
        )
    print(f"    loading the '{model_size}' model (downloaded once, then kept on this computer)")
    model = whisper.load_model(model_size)
    # fp16 only helps on a graphics card; on a CPU it just prints a warning.
    return model.transcribe(str(wav), language=language or None, fp16=False, verbose=False,
                            word_timestamps=word_timestamps)


# --- the whole command ---

def transcribe_video(video, lecture_id=None, model="base", language="", word_timestamps=True,
                     work_root=WORK_ROOT, transcriber=run_whisper):
    video = Path(video)
    if not video.is_file():
        raise MakerError(f"No such file: {video}")

    lecture_id = check_lecture_id(lecture_id or lecture_id_from_path(video))

    check_tools()
    print(f"Checking {video.name} has sound...")
    check_has_sound(video)

    out_dir = Path(work_root) / lecture_id
    out_dir.mkdir(parents=True, exist_ok=True)

    wav = out_dir / "audio.wav"
    print("1/3 Extracting the audio with ffmpeg...")
    extract_audio(video, wav)

    print(f"2/3 Transcribing with Whisper '{model}' on this computer (this can take a while)...")
    result = transcriber(wav, model, language, word_timestamps)
    segments = to_segments(result)
    if not segments:
        raise MakerError("Whisper found no speech in the audio.")

    transcript = {
        "lectureId": lecture_id,
        "video": video.name,
        "model": model,
        "language": result.get("language") or language or None,
        "wordTimestamps": word_timestamps,
        "segments": segments,
    }
    out = out_dir / "transcript.json"
    temp = out.with_name("transcript.partial.json")
    temp.write_text(json.dumps(transcript, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(out)

    minutes = segments[-1]["end"] / 60
    print(f"3/3 Saved {len(segments)} segments (about {minutes:.1f} minutes of speech) to {out}")
    return out


def main(argv=None):
    settings = load_settings().get("transcribe", {})
    parser = argparse.ArgumentParser(prog="python -m maker.transcribe", description=__doc__.splitlines()[0])
    parser.add_argument("video", help="the lecture video file")
    parser.add_argument("--id", help="lecture id for work/<id>/ (default: made from the file name)")
    parser.add_argument("--model", default=settings.get("model", "base"), help="Whisper model size")
    parser.add_argument("--language", default=settings.get("language", ""), help='e.g. "en"; empty = detect')
    args = parser.parse_args(argv)

    try:
        transcribe_video(args.video, args.id, args.model, args.language,
                         settings.get("word_timestamps", True))
    except MakerError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
