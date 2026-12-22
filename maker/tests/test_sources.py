import json

import pytest

from maker.chunk import describe, find_chunk, list_chunks, main as chunk_main
from maker.notes import clean_text, is_readable, read_notes
from maker.sources import build_sources, combine, format_time, pack_segments, pack_text
from maker.video import MakerError
from tests.make_pdf import make_pdf


# --- notes ---

def test_clean_text_joins_lines_and_split_words():
    assert clean_text("Binary sea-\nrch halves\n  the list.\n") == "Binary search halves the list."


def test_readable_needs_some_letters():
    assert is_readable("Linear search checks each box in turn.")
    assert not is_readable("")
    assert not is_readable("Fig. 2   3 4")


def test_notes_pdf_page_by_page_with_a_blank_page(tmp_path, capsys):
    pdf = make_pdf(tmp_path / "Search Notes.pdf", [
        ["Searching a list.", "Linear search checks each box in turn."],
        [],  # e.g. a scanned picture: no text
        ["Binary search needs a sorted list.", "Each check rules out half."],
    ])
    out = read_notes(pdf, "dsa-3", work_root=tmp_path / "work")
    data = json.loads(out.read_text(encoding="utf-8"))

    assert "warning: page 2 has no readable text" in capsys.readouterr().out
    assert data["pageCount"] == 3
    assert data["unreadablePages"] == [2]
    assert [p["page"] for p in data["pages"]] == [1, 3]
    assert data["pages"][1]["text"] == "Binary search needs a sorted list. Each check rules out half."


def test_notes_with_no_readable_page_at_all(tmp_path):
    pdf = make_pdf(tmp_path / "scan.pdf", [[], []])
    with pytest.raises(MakerError, match="needs OCR"):
        read_notes(pdf, "dsa-3", work_root=tmp_path / "work")


def test_not_a_pdf(tmp_path):
    fake = tmp_path / "notes.pdf"
    fake.write_text("hello")
    with pytest.raises(MakerError, match="could not be read as a PDF"):
        read_notes(fake, "dsa-3", work_root=tmp_path / "work")


# --- packing ---

def seg(start, end, words):
    return {"start": start, "end": end, "text": " ".join(["word"] * words)}


def test_pack_segments_by_words():
    groups = pack_segments([seg(0, 5, 30), seg(5, 10, 30), seg(10, 15, 30)], max_words=80)
    assert [len(g) for g in groups] == [2, 1]


def test_pack_segments_by_length():
    groups = pack_segments([seg(0, 20, 5), seg(20, 40, 5), seg(40, 60, 5)], max_seconds=45)
    assert [len(g) for g in groups] == [2, 1]


def test_one_long_segment_stands_alone():
    assert [len(g) for g in pack_segments([seg(0, 60, 200)])] == [1]


def test_pack_text_breaks_between_sentences():
    text = "One two three. Four five six. Seven eight."
    assert pack_text(text, max_words=6) == ["One two three. Four five six.", "Seven eight."]


def test_pack_text_cuts_a_very_long_sentence():
    pieces = pack_text(" ".join(["w"] * 25), max_words=10)
    assert [len(p.split()) for p in pieces] == [10, 10, 5]


def test_pack_text_keeps_every_word():
    text = "A b c. " * 40
    assert " ".join(pack_text(text, max_words=7)).split() == text.split()


def test_format_time():
    assert format_time(65.9) == "1:05"
    assert format_time(3725) == "1:02:05"


# --- combining ---

TRANSCRIPT = {
    "lectureId": "dsa-3", "video": "Lecture 3.mp4",
    "segments": [
        {"id": 0, "start": 1.0, "end": 4.0, "text": "Today we search a list."},
        {"id": 1, "start": 4.5, "end": 9.0, "text": "First, one box at a time."},
        {"id": 2, "start": 60.0, "end": 64.0, "text": "Now halve a sorted list."},
    ],
}
STILLS = {"lectureId": "dsa-3", "video": "Lecture 3.mp4",
          "stills": [{"id": "still-000", "time": 0, "file": "stills/still-000.jpg", "change": 1.0},
                     {"id": "still-001", "time": 60, "file": "stills/still-001.jpg", "change": 0.05}]}
