"""Clefs, joined staves and pitches that only matter for instruments other than the trumpet."""

import asyncio
import http.client
import json
import struct
import subprocess
import sys
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pymupdf
import pytest
import soundfile

import _copista_runner
import restore_score
from _copista_runner import (
    DIGITS, LETTERS, arranger_credit, bar_middles, check_dynamics, composer_name, drawn_slashes, drop_end_signs,
    fix_accidentals, group_sextuplets, mark_empty_bars, place_tempos, place_words, playing_words, read_lines, read_number,
    read_tempos, rehearsal_marks, settle_lengths, settle_voices, slashed_notes, subtitle, write_marks,
)
from app.audio.transcription import pitch_changes, transcribe_audio_file
from instruments import INSTRUMENTS
from oemer_patches import (
    classify_clef, count_beams, joined_rows, line_thickness, predict_page, touching_shapes, unread_staves, window_starts,
)
from restore_score import MAX_PAGES, flatten_staves, load_input_pages, with_arranger
from score_builder import build_score, place_clef, read_page, settle_keys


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
    assert any("1 line of music could not be read and is missing" in text for text in notices)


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


def staves(slope):
    page = np.full((900, 1200), 235, np.uint8)
    x = np.arange(1200)
    for top in (150, 400, 650):
        for line in range(5):
            y = (top + 14 * line + slope(x)).astype(int)
            page[y, x] = page[y + 1, x] = 30
    return page


@pytest.mark.parametrize("slope", [
    lambda x: 0.05 * x,
    lambda x: 20 * np.sin(x / 1200 * np.pi),
])
def test_bent_and_sloping_staves_are_made_level(slope):
    page = staves(slope)
    page[:, 700:] = page[:, 700:] * 0.6  # a shadow
    level = flatten_staves(page)
    top_line = [np.flatnonzero(level[:, x] < 160)[0] for x in range(60, 1141, 60)]
    assert max(top_line) - min(top_line) <= 2
    assert np.median(level[:, 800:]) > 240


@pytest.mark.parametrize("number", ["2", "8", "16"])
def test_the_number_over_a_long_rest_is_read(number):
    space = 16
    area = np.full((4 * space, 6 * space), 230, np.uint8)
    x = 48 - 11 * len(number)
    for digit in number:
        dots = np.unpackbits(np.frombuffer(bytes.fromhex(DIGITS[digit][0]), np.uint8)).reshape(24, 16)
        area[-28:, x:x + 20][cv2.resize(dots, (20, 28)) > 0] = 20
        x += 22
    assert read_number(area, space) == number


def test_blank_paper_has_no_number():
    assert read_number(np.full((64, 96), 230, np.uint8), 16) == ""


def test_only_printed_accidentals_change_a_note():
    """A flat lasts to the end of its bar, is held by a tie, and is not invented."""
    symbols, tokens = [], {}

    def add(kind, x, position, bar, heard=None, width=10):
        y = 100 - 5 * position
        box = (x - width / 2, y - 14, x + width / 2, y + 6) if kind == "accid_flat" else (x - width / 2, y - 5, x + width / 2, y + 5)
        symbols.append(SimpleNamespace(i=len(symbols), cls=kind, staff=0, bar=bar, box=box, cx=x, cy=(box[1] + box[3]) / 2))
        tokens[len(symbols) - 1] = {"real": {"p": 1.0}, "cls": {"v": kind}, "pos": {"v": position}, "alter": {"v": heard}}
        return tokens[len(symbols) - 1]

    invented = add("note_quarter", 20, 4, 0, heard=-1)
    add("accid_flat", 45, 2, 0)
    flat, again = add("note_quarter", 60, 2, 0), add("note_quarter", 90, 2, 0)
    tied, later = add("note_quarter", 130, 2, 1), add("note_quarter", 160, 2, 1, heard=-1)
    add("curve", 110, 3, 1, width=40)
    fix_accidentals(SimpleNamespace(
        layout=SimpleNamespace(syms=symbols, staves=[SimpleNamespace(sp=10, mid=100)]), tok=tokens))
    assert [n["alter"]["v"] for n in (invented, flat, again, tied, later)] == ["key", -1, -1, -1, "key"]


def test_a_tied_note_keeps_its_flat_and_unread_rests_are_reported(tmp_path):
    note = "<note><pitch><step>G</step>{}<octave>5</octave></pitch><duration>4</duration><tie type='{}'/></note>"
    path = tmp_path / "page.musicxml"
    path.write_text(
        "<score-partwise><identification><miscellaneous><miscellaneous-field name='uncounted-rests'>2"
        "</miscellaneous-field></miscellaneous></identification><part id='P1'>"
        f"<measure number='1'><attributes><divisions>1</divisions></attributes>{note.format('<alter>-1</alter>', 'start')}"
        f"</measure><measure number='2'>{note.format('', 'stop')}</measure></part></score-partwise>")
    notices = []
    first, second = read_page(path, 1, INSTRUMENTS["trumpet"], notices.append)
    assert first["notes"][0]["pitch"] == second["notes"][0]["pitch"] == ["G", -1, 5]
    assert "2 long rests" in notices[0]


