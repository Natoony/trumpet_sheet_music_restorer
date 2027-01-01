"""Moves a tune between instruments. The expected notes were worked out by hand."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from music21 import instrument as m21

from app.pipelines.score_rebuilder import Part, rebuild_score
from instruments import INSTRUMENTS, choose_clef, midi_number, read_pitch, sounds

SIGNS = {"b": -1, "#": 1}

# F major, with a flat and a sharp that are not in the key.
CONCERT = ("F4 A4 Bb4 Eb5 C5 F#4", -1)
WRITTEN = {
    "trumpet": ("G4 B4 C5 F5 D5 G#4", 1),
    "clarinet": ("G4 B4 C5 F5 D5 G#4", 1),
    "alto-sax": ("D5 F#5 G5 C6 A5 D#5", 2),
    "tenor-sax": ("G5 B5 C6 F6 D6 G#5", 1),
    "baritone-sax": ("D6 F#6 G6 C7 A6 D#6", 2),
    "horn": ("C5 E5 F5 Bb5 G5 C#5", 0),
    "flute": CONCERT,
    "viola": CONCERT,
    "cello": CONCERT,
    "tuba": CONCERT,
    "guitar": ("F5 A5 Bb5 Eb6 C6 F#5", -1),
    "double-bass": ("F5 A5 Bb5 Eb6 C6 F#5", -1),
}


def page(notes: str, fifths: int, clef=("G", 2), extra="") -> str:
    """What a page reader would write: one quarter note after another, four to a bar."""
    out, names = [], notes.split()
    names += ["r"] * (-len(names) % 4)
    for start in range(0, len(names), 4):
        out.append("<measure>")
        if not start:
            out.append(
                f"<attributes><divisions>1</divisions><key><fifths>{fifths}</fifths></key><time><beats>4</beats>"
                f"<beat-type>4</beat-type></time><clef><sign>{clef[0]}</sign><line>{clef[1]}</line></clef></attributes>"
            )
        for name in names[start:start + 4]:
            pitch = "<rest/>"
            if name != "r":
                alter = SIGNS.get(name[1], 0)
                # Every accidental is marked, so the key cannot change what a note means.
                pitch = f"<pitch><step>{name[0]}</step><alter>{alter}</alter><octave>{name[-1]}</octave></pitch>"
            mark = "" if name == "r" else "<accidental>natural</accidental>"
            out.append(f"<note>{pitch}<duration>1</duration><type>quarter</type>{mark}</note>")
        out.append("</measure>")
    return f'<score-partwise version="3.1"><part-list/><part id="P1">{"".join(out)}{extra}</part></score-partwise>'


def read(xml: bytes) -> tuple:
    """The notes and the first key of a score."""
    score = ET.fromstring(xml)
    names = {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}
    pitches = [read_pitch(note) for note in score.iter("note")]
    return " ".join(f"{s}{names[a]}{o}" for s, a, o in filter(None, pitches)), int(score.findtext(".//key/fifths"))


@pytest.fixture
def scan(tmp_path):
    def _scan(xml: str, **options) -> bytes:
        source = tmp_path / "read.musicxml"
        source.write_text(xml, encoding="utf-8")
        return rebuild_score(tmp_path, xml_paths=[source], title="Tune", **options)

    return _scan


@pytest.mark.parametrize("instrument", WRITTEN)
def test_written_to_concert_and_back(scan, instrument):
    written = WRITTEN[instrument]
    clef = {"viola": ("C", 3), "cello": ("F", 4), "tuba": ("F", 4), "double-bass": ("F", 4)}.get(instrument, ("G", 2))
    saved = scan(page(*written, clef=clef), written_for=instrument)
    assert read(saved) == CONCERT
    assert read(Part(saved, "concert").xml()) == CONCERT
    assert read(Part(saved, instrument).xml()) == written


def test_a_trumpet_c_sounds_b_flat(scan):
    assert read(scan(page("C5 C5 C5 C5", 0), written_for="trumpet")) == ("Bb4 Bb4 Bb4 Bb4", -2)


def test_a_key_nobody_wants_to_read_is_respelled(scan):
    # B major would be C sharp major for a trumpet, so it is written in D flat.
    saved = scan(page("B4 C#5 D#5 F#5", 5))
    assert read(Part(saved, "trumpet").xml()) == ("Db5 Eb5 F5 Ab5", -5)


def test_no_double_sharp_is_added(scan):
    # D sharp up a fourth and a half would be G double sharp and the like.
    saved = scan(page("B4 E#5 A#4 D#5", 3))
    assert "##" not in read(Part(saved, "alto-sax").xml())[0]


def test_accidentals_follow_the_new_key(scan):
    saved = scan(page("Eb4 Eb4 E4 E4", 0))
    part = ET.fromstring(Part(saved, "trumpet").xml())  # F F F sharp F sharp in D major
    assert [note.findtext("accidental") for note in part.iter("note")] == ["natural", None, "sharp", None]


def test_the_key_can_change_in_the_middle(scan):
    second = (
        "<measure><attributes><key><fifths>3</fifths></key></attributes>"
        "<note><pitch><step>C</step><alter>1</alter><octave>5</octave></pitch><duration>4</duration>"
        "<type>whole</type></note></measure>"
    )
    part = ET.fromstring(Part(scan(page("F4 G4 A4 F4", -1, extra=second)), "horn").xml())
    assert [key.text for key in part.iter("fifths")] == ["0", "4"]
    assert read_pitch(list(part.iter("note"))[-1]) == ("G", 1, 5)


@pytest.mark.parametrize("instrument, sign, transpose", [
    ("concert", "G", None), ("trumpet", "G", ("-1", "-2", None)), ("tenor-sax", "G", ("-1", "-2", "-1")),
    ("bass-guitar", "F", ("0", "0", "-1")), ("viola", "C", None), ("tuba", "F", None),
])
def test_clef_and_transpose_element(scan, instrument, sign, transpose):
    part = ET.fromstring(Part(scan(page("C4 D4 E4 F4", 0)), instrument).xml())
    assert part.findtext(".//clef/sign") == sign
    found = part.find(".//transpose")
    assert (found is None) == (transpose is None)
    if transpose:
        assert tuple(found.findtext(tag) for tag in ("diatonic", "chromatic", "octave-change")) == transpose


def test_low_music_is_shown_in_bass_clef_at_concert_pitch(scan):
    saved = scan(page("C4 D4 E4 F4", 0), written_for="baritone-sax")
    assert read(saved)[0] == "Eb2 F2 G2 Ab2"
    assert ET.fromstring(saved).findtext(".//clef/sign") == "F"


def test_a_viola_part_keeps_its_clef_at_concert_pitch(scan):
    assert ET.fromstring(scan(page("C4 D4 E4 F4", 0, clef=("C", 3)), written_for="viola")).findtext(".//clef/sign") == "C"


def test_a_clef_the_instrument_never_uses_was_misread(scan):
    # The top line of a trumpet part is F5. Read in bass clef, it came out as A3.
    saved = scan(page("A3 A3 A3 A3", 0, clef=("F", 4)), written_for="trumpet")
    assert read(Part(saved, "trumpet").xml())[0] == "F5 F5 F5 F5"
    assert "bass clef" in Part(saved, "concert").to_check()[0]["text"]


def test_left_out_chord_notes_are_reported(scan):
    chord = (
        "<measure><note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration><type>whole</type></note>"
        "<note><chord/><pitch><step>E</step><octave>4</octave></pitch><duration>4</duration><type>whole</type></note></measure>"
    )
    saved = scan(page("C4 D4 E4 F4", 0, extra=chord))
    assert read(saved)[0] == "C4 D4 E4 F4 E4"
    assert {"text": "Several notes sound together. Only the top one was kept.", "bars": [2]} in Part(saved, "concert").to_check()


def test_notes_out_of_range_are_flagged_and_kept(scan):
    high = Part(scan(page("C5 D5 E5 F5", 0)), "baritone-sax")  # A6 and up
    assert [note["note"] for note in high.out_of_range()] == ["A6", "B6", "C♯7", "D7"]
    part = Part(scan(page("C2 C5 D5 E5", 0)), "flute")
    assert part.out_of_range() == [{"bar": "1", "note": "C2"}]
    assert read(part.xml())[0] == "C2 C5 D5 E5"


def test_a_saved_trumpet_part_still_sounds_the_same():
    """The first version saved B-flat trumpet parts. This one reads C D F# A in D major."""
    saved = (Path(__file__).parent / "data" / "saved_trumpet_part.musicxml").read_bytes()
    concert = Part(saved, "concert")
    assert not concert.is_saved_as_is  # its PDF is a trumpet part too, so it needs a new one
    assert read(concert.xml()) == ("Bb4 C5 E5 G4 G4", 0)
    assert read(Part(saved, "trumpet").xml()) == ("C5 D5 F#5 A4 A4", 2)
    assert read(Part(saved, "alto-sax").xml()) == ("G5 A5 C#6 E5 E5", 3)
    kept = [e.tag for e in ET.fromstring(concert.xml()).iter() if e.tag in ("mf", "slur", "tie", "rest")]
    assert kept == ["mf", "slur", "slur", "tie", "tie", "rest"]


