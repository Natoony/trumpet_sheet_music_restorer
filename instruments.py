"""
Moves a score between instruments.

A saved score is at concert pitch, meaning the notes that are heard. The part
for each instrument is worked out from it. instruments.json lists the
instruments for this file and for the web app: "diatonic", "chromatic" and
"octave" are how far the instrument sounds from what it reads, as in MusicXML's
<transpose>, and "range" is what it reads, as MIDI numbers.
"""

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List

STEPS = "CDEFGAB"
STEP_SEMITONES = [0, 2, 4, 5, 7, 9, 11]
ACCIDENTALS = {-2: "flat-flat", -1: "flat", 0: "natural", 1: "sharp", 2: "double-sharp"}
SIGNS = {-2: "𝄫", -1: "♭", 0: "", 1: "♯", 2: "𝄪"}
NOTE_ORDER = [
    "grace", "cue", "chord", "pitch", "unpitched", "rest", "duration", "tie",
    "instrument", "footnote", "level", "voice", "type", "dot", "accidental",
    "time-modification", "stem", "notehead", "notehead-text", "staff", "beam",
    "notations", "lyric", "play", "listen",
]

# Each clef's MusicXML sign and line, and the note on its middle line (steps above C0).
CLEFS = {"treble": ("G", 2, 34), "bass": ("F", 4, 22), "alto": ("C", 3, 28), "tenor": ("C", 4, 26)}
FAR = 6  # steps from the middle line where the notes, on average, need another clef

INSTRUMENTS = {
    entry["id"]: entry
    for entry in json.loads(Path(__file__).with_name("instruments.json").read_text(encoding="utf-8"))
}


def sounds(instrument: dict) -> int:
    """Semitones from what the instrument reads to what is heard."""
    return instrument["chromatic"] + 12 * instrument["octave"]


def key_alter(fifths: int, step: str) -> int:
    """The sharp (+1) or flat (-1) that a key signature puts on a note letter."""
    order = "FCGDAEB"
    if fifths > 0:
        return 1 if order.index(step) < fifths else 0
    if fifths < 0:
        return -1 if order[::-1].index(step) < -fifths else 0
    return 0