@pytest.mark.parametrize("problem", ["stops", "cannot start", "writes half a file", "cannot level the page"])
@pytest.mark.parametrize("has_oemer", [True, False])
def test_oemer_reads_the_page_when_copista_cannot(tmp_path, monkeypatch, problem, has_oemer):
    page = tmp_path / "page.png"
    cv2.imwrite(str(page), staves(lambda x: 0 * x))

    def read(image, folder, engine, audiveris):
        if engine == "oemer":
            return [engine]
        if problem == "stops":
            raise RuntimeError("no")
        if problem == "cannot start":
            raise PermissionError("no")
        half = tmp_path / "half.musicxml"
        half.write_text("<score-partwise><part>")
        return [half]

    def level(image):
        if problem == "cannot level the page":
            raise cv2.error("out of memory")
        return image

    monkeypatch.setattr(restore_score, "run_omr_on_page", read)
    monkeypatch.setattr(restore_score, "flatten_staves", level)
    monkeypatch.setattr(restore_score, "oemer_installed", lambda: has_oemer)
    scan = lambda: restore_score.read_page_with_omr(
        page, page, tmp_path, 0, False, False, False, "copista", "audiveris", False)
    if has_oemer:
        assert scan() == ["oemer"]
    else:  # nothing is installed in the middle of a scan
        with pytest.raises(restore_score.CannotRead):
            scan()


def test_a_page_is_read_without_its_words_when_their_download_breaks_off(tmp_path, monkeypatch):
    def breaks_off(folder):
        raise http.client.IncompleteRead(b"")

    monkeypatch.setattr(_copista_runner, "TextReader", breaks_off)
    assert _copista_runner.text_reader(tmp_path) is None


@pytest.mark.parametrize("hiding", [
    [{"cls": "measure", "conf": 1.0, "xyxy": [100, 100, 500, 180]}],
    [{"cls": "tuplet_3", "conf": 0.2, "xyxy": [270, 120, 330, 160]}, {"cls": "tuplet_3", "conf": 0.1, "xyxy": [280, 120, 320, 160]},
     *({"cls": "note_eighth", "conf": 1.0, "xyxy": [x, 130, x + 20, 150]} for x in (240, 340))],
])
def test_a_note_in_the_middle_of_its_bar_or_triplet_is_looked_for_again(hiding):
    """Its place on the page is right, and a bar whose middle is already read is left alone."""
    bars = [*hiding, {"cls": "measure", "conf": 1.0, "xyxy": [500, 100, 900, 180]}]
    read = {"cls": "note_quarter", "conf": 1.0, "xyxy": [690, 130, 710, 150]}

    class Detector:
        def run_array(self, sheet, scale, conf, cand_conf):
            assert sheet.shape == (192, 1280)
            note = {"cls": "note_eighth", "xyxy": [59, 91, 69, 101]}
            edge = {"cls": "note_eighth", "xyxy": [120, 91, 130, 101]}
            return [edge, note, {"cls": "beam", "xyxy": [59, 91, 69, 101]}], [], np.array([[1], [2], [3]])

    found, features = bar_middles(Detector(), np.full((400, 1000), 255, np.uint8), 0.5, [*bars, read])
    assert [s["xyxy"] for s in found] == [[290, 130, 310, 150]]
    assert features.tolist() == [[2]]


@pytest.mark.parametrize("ratios,marks,expected,added", [
    # Six notes read as a triplet, two notes marked as a whole group, and one left over.
    ([(3, 2)] * 5 + [(6, 4)], {0: "start", 2: "stop", 3: "start", 4: "stop"},
     ["start", "", "stop", "start", "", "stop"], False),
    ([(6, 4)] * 6, {}, ["start", "", "", "", "", "stop"], False),
    ([(3, 2)] * 2, {0: "start", 1: "stop"}, ["start", "", "stop"], True),
])
def test_every_triplet_group_is_whole(tmp_path, ratios, marks, expected, added):
    notes = "".join(
        f"<note><pitch><step>C</step><octave>5</octave></pitch><duration>2</duration><type>16th</type>"
        f"<time-modification><actual-notes>{actual}</actual-notes><normal-notes>{normal}</normal-notes></time-modification>"
        + (f'<notations><tuplet type="{marks[i]}"/></notations>' if i in marks else "") + "</note>"
        for i, (actual, normal) in enumerate(ratios)
    )
    (tmp_path / "page.musicxml").write_text(
        '<score-partwise><part id="P1"><measure number="1"><attributes><divisions>12</divisions><time><beats>2</beats>'
        '<beat-type>4</beat-type></time></attributes><note><rest/><duration>12</duration><type>quarter</type></note>'
        f"{notes}</measure></part></score-partwise>"
    )
    score = ET.parse(build_score([tmp_path / "page.musicxml"], tmp_path / "score.musicxml", "Tune")).getroot()
    grouped = [n for n in score.iter("note") if n.find("time-modification") is not None]
    assert ["".join(t.get("type") for t in n.iter("tuplet")) for n in grouped] == expected
    assert sum(int(n.findtext("duration")) for n in score.iter("note")) == 2 * int(score.findtext(".//divisions"))
    assert ("missing a note" in (score.findtext(".//miscellaneous-field") or "")) == added