NOTES = {"lectureId": "dsa-3", "file": "notes.pdf", "pageCount": 2, "unreadablePages": [],
         "pages": [{"page": 2, "text": "Binary search needs a sorted list."}]}


def test_build_sources_combines_everything_in_order():
    record, warnings = build_sources("dsa-3", TRANSCRIPT, STILLS, NOTES)
    assert warnings == []
    assert record["sources"] == [
        {"id": "video", "kind": "video", "title": "Lecture 3", "file": "Lecture 3.mp4"},
        {"id": "notes", "kind": "notes", "title": "notes", "file": "notes.pdf"},
    ]
    assert [c["id"] for c in record["chunks"]] == [
        "still-000", "transcript-000", "still-001", "transcript-001", "notes-p2-1"]
    first = record["chunks"][1]
    assert first == {"id": "transcript-000", "sourceId": "video", "kind": "transcript",
                     "start": 1.0, "end": 9.0, "text": "Today we search a list. First, one box at a time."}
    assert record["chunks"][4]["page"] == 2


def test_chunk_ids_are_unique():
    record, _ = build_sources("dsa-3", TRANSCRIPT, STILLS, NOTES)
    ids = [c["id"] for c in record["chunks"]]
    assert len(ids) == len(set(ids))


def test_every_chunk_has_text_or_image_and_time_or_page():
    record, _ = build_sources("dsa-3", TRANSCRIPT, STILLS, NOTES)
    for c in record["chunks"]:
        assert ("text" in c) != ("image" in c)
        assert ("start" in c) or ("time" in c) or ("page" in c)
        assert c["sourceId"] in {s["id"] for s in record["sources"]}


def test_notes_only():
    record, _ = build_sources("dsa-3", notes=NOTES)
    assert [s["id"] for s in record["sources"]] == ["notes"]


def test_different_videos_give_a_warning():
    other = dict(STILLS, video="Other.mp4")
    _, warnings = build_sources("dsa-3", TRANSCRIPT, other)
    assert "different videos" in warnings[0]


def write_inputs(folder):
    folder.mkdir(parents=True)
    for name, data in (("transcript", TRANSCRIPT), ("stills", STILLS), ("notes", NOTES)):
        (folder / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")


def test_combine_writes_sources_json(tmp_path):
    write_inputs(tmp_path / "dsa-3")
    out = combine("dsa-3", work_root=tmp_path)
    assert len(json.loads(out.read_text(encoding="utf-8"))["chunks"]) == 5
    assert not list(out.parent.glob("*.partial.*"))


def test_combine_with_nothing(tmp_path):
    with pytest.raises(MakerError, match="Nothing to combine"):
        combine("dsa-3", work_root=tmp_path)


# --- looking up a chunk ---

def test_describe_says_where_each_chunk_came_from(tmp_path):
    record, _ = build_sources("dsa-3", TRANSCRIPT, STILLS, NOTES)
    spoken = describe(find_chunk(record, "transcript-001"), record, tmp_path)
    assert 'from: video "Lecture 3.mp4", 1:00 to 1:04 (spoken)' in spoken
    assert "Now halve a sorted list." in spoken

    picture = describe(find_chunk(record, "still-001"), record, tmp_path)
    assert 'picture at 1:00' in picture
    assert "still-001.jpg" in picture

    notes = describe(find_chunk(record, "notes-p2-1"), record, tmp_path)
    assert 'from: notes "notes.pdf", page 2' in notes


def test_unknown_chunk_suggests_close_ids():
    record, _ = build_sources("dsa-3", TRANSCRIPT, STILLS, NOTES)
    with pytest.raises(MakerError, match="Did you mean: transcript-001"):
        find_chunk(record, "transcript-01")


def test_list_chunks_shows_every_id():
    record, _ = build_sources("dsa-3", TRANSCRIPT, STILLS, NOTES)
    listing = list_chunks(record)
    assert all(c["id"] in listing for c in record["chunks"])


def test_chunk_command_without_sources_json(capsys):
    assert chunk_main(["no-such-lecture-xyz", "still-000"]) == 1
    assert "Run: python -m maker.sources no-such-lecture-xyz" in capsys.readouterr().out