def transposition(fifths: int, semitones: int):
    """Returns (new key, diatonic steps) so transposed notes are spelled correctly."""
    if semitones % 12 == 0:
        return fifths, 7 * (semitones // 12)
    shift = (7 * semitones) % 12
    options = [shift - 12, shift, shift + 12]
    delta = min(
        (d for d in options if -7 <= fifths + d <= 7),
        key=lambda d: (abs(fifths + d), abs(d)),
    )
    step = (4 * delta) % 7
    natural_fifths = [0, 2, 4, -1, 1, 3, 5][step]
    simple = STEP_SEMITONES[step] + (delta - natural_fifths) // 7
    return fifths + delta, step + 7 * ((semitones - simple) // 12)


def midi_number(step: str, alter: int, octave: int) -> int:
    return 12 * (octave + 1) + STEP_SEMITONES[STEPS.index(step)] + alter


def move_pitch(step: str, alter: int, octave: int, semitones: int, steps: int):
    """Moves a note by an interval, and respells it rather than add a double accidental."""
    midi = midi_number(step, alter, octave) + semitones
    where = STEPS.index(step) + 7 * octave + steps

    def spelled(at):
        name, high = STEPS[at % 7], at // 7
        return name, midi - midi_number(name, 0, high), high

    moved = spelled(where)
    if abs(moved[1]) > max(1, abs(alter)):
        moved = spelled(where + (1 if moved[1] > 0 else -1))
    return moved


def read_pitch(note: ET.Element):
    """A note's (step, alter, octave), or None for a rest."""
    pitch = note.find("pitch")
    if pitch is None:
        return None
    return (
        pitch.findtext("step"),
        int(float(pitch.findtext("alter") or 0)),
        int(pitch.findtext("octave")),
    )


def write_pitch(note: ET.Element, step: str, alter: int, octave: int) -> None:
    pitch = note.find("pitch")
    pitch.clear()
    ET.SubElement(pitch, "step").text = step
    if alter:
        ET.SubElement(pitch, "alter").text = str(alter)
    ET.SubElement(pitch, "octave").text = str(octave)


def order_note(note: ET.Element) -> None:
    """Puts <note> children in schema order (oemer writes <voice> too late)."""
    note[:] = sorted(note, key=lambda child: NOTE_ORDER.index(child.tag))


def set_child(parent: ET.Element, tag: str, text: str) -> None:
    """Sets a <note> child, inserting it in the order MusicXML requires."""
    child = parent.find(tag)
    if child is None:
        child = ET.SubElement(parent, tag)
    child.text = text
    order_note(parent)


def remove_children(parent: ET.Element, *tags: str) -> None:
    for child in list(parent):
        if child.tag in tags:
            parent.remove(child)


def choose_clef(clefs: List[str], places: List[int]) -> str:
    """The first clef that keeps most notes near the staff. `places` are steps above C0."""
    if not places:
        return clefs[0]
    average = sum(places) / len(places)
    near = (clef for clef in clefs if abs(average - CLEFS[clef][2]) <= FAR)
    return next(near, clefs[0])


def arrange(score: ET.Element, instrument_id: str) -> None:
    """
    Rewrites a one-part score, in place, as the part for an instrument.

    The score says itself how it is transposed, so parts saved for B-flat
    trumpet by earlier versions work as well as scores at concert pitch.
    """
    target = INSTRUMENTS[instrument_id]
    part = score.find("part")
    source = part.find("measure/attributes/transpose")
    read = 0
    if source is not None:
        read = int(source.findtext("chromatic")) + 12 * int(source.findtext("octave-change") or 0)
    semitones = read - sounds(target)

    fifths, steps = transposition(0, semitones)
    places = []
    for measure in part.findall("measure"):
        altered = {}
        for element in measure:
            key = element.find("key/fifths") if element.tag == "attributes" else None
            if key is not None:
                fifths, steps = transposition(int(key.text), semitones)
                key.text = str(fifths)
            pitch = read_pitch(element) if element.tag == "note" else None
            if pitch is None:
                continue
            step, alter, octave = move_pitch(*pitch, semitones, steps)
            write_pitch(element, step, alter, octave)
            places.append(STEPS.index(step) + 7 * octave)
            remove_children(element, "accidental")
            if element.find("tie[@type='stop']") is not None:
                continue  # the note it is tied to already shows the accidental
            if alter != altered.get((step, octave), key_alter(fifths, step)):
                set_child(element, "accidental", ACCIDENTALS[alter])
            altered[(step, octave)] = alter

    attributes = part.find("measure/attributes")
    # An untransposed part keeps the clef of its page at concert pitch, so a viola part stays readable.
    if instrument_id != "concert" or source is not None:
        sign, line, _ = CLEFS[choose_clef(target["clefs"], places)]
        attributes.find("clef/sign").text = sign
        attributes.find("clef/line").text = str(line)
    remove_children(attributes, "transpose")
    if sounds(target):
        shift = ET.SubElement(attributes, "transpose")
        for tag, field in (("diatonic", "diatonic"), ("chromatic", "chromatic"), ("octave-change", "octave")):
            if target[field] or tag != "octave-change":
                ET.SubElement(shift, tag).text = str(target[field])

    name_part(score, target)


def name_part(score: ET.Element, instrument: dict) -> None:
    score_part = score.find("part-list/score-part")
    score_part.clear()
    score_part.set("id", score.find("part").get("id"))
    ET.SubElement(score_part, "part-name").text = instrument["name"]
    player = ET.SubElement(score_part, "score-instrument", id="P1-I1")
    ET.SubElement(player, "instrument-name").text = instrument["name"]
    midi = ET.SubElement(score_part, "midi-instrument", id="P1-I1")
    ET.SubElement(midi, "midi-program").text = str(instrument["program"])


def out_of_range(score: ET.Element, instrument_id: str, beyond: int = 0) -> List[dict]:
    """The bar and name of every note the instrument does not normally reach, by more than some semitones."""
    low, high = INSTRUMENTS[instrument_id]["range"]
    found = []
    for measure in score.findall("part/measure"):
        for note in measure.findall("note"):
            pitch = read_pitch(note)
            if pitch and not low - beyond <= midi_number(*pitch) <= high + beyond:
                step, alter, octave = pitch
                found.append({"bar": measure.get("number"), "note": f"{step}{SIGNS.get(alter, '')}{octave}"})
    return found