def framed(page, text, x, y):
    """Prints a boxed mark whose middle is at x."""
    shapes = LETTERS if text.isalpha() else DIGITS
    half = 11 * len(text) + 8
    cv2.rectangle(page, (x - half, y), (x + half, y + 42), 20, 2)
    for i, character in enumerate(text):
        dots = np.unpackbits(np.frombuffer(bytes.fromhex(shapes[character][0]), np.uint8)).reshape(24, 16)
        left = x - 11 * len(text) + 1 + 22 * i
        page[y + 7:y + 35, left:left + 20][cv2.resize(dots, (20, 28)) > 0] = 20


@pytest.mark.parametrize("texts", [("5", "11"), ("8", "36"), ("A", "B"), ("H", "I")])
def test_boxed_marks_are_read_and_open_their_bars(texts):
    page = np.full((300, 1000), 230, np.uint8)
    for y in range(200, 265, 16):
        page[y:y + 2, 50:950] = 20
    framed(page, texts[0], 80, 120)
    framed(page, texts[1], 640, 120)
    page[130:170, 300:360] = 20  # ink without a frame
    bars = [(50, 350), (350, 650), (650, 950)]
    layout = SimpleNamespace(
        staves=[SimpleNamespace(sp=16, x0=50, x1=950, y0=200, y1=264, bars=[0, 1, 2])],
        systems=[SimpleNamespace(staves=[0], columns=[[0, 1, 2]])],
        bar_box=lambda staff, bar: (bars[bar][0], 200, bars[bar][1], 264))
    marks = sorted(rehearsal_marks(layout, page))
    assert marks == [(0, 0, texts[0]), (0, 2, texts[1])]

    # The second bar is a long rest of five, so the last printed bar is the seventh.
    rest = [{"text": "5", "bar": (0, 1)}]
    marks = [(staff, bar, f"<rehearsal>{text}</rehearsal>") for staff, bar, text in marks]
    score = "<part-list><score-part id='P1'/></part-list>" + "".join(f'<measure number="{n}"></measure>' for n in range(1, 8))
    written = write_marks(score, marks, layout, rest)
    opened = [m.split('"')[0] for m in written.split('<measure number="')[1:] if "<rehearsal>" in m]
    assert opened == ["1", "7"]
    assert write_marks(score, marks, layout, []) == score  # a count that does not fit is not trusted


def reading(*symbols, time="2/4"):
    """One bar for the repairs: (kind, x, voice, more) for each symbol on it."""
    syms, tokens = [], {0: {"cls": {"v": "measure"}, "real": {"p": 1.0}, "time": {"v": time}}}
    for i, (kind, x, voice, more) in enumerate(symbols, 1):
        wide = more.get("wide", 10)
        y = more.get("y", 100)
        syms.append(SimpleNamespace(i=i, staff=0, bar=0, cx=x, cy=y, box=(x - wide / 2, y - 5, x + wide / 2, y + 5),
                                    attrs={"stem_dir": "down"}))
        tokens[i] = {"cls": {"v": kind}, "real": {"p": more.get("sure", 1.0)}, "voice": {"v": voice},
                     "dots": {"v": 0}, "tup": {"v": more.get("tuplet", "none")}}
    layout = SimpleNamespace(syms=syms, staves=[SimpleNamespace(sp=10, bars=[0])],
                             systems=[SimpleNamespace(staves=[0])])
    return SimpleNamespace(layout=layout, tok=tokens)


def test_notes_under_one_beam_share_a_voice_and_fill_their_bar():
    page = reading(
        ("note_16th", 20, 1, {}), ("note_16th", 40, 1, {"tuplet": "3/2"}), ("note_16th", 60, 1, {}),
        ("rest_16th", 78, 1, {"y": 60}), ("note_16th", 80, 2, {"tuplet": "3/2"}), ("beam", 50, 1, {"y": 140, "wide": 64}),
        ("note_quarter", 110, 1, {}))
    settle_voices(page)
    assert [page.tok[i]["voice"]["v"] for i in (1, 2, 3, 4, 5, 7)] == [1, 1, 1, 2, 1, 1]
    settle_lengths(page)
    assert [page.tok[i]["tup"]["v"] for i in (1, 2, 3, 5)] == ["none"] * 4
    assert [page.tok[i]["onset"] for i in (1, 2, 3, 5, 7)] == [0, 0.25, 0.5, 0.75, 1]