@pytest.mark.parametrize("ours, theirs", [
    ("piccolo", m21.Piccolo), ("flute", m21.Flute), ("oboe", m21.Oboe), ("english-horn", m21.EnglishHorn),
    ("clarinet", m21.Clarinet), ("bass-clarinet", m21.BassClarinet), ("bassoon", m21.Bassoon),
    ("soprano-sax", m21.SopranoSaxophone), ("alto-sax", m21.AltoSaxophone), ("tenor-sax", m21.TenorSaxophone),
    ("baritone-sax", m21.BaritoneSaxophone), ("trumpet", m21.Trumpet), ("horn", m21.Horn),
    ("trombone", m21.Trombone), ("tuba", m21.Tuba), ("violin", m21.Violin), ("viola", m21.Viola),
    ("cello", m21.Violoncello), ("double-bass", m21.Contrabass),
])
def test_the_table_agrees_with_music21(ours, theirs):
    entry, theirs = INSTRUMENTS[ours], theirs()
    diatonic, chromatic = 0, 0
    if theirs.transposition:
        diatonic = theirs.transposition.diatonic.generic.staffDistance
        chromatic = theirs.transposition.chromatic.semitones
    assert (entry["diatonic"] + 7 * entry["octave"], sounds(entry)) == (diatonic, chromatic)


