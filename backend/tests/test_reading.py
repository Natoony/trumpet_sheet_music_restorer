"""Clefs, joined staves and pitches that only matter for instruments other than the trumpet."""

import asyncio
import xml.etree.ElementTree as ET

import cv2
import numpy as np
import pymupdf
import pytest
import soundfile

from app.audio.transcription import pitch_changes, transcribe_audio_file
from instruments import INSTRUMENTS
from oemer_patches import (
    classify_clef, count_beams, joined_rows, line_thickness, predict_page, touching_shapes, unread_staves, window_starts,
)
from restore_score import MAX_PAGES, load_input_pages
from score_builder import place_clef, read_page, settle_keys


def shape(*rows):
    """A drawing made of rows of # and ., each one four pixels wide and high."""
    return np.kron(np.array([[c == "#" for c in row] for row in rows]), np.ones((4, 4), bool))


@pytest.mark.parametrize("name,rows", [
    ("treble", ("..#", "..#", ".##", "##.", "###", "###", "##.")),
    ("c", ("#.##", "#..#", "#.#.", "##..", "#.#.", "#..#", "#.##")),
    ("bass", (".##.", "#..#", "...#", "..#.", ".#..")),
])
def test_clefs_are_named_from_their_shape(name, rows):
    assert classify_clef(shape(*rows)) == name


def test_no_clef_is_named_from_an_empty_box():
    assert classify_clef(np.zeros((20, 20))) is None


def test_staves_are_joined_only_where_barlines_cross_the_gap():
    ink = np.zeros((300, 400), bool)
    rows = [[(0, 400, top, top + 40)] for top in (20, 120, 220)]
    ink[20:160, [100, 101, 390, 391]] = True  # through the first two staves
    ink[220:260, [100, 101, 390, 391]] = True
    assert joined_rows(ink, rows) == {1}


def test_a_staff_that_was_not_read_is_counted_once():
    ink = np.zeros((600, 1000), bool)
    for top in (100, 400):
        for line in range(5):
            ink[top + 15 * line:top + 15 * line + 3, 50:950] = True
    ink[395:470, 480:520] = False  # the second staff is broken in the middle
    ink[250:252, 50:950] = True  # a lone line is no staff
    first, second = (50, 950, 100, 160), (50, 950, 400, 460)
    assert unread_staves(ink, [first]) == 1
    assert unread_staves(ink, [first, second]) == 0


def test_a_long_pdf_is_refused_before_any_page_is_drawn(tmp_path):
    document = pymupdf.open()
    for _ in range(MAX_PAGES + 1):
        document.new_page()
    document.save(tmp_path / "long.pdf")
    with pytest.raises(ValueError, match=f"has {MAX_PAGES + 1} pages"):
        load_input_pages(tmp_path / "long.pdf", tmp_path)
    assert not list(tmp_path.glob("*.png"))


def test_every_page_of_a_short_pdf_is_loaded(tmp_path):
    document = pymupdf.open()
    for _ in range(2):
        document.new_page(width=200, height=300)
    document.save(tmp_path / "short.pdf")
    pages = load_input_pages(tmp_path / "short.pdf", tmp_path, min_width=1200)
    assert [cv2.imread(str(page), cv2.IMREAD_GRAYSCALE).shape[1] for page in pages] == [1200] * 2


@pytest.mark.parametrize("name", ["huge.pdf", "narrow.png", "broken.pdf", "broken.png", "missing.png"])
def test_a_page_that_cannot_be_loaded_is_explained_without_server_paths(tmp_path, name):
    if name == "huge.pdf":
        document = pymupdf.open()
        document.new_page(width=14000, height=14000)
        document.save(tmp_path / name)
    elif name == "narrow.png":
        cv2.imwrite(str(tmp_path / name), np.zeros((3000, 2), np.uint8))
    elif name.startswith("broken"):
        (tmp_path / name).write_bytes(b"not a picture")
    with pytest.raises((ValueError, FileNotFoundError)) as error:
        load_input_pages(tmp_path / name, tmp_path)
    assert tmp_path.name not in str(error.value)


@pytest.mark.parametrize("length", [100, 256, 257, 1000])
def test_windows_cover_the_whole_page(length):
    covered = np.zeros(max(length, 256))
    for start in window_starts(length, 256, 192):
        covered[start:start + 256] = 1
    assert covered[:length].all()