@pytest.mark.parametrize("sure,kept", [(0.6, False), (1.0, True)])
def test_only_a_doubtful_rest_that_overfills_its_bar_is_dropped(sure, kept):
    page = reading(("note_eighth", 20, 1, {}), ("note_eighth", 40, 1, {}), ("rest_quarter", 60, 1, {"sure": 0.8}),
                   ("rest_eighth", 80, 1, {"sure": sure}))
    settle_lengths(page)
    assert (page.tok[4]["real"]["p"] > 0) == kept
    assert page.tok[3]["real"]["p"] == 0.8


@pytest.mark.parametrize("beam,slashes,kinds,text", [
    ("end", "", ["eighth", "eighth", "quarter"], "made longer"),
    ("end", "<notations><ornaments><tremolo type='single'>3</tremolo></ornaments></notations>",
     ["eighth", "eighth", "quarter"], ""),  # the slashes explain the short reading
    ("continue", "", ["eighth", "16th", "16th", "quarter"], "could not be read"),
])
def test_a_gap_after_the_last_note_of_a_beam_is_a_note_read_too_short(tmp_path, beam, slashes, kinds, text):
    note = ("<note><pitch><step>C</step><octave>5</octave></pitch><duration>{}</duration><type>{}</type>{}</note>").format
    (tmp_path / "page.musicxml").write_text(
        '<score-partwise><part id="P1"><measure number="1"><attributes><divisions>4</divisions><time><beats>2</beats>'
        "<beat-type>4</beat-type></time></attributes>" + note(2, "eighth", '<beam number="1">begin</beam>')
        + note(1, "16th", f'<beam number="1">{beam}</beam><beam number="2">backward hook</beam>' + slashes)
        + "<forward><duration>1</duration></forward>" + note(4, "quarter", "") + "</measure></part></score-partwise>")
    score = ET.parse(build_score([tmp_path / "page.musicxml"], tmp_path / "score.musicxml", "Tune")).getroot()
    assert [n.findtext("type") for n in score.iter("note")] == kinds
    assert ("made longer" in score.findtext(".//miscellaneous-field")) == (text == "made longer")
    assert text in score.findtext(".//miscellaneous-field")
    assert (score.find(".//beam[@number='2']") is None) == (beam == "end")


STAFF = SimpleNamespace(sp=16, x0=50, x1=950, y0=200, y1=264, bars=[0, 1])


def test_only_words_for_the_player_are_kept():
    lines = [(text, [100, 50 * i, 300, 50 * i + 40]) for i, text in enumerate([
        "flutter 40", "(Wa-wa Mute)", "piu ff", "cresc.", "Evening Songs", "one and all", "my love you do me wrong",
        "growl", "ff", "Printed in U.S"])]
    assert [item["text"] for item in playing_words(lines, [lines[7][1]])] == ["flutter", "(Wa-wa Mute)", "piu", "cresc."]


@pytest.mark.parametrize("texts,name", [
    (["CLARA SCHUMANN", "Transcribed by", "ADA LOVELACE"], "CLARA SCHUMANN"),
    (["Arr. by", "Ada Lovelace"], ""),
    (["Music by W. C. Handy"], "W. C. Handy"),
    (["Gustav Holst (1874-1934)"], "Gustav Holst"),
    (["Solo Cornet", "Grade 4", "Ludwig van Beethoven"], "Ludwig van Beethoven"),
])
def test_the_composer_is_the_name_at_the_top_right(texts, name):
    lines = [("My Title", [400, 5, 600, 30])] + [(text, [700, 40 * i, 940, 40 * i + 30]) for i, text in enumerate(texts, 1)]
    assert composer_name(lines, [STAFF]) == name


@pytest.mark.parametrize("texts,credit", [
    (["Clara Schumann", "arr. Ada Lovelace"], "arr. Ada Lovelace"),
    (["CLARA SCHUMANN", "Transcribed for Band by", "ADA LOVELACE"], "Transcribed for Band by\nADA LOVELACE"),
    (["Arr. by", "Solo Cornet"], ""),
    (["Clara Schumann"], ""),
])
def test_the_arranger_is_read_over_one_or_two_lines(texts, credit):
    lines = [(text, [700, 40 * i, 940, 40 * i + 30]) for i, text in enumerate(texts)]
    assert arranger_credit(lines, [STAFF]) == credit