def test_the_table_is_complete():
    for entry in INSTRUMENTS.values():
        low, high = entry["range"]
        assert 0 < low < high < 128 and entry["clefs"] and entry["family"]
    assert INSTRUMENTS["trumpet"]["range"][0] == midi_number("F", 1, 3)
    assert INSTRUMENTS["alto-sax"]["range"][0] == midi_number("B", -1, 3)


def test_choose_clef():
    middle_c = 28
    assert choose_clef(["treble", "bass"], [middle_c]) == "treble"
    assert choose_clef(["treble", "bass"], [middle_c - 7]) == "bass"
    assert choose_clef(["bass", "tenor", "treble"], [middle_c + 2]) == "tenor"


def test_empty_bars_become_one_long_rest_that_breaks_at_marks(scan):
    mark = "<direction><direction-type><rehearsal>A</rehearsal></direction-type></direction>"
    empty = "<measure>{}<note><rest/><duration>4</duration></note></measure>"
    counted = "<measure>" + "<note><rest/><duration>2</duration><type>half</type></note>" * 2 + "</measure>"
    after = empty.format("") * 2 + counted + empty.format(mark) + empty.format("")
    saved = scan(page("C5 D5 E5 F5", 0, extra=after + page("G4 G4 G4 G4", 0).split('<part id="P1">')[1].split("</part>")[0]))

    bars = ET.fromstring(saved).findall("part/measure")
    assert len(bars) == 7
    assert [bar.findtext("attributes/measure-style/multiple-rest") for bar in bars] == [None, "3", None, None, "2", None, None]
    assert [len(bar.findall("note")) for bar in bars] == [4, 1, 1, 1, 1, 1, 4]
    assert Part(saved, "concert").is_saved_as_is

    score = ET.fromstring(saved)  # as an earlier version saved it
    for bar in score.iter("measure"):
        for attributes in bar.findall("attributes"):
            if attributes.find("measure-style") is not None:
                bar.remove(attributes)
    older = Part(ET.tostring(score), "concert")
    assert not older.is_saved_as_is
    assert older.xml().count(b"<multiple-rest>") == 2


def test_the_composer_can_be_added_changed_and_removed(scan):
    saved = scan(page("C5 D5 E5 F5", 0), composer="A. Player")
    assert Part(saved, "concert", "A. Player").is_saved_as_is
    for name in ("B. Writer", None):
        part = Part(saved, "concert", name)
        assert not part.is_saved_as_is
        assert ET.fromstring(part.xml()).findtext("identification/creator") == name