def test_blank_paper_is_background_and_is_not_sent_to_the_model():
    page = np.full((600, 256, 3), 255, np.uint8)
    page[500:510, 50:60] = 0
    seen = []

    def model(part):
        seen.append(part)
        return np.eye(3, dtype=np.float32)[(part[..., 0] == 0) * 2]

    classes, _ = predict_page(page, model, 256, 3, 192)
    assert len(seen) == 1  # of 3 windows
    assert (classes == np.where(page[..., 0] == 0, 2, 0)).all()


def test_only_shapes_that_a_mark_touches_are_kept():
    shapes = np.array([[1, 1, 0, 1], [0, 0, 0, 1]])
    marks = np.array([[0, 1, 1, 0], [0, 0, 0, 0]])
    assert touching_shapes(shapes, marks).tolist() == [[1, 1, 0, 0], [0, 0, 0, 0]]


@pytest.mark.parametrize("beam,expected", [(0, 0), (10, 1)])
def test_thick_staff_lines_are_not_beams(beam, expected):
    ink = np.zeros((200, 200), bool)
    for y in range(60, 141, 20):
        ink[y:y + 6] = True  # lines as thick as a blurred photo makes them
    ink[92:112, 80:104] = True  # notehead
    ink[45:100, 102:105] = True  # stem
    ink[45:45 + beam, 102:160] = True
    assert line_thickness(ink) == 6
    assert count_beams(ink, (80, 92, 104, 112), 20, 6) == expected


def clef(sign, line, **attributes):
    element = ET.Element("clef", attributes)
    ET.SubElement(element, "sign").text = sign
    ET.SubElement(element, "line").text = str(line)
    return element


def test_a_tenor_clef_is_kept_for_a_cello_and_a_missing_clef_is_reported():
    notices = []
    cello = INSTRUMENTS["cello"]
    assert place_clef(clef("C", 4), "bass", cello, 1, notices.append) == ("tenor", 0)
    assert not notices
    guessed = clef("G", 2, **{"print-object": "no"})
    assert place_clef(guessed, "tenor", cello, 1, notices.append)[0] == "tenor"
    assert "no clef was found" in notices[0]


def test_a_key_that_only_one_reading_has_is_a_misreading():
    flat = [{"fifths": -3}] * 6 + [{"fifths": 1}] * 2
    asis = [{"fifths": 1}] * 8
    readings = [[dict(m) for m in reading] for reading in (flat, asis)]
    settle_keys(readings)
    assert {m["fifths"] for reading in readings for m in reading} == {1}

    unsettled = [[{"fifths": 1}], [{"fifths": 2}]]
    settle_keys(unsettled)
    assert unsettled == [[{"fifths": 1}], [{"fifths": 2}]]


def test_staves_that_were_left_out_are_reported(tmp_path):
    source = tmp_path / "page.musicxml"
    source.write_text(
        '<score-partwise><identification><miscellaneous><miscellaneous-field name="joined-staves">2'
        '</miscellaneous-field><miscellaneous-field name="lost-staves">1</miscellaneous-field></miscellaneous>'
        '</identification><part id="P1"><measure><attributes><divisions>1</divisions></attributes>'
        '<note><rest/><duration>4</duration></note></measure></part></score-partwise>', encoding="utf-8",
    )
    notices = []
    read_page(source, 1, INSTRUMENTS["concert"], lambda text, bar=None: notices.append(text))
    assert any("Only the top staff was kept" in text for text in notices)
    assert any("1 line(s) of music could not be read" in text for text in notices)


def test_a_slurred_change_of_pitch_is_found_and_a_wobble_is_not():
    midi = np.array([60] * 20 + [61] * 2 + [60] * 10 + [62] * 20)
    time = np.arange(len(midi)) / 100
    changes = pitch_changes(time, 440 * 2 ** ((midi - 69) / 12), np.ones(len(midi), bool))
    assert changes == [pytest.approx(0.32)]


@pytest.mark.parametrize("notes", [(31, 33, 36), (91, 93, 96)], ids=["tuba", "piccolo"])
def test_the_lowest_and_highest_instruments_are_heard(tmp_path, notes):
    rate, tones = 22050, []
    for midi in notes:
        t = np.arange(int(0.6 * rate)) / rate
        wave = sum(np.sin(2 * np.pi * 440 * 2 ** ((midi - 69) / 12) * k * t) / k for k in (1, 2, 3))
        tones.append(wave * np.minimum(1, np.minimum(t, t[::-1]) / 0.02) * 0.3)
    source = tmp_path / "tune.wav"
    soundfile.write(source, np.concatenate(tones), rate)
    result = asyncio.run(transcribe_audio_file(source, engine="auto"))
    assert [segment.midi_note for segment in result.segments] == list(notes)