@pytest.mark.parametrize("text,tall,kept", [
    ("from a Suite of Dances", 30, True), ("Solo Cornet", 30, False), ("dolce", 30, False), ("A SECOND TITLE", 58, False),
])
def test_the_subtitle_is_the_smaller_line_under_the_title(text, tall, kept):
    lines = [("My Title", [400, 5, 600, 65]), (text, [420, 70, 580, 70 + tall]), ("Ada Lovelace", [800, 70, 940, 100])]
    assert subtitle(lines, [STAFF]) == (text if kept else "")


@pytest.mark.parametrize("kind,dotted,written,tempo", [
    ("quarter", False, "Fast (d=144)", "144"), ("half", False, "Fast ( =96", "192"), ("quarter", True, "Fast J.=72", "108"),
])
def test_a_tempo_is_read_with_its_beat(kind, dotted, written, tempo):
    page = np.full((400, 1000), 255, np.uint8)
    box = [100, 100, 330, 140]
    cv2.ellipse(page, (210, 128), (9, 6), -20, 0, 360, 0, -1 if kind == "quarter" else 2)
    cv2.line(page, (218, 126), (218, 92), 0, 2)
    if dotted:
        cv2.circle(page, (229, 129), 3, 0, -1)
    for y in (117, 125):
        cv2.line(page, (242, y), (258, y), 0, 2)
    for x in (270, 290, 310):
        cv2.rectangle(page, (x, 110), (x + 10, 132), 0, 3)
    layout = SimpleNamespace(staves=[STAFF], bar_box=lambda staff, bar: (50 + 450 * bar, 200, 500 + 450 * bar, 264))
    (staff, bar, xml), = place_tempos(read_tempos(page, [(written, box)], [STAFF]), layout)
    direction = ET.fromstring(xml)
    assert (staff, bar) == (0, 0)
    assert direction.findtext(".//words") == "Fast"
    assert direction.findtext(".//beat-unit") == kind
    assert direction.find("sound").get("tempo") == tempo


def test_no_tempo_is_made_up_when_its_note_is_not_clear():
    page = np.full((400, 1000), 255, np.uint8)
    assert read_tempos(page, [("Fast -144", [100, 100, 330, 140])], [STAFF]) == []


@pytest.mark.parametrize("seen,said,real,name", [
    ("dynam_sfp", "sffz", True, "dynam_sffz"), ("dynam_p", "2", False, "dynam_p"), ("dynam_mf", "mf", True, "dynam_mf"),
])
def test_dynamics_are_checked_against_the_printed_text(seen, said, real, name):
    page = reading((seen, 50, 1, {}))
    page.layout.staves = [STAFF]
    check_dynamics(SimpleNamespace(read=lambda *_: (said, 1.0)), page, None, [], [])
    assert (page.tok[1]["real"]["p"] > 0) == real
    assert page.tok[1]["cls"]["v"] == name


def test_a_dynamic_inside_a_word_is_dropped():
    page = reading(("dynam_p", 50, 1, {}))
    page.layout.staves = [STAFF]
    box = [30, 80, 90, 120]
    check_dynamics(SimpleNamespace(read=lambda *_: ("p", 1.0)), page, None, [("open", box)], [box])
    assert page.tok[1]["real"]["p"] == 0


@pytest.mark.parametrize("digit,group", [("6", "6/4"), ("3", "3/2")])
def test_six_notes_under_a_six_are_one_group(digit, group):
    page = reading(*[("note_16th", 20 * i, 1, {"tuplet": "3/2"}) for i in range(1, 7)], ("tupletNum", 70, 1, {}))
    page.layout.staves = [STAFF]
    for i in range(1, 7):
        page.tok[i]["grace"] = {"v": "none"}
    group_sextuplets(SimpleNamespace(read=lambda *_: (digit, 1.0)), page, None)
    assert {page.tok[i]["tup"]["v"] for i in range(1, 7)} == {group}


def test_three_slashes_through_a_stem_are_found():
    canvas = np.full((300, 300), 255, np.uint8)
    page = reading(("note_quarter", 80, 1, {"y": 200, "wide": 20}), ("note_quarter", 200, 1, {"y": 200, "wide": 20}))
    page.layout.staves = [STAFF]
    for x in (90, 210):
        cv2.line(canvas, (x, 200), (x, 130), 0, 2)
        cv2.ellipse(canvas, (x - 10, 200), (10, 7), -20, 0, 360, 0, -1)
    drawing = cv2.resize(drawn_slashes()[5], None, fx=1.6, fy=1.6)
    tall, wide = drawing.shape
    spot = canvas[135:135 + tall, 90 - wide // 2:90 - wide // 2 + wide]
    spot[:] = np.minimum(spot, 255 - 255 * drawing)
    assert [s.cx for s in slashed_notes(page, canvas)] == [80]


def test_the_arranger_is_printed_under_the_composer():
    header = "<score-partwise><identification>{}<creator type='arranger'>arr. Ada</creator></identification></score-partwise>"
    printed = lambda composer: ET.fromstring(with_arranger(header.format(composer).encode())).findtext(
        "identification/creator[@type='composer']")
    assert printed("<creator type='composer'>Clara</creator>") == "Clara\narr. Ada"
    assert printed("") == "arr. Ada"


@pytest.mark.parametrize("given,kept", [(None, "Ada Lovelace"), ("Me", "Me")])
def test_the_printed_names_are_kept_with_the_score(tmp_path, given, kept):
    (tmp_path / "page.musicxml").write_text(
        '<score-partwise><identification><creator type="composer">Ada Lovelace</creator>'
        '<creator type="arranger">arr. Clara</creator><creator type="subtitle">A Dance</creator></identification><part id="P1">'
        "<measure number='1'><note><pitch><step>C</step><octave>5</octave></pitch><duration>4</duration><type>whole</type>"
        "</note></measure></part></score-partwise>")
    score = ET.parse(build_score([tmp_path / "page.musicxml"], tmp_path / "score.musicxml", "Tune", given)).getroot()
    assert [c.text for c in score.iter("creator")] == [kept, "arr. Clara"]
    assert score.findtext("work/work-number") == "A Dance"


def words_found(page, read, boxes, *symbols):
    layout = reading(*symbols)
    layout.layout.staves = [STAFF]
    return read_lines(SimpleNamespace(find=lambda *_: boxes, read=read), page, layout)


def test_two_lines_of_text_found_as_one_are_read_line_by_line():
    page = np.full((400, 1000), 255, np.uint8)
    page[60:80, 110:200] = page[90:110, 110:200] = 0
    said = lambda _, box: ("", 0.0) if box[3] - box[1] > 50 else ("(opt.", 0.9) if box[1] < 70 else ("div.)", 0.9)
    assert {text for text, _ in words_found(page, said, [[100, 55, 210, 115]], ("note_quarter", 400, 1, {}))} == {"(opt. div.)"}


def test_a_word_is_read_without_the_dynamic_after_it():
    page = np.full((400, 1000), 255, np.uint8)
    said = lambda _, box: ("più", 0.95) if box[2] < 200 else ("più ff", 0.7)
    lines = words_found(page, said, [[100, 80, 240, 120]], ("dynam_ff", 200, 1, {}))
    assert {text for text, _ in lines} == {"più"}


def bar(tmp_path, *inside):
    (tmp_path / "page.musicxml").write_text(
        "<score-partwise><part id='P1'><measure number='1'><attributes><divisions>2</divisions><time><beats>4</beats>"
        f"<beat-type>4</beat-type></time></attributes>{''.join(inside)}</measure></part></score-partwise>", encoding="utf-8")
    return ET.parse(build_score([tmp_path / "page.musicxml"], tmp_path / "score.musicxml", "Tune",
                                written_for="cornet")).getroot()


def a_note(step, octave, length, kind, more=""):
    return (f"<note><pitch><step>{step}</step><octave>{octave}</octave></pitch><duration>{length}</duration><voice>1</voice>"
            f"<type>{kind}</type>{more}</note>")


def test_a_hairpin_up_to_the_bar_line_starts_on_the_last_note(tmp_path):
    wedge = "<direction><direction-type><wedge type='{}'/></direction-type></direction>"
    score = bar(tmp_path, a_note("C", 5, 4, "half"), a_note("D", 5, 4, "half"), wedge.format("crescendo"), wedge.format("stop"))
    order = [child.find(".//wedge").get("type") if child.tag == "direction" else "note"
             for child in score.find("part/measure") if child.tag in ("direction", "note")]
    assert order == ["note", "crescendo", "note", "stop"]


@pytest.mark.parametrize("step,octave,flagged", [("D", 6, False), ("C", 7, True)])
def test_only_notes_far_outside_the_range_may_be_smudges(tmp_path, step, octave, flagged):
    score = bar(tmp_path, a_note(step, octave, 8, "whole"))
    assert ("smudge" in ET.tostring(score, encoding="unicode")) == flagged


@pytest.mark.parametrize("left,right,note", [
    (80, 160, 200),   # starts before the bar line and ends at the note
    (195, 260, 200),  # over its note
    (130, 180, 400),  # over an empty stretch: the bar that starts under it
])
def test_a_word_goes_to_the_note_it_is_printed_for(left, right, note):
    page = reading(("note_quarter", 30, 1, {}), ("note_quarter", note, 1, {}))
    page.layout.staves = [STAFF]
    page.layout.syms[1].bar = 1
    page.layout.bar_box = lambda staff, bar: (50 + 100 * bar, 200, 150 + 100 * bar, 264)
    (placed,), marks = place_words([{"text": "open", "xyxy": [left, 150, right, 180]}], page)
    assert placed["xyxy"][0] == note and not marks


def test_a_word_over_a_rest_goes_to_the_note_after_it():
    page = reading(("note_quarter", 60, 1, {}), ("rest_quarter", 90, 1, {}), ("note_quarter", 400, 1, {}))
    page.layout.staves = [STAFF]
    page.layout.syms[2].bar = 1
    page.layout.bar_box = lambda staff, bar: (50 + 100 * bar, 200, 150 + 100 * bar, 264)
    (placed,), _ = place_words([{"text": "open", "xyxy": [85, 150, 120, 180]}], page)
    assert placed["xyxy"][0] == 400


def test_a_word_over_a_long_rest_goes_to_the_start_of_its_bar():
    page = reading(("note_quarter", 30, 1, {}), ("multiRest", 250, 1, {}))
    page.layout.staves = [STAFF]
    page.layout.bar_box = lambda staff, bar: (50 + 100 * bar, 200, 150 + 100 * bar, 264)
    placed, ((staff, bar, direction),) = place_words([{"text": "open", "xyxy": [140, 150, 190, 180]}], page)
    assert (placed, staff, bar) == ([], 0, 1) and "<words>open</words>" in direction


@pytest.mark.parametrize("unread", [0, 1])
def test_a_page_without_notes_is_left_out_and_named(tmp_path, monkeypatch, unread):
    """The other page is kept, whether the page has no reading or a reading with nothing in it."""
    from app.pipelines import image_pipeline

    good, empty = tmp_path / "good.musicxml", tmp_path / "empty.musicxml"
    creator = "<identification><creator type='composer'>C. Printed</creator></identification>"
    good.write_text(f"<score-partwise>{creator}<part id='P1'><measure number='1'><attributes><divisions>1</divisions></attributes>"
                    + a_note("C", 5, 4, "whole") + "</measure></part></score-partwise>")
    empty.write_text("<score-partwise><part id='P1'><measure number='1'/></part></score-partwise>")
    pdf = pymupdf.open()
    for _ in range(3):
        pdf.new_page(width=200, height=200)
    pdf.save(tmp_path / "pages.pdf")

    def read(page_idx, **options):
        if page_idx == unread:
            raise restore_score.CannotRead("no notes")
        return [good if page_idx == 2 else empty]

    monkeypatch.setattr(restore_score, "read_page_with_omr", read)
    monkeypatch.setattr(restore_score, "preprocess_page", lambda raw_img_path, **options: raw_img_path)
    monkeypatch.setattr(image_pipeline, "engrave", lambda xml: b"%PDF-")
    result = asyncio.run(image_pipeline.run_image_pipeline(tmp_path / "pages.pdf", tmp_path / "work", {"engine_choice": "oemer"}))
    score = ET.fromstring(result["xml_bytes"])
    assert len(score.findall("part/measure/note/pitch")) == 1
    assert score.findtext("identification/creator") == "C. Printed"
    told = [item["text"] for item in json.loads(score.findtext(".//miscellaneous-field")) if "left out" in item["text"]]
    assert [text.split(" was")[0] for text in told] == ["Page 1", "Page 2"]


def test_a_huge_image_is_refused_before_it_is_unpacked(tmp_path, monkeypatch):
    chunk = lambda name, data: struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    monkeypatch.setattr(cv2, "imread", lambda *args: pytest.fail("the image was unpacked"))
    for side in (11_000, 30_000):
        header = struct.pack(">IIBBBBB", side, side, 1, 0, 0, 0, 0)
        (tmp_path / "huge.png").write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", b"") + chunk(b"IEND", b""))
        with pytest.raises(restore_score.CannotRead, match="too large"):
            load_input_pages(tmp_path / "huge.png", tmp_path)


def test_a_page_reader_ends_when_the_app_is_killed():
    root = str(Path(restore_score.__file__).parent)
    reader = "import stop_with_parent, time; stop_with_parent.watch(); print('reading', flush=True); time.sleep(60)"
    start = f"import sys; sys.path.insert(0, {root!r}); import restore_score; restore_score.run_reader([sys.executable, '-c', {reader!r}])"
    app = subprocess.Popen([sys.executable, "-c", start], cwd=root, stdout=subprocess.PIPE)
    assert app.stdout.readline().strip() == b"reading"
    app.kill()
    app.communicate(timeout=20)  # the reader holds the same pipe open for as long as it runs


def test_a_jump_goes_to_the_end_of_the_bar_it_is_printed_at():
    boxes = [("D.C.", [245, 150, 280, 180]), ("Fine", [100, 150, 145, 180]), ("D.S", [60, 150, 90, 180]), ("DC", [5, 5, 9, 9])]
    words = playing_words(boxes, [])
    assert [item["text"] for item in words] == ["D.C.", "Fine", "D.S"]
    page = reading(("note_quarter", 60, 1, {}))
    page.layout.staves = [STAFF]
    page.layout.bar_box = lambda staff, bar: (50 + 100 * bar, 200, 150 + 100 * bar, 264)
    placed, marks = place_words(words, page)
    assert not placed and [(bar, at_end) for _, bar, _, at_end in marks] == [(1, True), (0, True), (0, True)]

    layout = SimpleNamespace(systems=[SimpleNamespace(staves=[0], columns=[[0]])])
    for end in ("", '<barline location="right"/>'):
        score = f'<score-part id="P1"/><measure number="1"><note/>{end}</measure>'
        assert write_marks(score, [(0, 0, "<words/>", True)], layout, []) == score.replace("<note/>", "<note/><words/>")


@pytest.mark.parametrize("width,left", [(52, 1), (120, 2)])
def test_a_time_signature_after_the_last_bar_line_is_no_bar(width, left):
    page = reading(("note_quarter", 60, 1, {}), ("note_whole", 120, 1, {}))
    page.layout.sp, page.layout.systems[0].columns = 16, [[0, 1]]
    page.layout.staves[0].bars, page.layout.syms[1].bar = [0, 1], 1
    page.layout.bar_box = lambda staff, bar: [(0, 0, 100, 64), (100, 0, 100 + width, 64)][bar]
    drop_end_signs(page)
    assert len(page.layout.staves[0].bars) == len(page.layout.systems[0].columns[0]) == left
    assert page.tok[1]["real"]["p"] == 1 and page.tok[2]["real"]["p"] == left - 1


def test_a_bar_without_any_notes_found_is_not_lost():
    box = lambda kind, x1, x2: {"cls": kind, "conf": 0.99, "xyxy": [x1, 200, x2, 264]}
    symbols = [box("measure", 0, 400), box("clef_G2", 10, 50), box("measure", 400, 700), box("note_half", 500, 520),
               box("measure", 700, 800), box("meterSig_3_4", 750, 790)]
    lost = []
    added, sources = mark_empty_bars(symbols, lost)
    assert sources == [0] and [s["xyxy"] for s in added] == lost and 50 < lost[0][0] < 400


@pytest.mark.parametrize("gap", ["<forward><duration>8</duration></forward>",
                                 "<note print-object='no'><rest/><duration>8</duration></note>"])
def test_a_bar_or_rest_that_was_not_seen_is_listed(tmp_path, gap):
    asked = lambda score: [n["bars"] for n in json.loads(score.findtext(".//miscellaneous-field") or "[]")
                           if "could not be read" in n["text"]]
    half = a_note("C", 5, 4, "half")
    bars = half * 2 + f"</measure><measure number='2'>{gap}</measure><measure number='3'>{half * 2}"
    score = bar(tmp_path, bars)
    assert len(score.findall("part/measure")) == 3 and asked(score) == [[2]]
    assert asked(bar(tmp_path, bars.replace(gap, "<note><rest measure='yes'/><duration>8</duration></note>"))) == []


def test_bars_are_measured_by_the_time_signature_over_them(tmp_path):
    change = "</measure><measure number='2'><attributes><time><beats>2</beats><beat-type>4</beat-type></time></attributes>"
    short = a_note("D", 5, 4, "half")
    score = bar(tmp_path, short * 2 + change + short + "</measure><measure number='3'>" + short)
    assert [len(m.findall("note")) for m in score.iter("measure")] == [2, 1, 1]


def test_a_note_missing_from_a_triplet_leaves_one_rest(tmp_path):
    triplet = lambda step: (f"<note><pitch><step>{step}</step><octave>5</octave></pitch><duration>2</duration><type>eighth</type>"
                            "<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification></note>")
    (tmp_path / "page.musicxml").write_text(
        "<score-partwise><part id='P1'><measure number='1'><attributes><divisions>6</divisions><time><beats>2</beats>"
        "<beat-type>4</beat-type></time></attributes>" + triplet("C") + "<forward><duration>2</duration></forward>"
        + triplet("E") + "<note><rest/><duration>6</duration><type>quarter</type></note></measure></part></score-partwise>")
    score = ET.parse(build_score([tmp_path / "page.musicxml"], tmp_path / "score.musicxml", "Tune")).getroot()
    assert [(n.findtext("pitch/step"), n.findtext("type")) for n in score.iter("note")] == [
        ("C", "eighth"), (None, "eighth"), ("E", "eighth"), (None, "quarter")]
    assert [1] in [n["bars"] for n in json.loads(score.findtext(".//miscellaneous-field")) if "could not be read" in n["text"]]
