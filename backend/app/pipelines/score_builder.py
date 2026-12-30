"""
Rebuilds OMR output (MusicXML / MXL) into one B-flat trumpet part.

The OMR engine's own barlines are kept, so a misread rhythm stays inside its
bar and is reported, instead of shifting every bar after it. Only the standard
library is used.
"""

import copy
import difflib
import logging
import math
import zipfile
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import List, Optional

import defusedxml.ElementTree as ET

logger = logging.getLogger("trumpet_restorer")

STEPS = "CDEFGAB"
STEP_SEMITONES = [0, 2, 4, 5, 7, 9, 11]
MAJOR_FIFTHS = {
    "Cb": -7, "Gb": -6, "Db": -5, "Ab": -4, "Eb": -3, "Bb": -2, "F": -1,
    "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
}
ACCIDENTALS = {-2: "flat-flat", -1: "flat", 0: "natural", 1: "sharp", 2: "double-sharp"}
# Diatonic steps to move a note so it sits on the same staff line in treble clef.
CLEF_SHIFT = {("F", 4): 12, ("C", 3): 6, ("C", 4): 8}
# (quarter length, note type, dots)
REST_VALUES = [
    (Fraction(4), "whole", 0), (Fraction(3), "half", 1), (Fraction(2), "half", 0),
    (Fraction(3, 2), "quarter", 1), (Fraction(1), "quarter", 0),
    (Fraction(3, 4), "eighth", 1), (Fraction(1, 2), "eighth", 0),
    (Fraction(1, 4), "16th", 0), (Fraction(1, 8), "32nd", 0),
    (Fraction(1, 16), "64th", 0),
]
# Written B-flat trumpet range: F#3 (MIDI 54) to G6 (MIDI 91)
MIN_TPT_MIDI, MAX_TPT_MIDI = 54, 91


NOTE_ORDER = [
    "grace", "cue", "chord", "pitch", "unpitched", "rest", "duration", "tie",
    "instrument", "footnote", "level", "voice", "type", "dot", "accidental",
    "time-modification", "stem", "notehead", "notehead-text", "staff", "beam",
    "notations", "lyric", "play", "listen",
]


def key_fifths(name: str) -> int:
    """Converts a key name ('Bb', 'F#m', 'C') to sharps (+) or flats (-)."""
    name = name.strip()
    minor = len(name) > 1 and name.endswith("m")
    tonic = name[:-1] if minor else name
    if minor:
        minor_names = {"A": 0, "E": 1, "B": 2, "F#": 3, "C#": 4, "G#": 5, "D#": 6,
                       "D": -1, "G": -2, "C": -3, "F": -4, "Bb": -5, "Eb": -6}
        return minor_names[tonic]
    return MAJOR_FIFTHS[tonic]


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
    if semitones == 0:
        return fifths, 0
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


def load_musicxml(path: Path) -> ET.Element:
    """Reads a plain or compressed (.mxl) MusicXML file."""
    if Path(path).suffix.lower() == ".mxl":
        with zipfile.ZipFile(path) as archive:
            container = ET.fromstring(archive.read("META-INF/container.xml"))
            name = container.find(".//{*}rootfile").get("full-path")
            root = ET.fromstring(archive.read(name))
    else:
        root = ET.parse(path).getroot()
    if root.tag != "score-partwise":
        raise ValueError(f"Unsupported MusicXML layout '{root.tag}' in {path}")
    return root


def read_page(path: Path, page_number: int, warn=logger.warning) -> List[dict]:
    """Turns one page of OMR output into a list of measures."""
    root = load_musicxml(path)
    # oemer needs extra repairs; its files are signed with its name.
    from_oemer = any("Oemer" in (c.text or "") for c in root.iter("creator"))
    parts = root.findall("part")
    if not parts:
        return []
    if any(p.find(".//note/pitch") is not None for p in parts[1:]):
        warn(
            f"  Page {page_number}: OMR split the page into several parts; only the first "
            "is used. Compare with the original for missing lines."
        )

    measures: List[dict] = []
    divisions = 1
    fifths: Optional[int] = None      # the key believed to be on the page
    omr_fifths: Optional[int] = None  # the key the engine used to spell pitches
    time_sig = None
    clef_shift = 0
    skipped_staff = False
    pending_system = False

    for index, element in enumerate(parts[0].findall("measure")):
        new_system = index == 0 or element.find("print[@new-system='yes']") is not None
        measure = {"notes": [], "directions": [], "barlines": [], "page": page_number,
                   "new_system": new_system, "stray": None}
        cursor = Fraction(0)
        chord_onset = Fraction(0)
        length = Fraction(0)

        for child in element:
            if child.tag == "attributes":
                divisions = int(child.findtext("divisions") or divisions)
                if child.find("key/fifths") is not None:
                    omr_fifths = int(child.findtext("key/fifths"))
                    # oemer mistakes a loose accidental in mid-line for a new key.
                    if from_oemer and not new_system:
                        fifths = fifths or 0
                        if abs(omr_fifths) == 1 and omr_fifths != fifths:
                            measure["stray"] = omr_fifths
                    else:
                        fifths = omr_fifths
                if child.find("time/beats") is not None:
                    time_sig = (child.findtext("time/beats"), child.findtext("time/beat-type"))
                for clef in child.findall("clef"):
                    if clef.get("number", "1") == "1":
                        sign = (clef.findtext("sign"), int(clef.findtext("line") or 0))
                        clef_shift = CLEF_SHIFT.get(sign, 0)
                        if clef_shift:
                            warn(
                                f"  Page {page_number}: OMR read a {sign[0]} clef. Trumpet "
                                "music is in treble clef, so those notes were moved to "
                                "treble positions; check them."
                            )
            elif child.tag in ("backup", "forward"):
                amount = Fraction(int(child.findtext("duration") or 0), divisions)
                cursor += -amount if child.tag == "backup" else amount
                length = max(length, cursor)
            elif child.tag == "note":
                if child.findtext("staff", "1") != "1":
                    skipped_staff = skipped_staff or child.find("pitch") is not None
                    # Keep the cursor right for the backup that follows.
                    if child.find("chord") is None:
                        cursor += Fraction(int(child.findtext("duration") or 0), divisions)
                    continue
                duration = Fraction(int(child.findtext("duration") or 0), divisions)
                is_chord = child.find("chord") is not None
                onset = chord_onset if is_chord else cursor
                if not is_chord:
                    chord_onset = cursor
                    cursor += duration
                    length = max(length, cursor)
                pitch = None
                original_step = child.findtext("pitch/step")
                if child.find("pitch") is not None:
                    step = child.findtext("pitch/step")
                    alter = int(float(child.findtext("pitch/alter") or 0))
                    octave = int(child.findtext("pitch/octave"))
                    pitch = [step, alter, octave]
                    if clef_shift:
                        position = STEPS.index(step) + 7 * octave + clef_shift
                        pitch = [STEPS[position % 7], alter, position // 7]
                measure["notes"].append({
                    "element": child, "onset": onset, "duration": duration,
                    "pitch": pitch, "original_step": original_step, "voice": child.findtext("voice", "1"),
                    "grace": child.find("grace") is not None,
                })
            elif child.tag == "direction":
                measure["directions"].append((cursor, child))
            elif child.tag == "barline":
                measure["barlines"].append(child)

        # oemer writes bars with nothing in them; they would shift the whole piece.
        if not measure["notes"]:
            pending_system = pending_system or new_system
            continue
        measure["new_system"] = measure["new_system"] or pending_system
        pending_system = False
        measure.update(length=length, fifths=fifths, omr_fifths=omr_fifths, time=time_sig)
        measures.append(measure)

    if skipped_staff:
        warn(
            f"  Page {page_number}: OMR grouped some lines as a second staff; they were "
            "left out. Compare with the original for missing lines."
        )
    return measures


def single_line(measure: dict, number: int, warn=logger.warning) -> List[dict]:
    """A trumpet plays one note at a time: keep the top note and one timeline."""
    notes = measure["notes"]
    graces = [n for n in notes if n["grace"]]
    timed = [n for n in notes if not n["grace"]]

    def rank(item):
        return midi_number(*item["pitch"]) if item["pitch"] else -1

    top = {}
    for item in timed:
        current = top.get(item["onset"])
        if current is None or rank(item) > rank(current):
            top[item["onset"]] = item

    line, end, dropped = [], Fraction(0), 0
    # Pitched notes claim their time first; rests only fill what is left.
    for item in sorted(top.values(), key=lambda n: (n["pitch"] is None, n["onset"])):
        start, stop = item["onset"], item["onset"] + item["duration"]
        if any(start < o["onset"] + o["duration"] and o["onset"] < stop for o in line):
            dropped += item["pitch"] is not None
            continue
        line.append(item)
    line.sort(key=lambda n: n["onset"])

    if len({n["voice"] for n in timed}) > 1 and dropped:
        warn(f"  Measure {number}: {dropped} overlapping note(s) from OMR removed.")

    result = []
    for item in line:
        if item["onset"] > end:
            result.extend(rests(item["onset"] - end, end))
        result.extend(g for g in graces if g["onset"] == item["onset"])
        graces = [g for g in graces if g["onset"] != item["onset"]]
        result.append(item)
        end = item["onset"] + item["duration"]
    return result


def rests(length: Fraction, onset: Fraction) -> List[dict]:
    """Splits a gap into ordinary rest values."""
    out = []
    for value, kind, dots in REST_VALUES:
        while length >= value:
            out.append(make_rest(value, onset, kind, dots))
            onset += value
            length -= value
    if length > 0:
        out.append(make_rest(length, onset, None, 0))
    return out


def make_rest(duration, onset, kind, dots, full_measure=False) -> dict:
    element = ET.Element("note")
    rest = ET.SubElement(element, "rest")
    if full_measure:
        rest.set("measure", "yes")
    ET.SubElement(element, "duration")
    if kind:
        ET.SubElement(element, "type").text = kind
    for _ in range(dots):
        ET.SubElement(element, "dot")
    return {"element": element, "onset": onset, "duration": Fraction(duration),
            "pitch": None, "voice": "1", "grace": False}


def bar_length(time_sig) -> Fraction:
    beats, beat_type = time_sig
    return Fraction(sum(int(b) for b in beats.split("+")) * 4, int(beat_type))


def choose_time(measures: List[dict], override: Optional[str]):
    """Picks the starting time signature, checking it against the bar contents."""
    if override:
        return tuple(override.split("/"))
    detected = next((m["time"] for m in measures if m["time"]), None)
    lengths = Counter(m["length"] for m in measures if m["length"])
    common, count = lengths.most_common(1)[0] if lengths else (None, 0)
    # Only trust the bar contents when most bars agree.
    reliable = count >= 3 and count > 0.6 * sum(lengths.values())

    if detected:
        if reliable and common != bar_length(detected):
            logger.warning(
                f"  Time signature reads {detected[0]}/{detected[1]}, but most bars hold "
                f"{float(common):g} quarter beats. Check it, or set it in the sidebar."
            )
        return detected
    if reliable:
        guess = {Fraction(4): ("4", "4"), Fraction(3): ("3", "4"), Fraction(2): ("2", "4")}
        # Three quarter beats is 6/8 when notes group around the middle of the bar.
        onsets = Counter(n["onset"] for m in measures for n in m["notes"])
        if common == 3 and onsets[Fraction(3, 2)] > onsets[Fraction(1)] + onsets[Fraction(2)]:
            guess[common] = ("6", "8")
        if common in guess:
            logger.warning(
                f"  No Time Signature detected. Using {guess[common][0]}/{guess[common][1]} "
                "because most bars have that length. Set it in the sidebar if that is wrong."
            )
            return guess[common]
    logger.warning("  No Time Signature detected (possibly torn off). Defaulting to 4/4.")
    return ("4", "4")


def signature(measure: dict) -> tuple:
    """What a bar says (pitches and lengths), for comparing two readings of it."""
    return tuple(
        (tuple(n["pitch"]) if n["pitch"] else None, n["duration"])
        for n in single_line(measure, 0, warn=lambda message: None) if not n["grace"]
    )


def filled_length(measure: dict) -> Fraction:
    line = single_line(measure, 0, warn=lambda message: None)
    return max((n["onset"] + n["duration"] for n in line), default=Fraction(0))


def combine_readings(readings: List[List[dict]], bar: Optional[Fraction] = None):
    """
    Merges several OMR readings of one page by voting bar by bar.

    A reading whose bar has the right number of beats beats one that does not;
    among those, the version most readings agree on wins. Returns the measures
    and the positions where the readings disagreed.
    """
    if len(readings) == 1:
        return readings[0], set()
    if bar is None:
        lengths = Counter(filled_length(m) for r in readings for m in r)
        lengths.pop(Fraction(0), None)
        bar = lengths.most_common(1)[0][0] if lengths else Fraction(4)

    def quality(reading):
        good = sum(filled_length(m) == bar for m in reading)
        notes = sum(n["pitch"] is not None for m in reading for n in m["notes"])
        return (good - (len(reading) - good), notes)

    best = max(range(len(readings)), key=lambda i: quality(readings[i]))
    base = readings[best]
    base_signatures = [signature(m) for m in base]
    options = [[(m, sig)] for m, sig in zip(base, base_signatures)]

    for index, other in enumerate(readings):
        if index == best:
            continue
        # Same number of bars: the barlines agree, so compare bar for bar.
        # Otherwise line the bars up by what they contain.
        opcodes = [("replace", 0, len(base), 0, len(other))]
        if len(other) != len(base):
            opcodes = difflib.SequenceMatcher(
                a=base_signatures, b=[signature(m) for m in other], autojunk=False
            ).get_opcodes()
        for tag, a1, a2, b1, b2 in opcodes:
            if tag == "equal" or (tag == "replace" and a2 - a1 == b2 - b1):
                for a, b in zip(range(a1, a2), range(b1, b2)):
                    options[a].append((other[b], signature(other[b])))

    merged, disputed = [], set()
    for position, choices in enumerate(options):
        right = [c for c in choices if filled_length(c[0]) == bar] or choices
        votes = Counter(sig for _, sig in right)
        chosen = max(right, key=lambda c: votes[c[1]])[0]  # ties keep the base reading
        if len({sig for _, sig in choices}) > 1:
            disputed.add(position)
        kept = dict(chosen)
        kept["new_system"] = base[position]["new_system"]
        merged.append(kept)
    return merged, disputed


def repair_barlines(measures: List[dict], bar: Fraction) -> List[dict]:
    """
    Fixes bars the engine cut wrongly: a missed barline leaves one double-length
    bar, and a stem read as a barline leaves two short halves.
    """
    result: List[dict] = []
    for measure in measures:
        line, length = measure["line"], measure["duration"] if "duration" in measure else measure["duration"] if "duration" in measure else measure.get("duration", Fraction(0))
        # Recompute length from line if not stored
        if "length" not in measure or measure["length"] is None:
            length = max((n["onset"] + n["duration"] for n in line), default=Fraction(0))
        else:
            length = measure["length"]
        count = length / bar
        if count.denominator == 1 and 2 <= count <= 3:
            onsets = {n["onset"] for n in line}
            if all(bar * i in onsets for i in range(1, int(count))):
                for i in range(int(count)):
                    part = dict(measure, length=bar)
                    part["line"] = [
                        dict(n, onset=n["onset"] - bar * i)
                        for n in line if bar * i <= n["onset"] < bar * (i + 1)
                    ]
                    part["new_system"] = measure["new_system"] and i == 0
                    part["directions"] = [
                        (t - bar * i, d) for t, d in measure["directions"]
                        if bar * i <= t < bar * (i + 1)
                    ]
                    part["barlines"] = [
                        b for b in measure["barlines"]
                        if (b.get("location") == "left" and i == 0)
                        or (b.get("location") != "left" and i == count - 1)
                    ]
                    part["stray"] = measure["stray"] if i == 0 else None
                    result.append(part)
                logger.info("  Restored a barline the OMR engine missed.")
                continue

        previous = result[-1] if result else None
        if (previous and 0 < length < bar and 0 < previous["length"] < bar
                and previous["length"] + length == bar
                and not measure["new_system"] and measure["page"] == previous["page"]
                and not previous["barlines"] and not measure["barlines"]
                and previous["omr_fifths"] == measure["omr_fifths"]):
            shift = previous["length"]
            previous["line"] = previous["line"] + [
                dict(n, onset=n["onset"] + shift) for n in line
            ]
            previous["directions"] = previous["directions"] + [
                (t + shift, d) for t, d in measure["directions"]
            ]
            previous["length"] = bar
            logger.warning("  Joined two half bars split by a false barline; check them.")
            continue
        result.append(dict(measure))
    return result


def drop_false_dot(line: List[dict], excess: Fraction) -> bool:
    """
    Removes a speck read as a dot: when a bar is too long by exactly what one
    dot adds, that dot cannot be real. The last such dot is removed.
    """
    for index in range(len(line) - 1, -1, -1):
        item = line[index]
        if item["element"].find("dot") is None or item["duration"] / 3 != excess:
            continue
        element = copy.deepcopy(item["element"])
        remove_children(element, "dot")
        line[index] = dict(item, element=element, duration=item["duration"] - excess)
        for later in range(index + 1, len(line)):
            line[later] = dict(line[later], onset=line[later]["onset"] - excess)
        return True
    return False


def order_note(note: ET.Element) -> None:
    """Puts <note> children in schema order (oemer writes <voice> too late)."""
    note[:] = sorted(note, key=lambda child: NOTE_ORDER.index(child.tag))


def set_child(parent: ET.Element, tag: str, text: str) -> None:
    """Sets a <note> child, inserting it in the order MusicXML requires."""
    order_note(parent)
    child = parent.find(tag)
    if child is None:
        child = ET.Element(tag)
        position = next(
            (i for i, other in enumerate(parent) if NOTE_ORDER.index(other.tag) > NOTE_ORDER.index(tag)),
            len(parent),
        )
        parent.insert(position, child)
    child.text = text


def remove_children(parent: ET.Element, *tags: str) -> None:
    for child in list(parent):
        if child.tag in tags:
            parent.remove(child)


def build_score(
    xml_paths: List,
    output_xml_path: Path,
    title: str,
    composer: Optional[str] = None,
    override_key: Optional[str] = None,
    override_time: Optional[str] = None,
    transpose_semitones: int = 0,
    mark_cutoffs: bool = False,
) -> Path:
    """
    Merges OMR pages into one B-flat trumpet part and writes MusicXML.

    Each entry of xml_paths is one page: a file, or a list of files holding
    different readings of that page, which are merged bar by bar.
    """
    wanted = bar_length(tuple(override_time.split("/"))) if override_time else None
    measures: List[dict] = []
    for index, page in enumerate(xml_paths):
        paths = page if isinstance(page, (list, tuple)) else [page]
        heard: List[str] = []
        readings = [read_page(p, index + 1, warn=heard.append) for p in paths]
        for message in dict.fromkeys(heard):
            logger.warning(message)
        merged, disputed = combine_readings([r for r in readings if r], wanted)
        for position, measure in enumerate(merged):
            measure["disputed"] = position in disputed
        measures.extend(merged)
    if not any(n["pitch"] for m in measures for n in m["notes"]):
        raise ValueError(
            "OMR found no notes. Try a sharper, flatter scan or the other OMR engine."
        )

    forced_fifths = key_fifths(override_key) if override_key else None
    first_fifths = next((m["fifths"] for m in measures if m["fifths"] is not None), None)
    if forced_fifths is None and first_fifths is None:
        logger.warning(
            "  No Key Signature detected (possibly torn off). Defaulting to C major / 0 sharps."
        )
        first_fifths = 0

    for index, measure in enumerate(measures):
        measure["line"] = single_line(measure, index + 1)
        measure["length"] = max(
            (n["onset"] + n["duration"] for n in measure["line"]), default=Fraction(0)
        )

    active_time = choose_time(measures, override_time)
    measures = repair_barlines(measures, bar_length(active_time))
    written_fifths = written_time = previous_read = None
    number = 0
    out_measures = []

    for index, measure in enumerate(measures):
        line = measure["line"]
        if not override_time and measure["time"] and index:
            if measure["time"] != measures[index - 1]["time"]:
                active_time = measure["time"]
        bar = bar_length(active_time)

        read_fifths = measure["fifths"]
        if forced_fifths is not None:
            source_fifths = forced_fifths
        else:
            source_fifths = read_fifths if read_fifths is not None else first_fifths
        if (forced_fifths is None and previous_read is not None
                and source_fifths != previous_read):
            logger.warning(
                f"  Measure {number + 1}: OMR read a key signature change. Check it is real."
            )
        previous_read = source_fifths
        target_fifths, steps = transposition(source_fifths, transpose_semitones)

        is_pickup = index == 0 and len(measures) > 1 and 0 < measure["length"] < bar
        if not is_pickup:
            number += 1
        label = 0 if is_pickup else number

        element = ET.Element("measure", number=str(label))
        if is_pickup:
            element.set("implicit", "yes")
            logger.info("  First bar is short; treated as a pickup.")
        if target_fifths != written_fifths or active_time != written_time:
            attributes = ET.SubElement(element, "attributes")
            if index == 0:
                ET.SubElement(attributes, "divisions")
            if target_fifths != written_fifths:
                key = ET.SubElement(attributes, "key")
                ET.SubElement(key, "fifths").text = str(target_fifths)
            if active_time != written_time:
                time = ET.SubElement(attributes, "time")
                ET.SubElement(time, "beats").text = active_time[0]
                ET.SubElement(time, "beat-type").text = active_time[1]
            if index == 0:
                clef = ET.SubElement(attributes, "clef")
                ET.SubElement(clef, "sign").text = "G"
                ET.SubElement(clef, "line").text = "2"
                shift = ET.SubElement(attributes, "transpose")
                ET.SubElement(shift, "diatonic").text = "-1"
                ET.SubElement(shift, "chromatic").text = "-2"
            written_fifths, written_time = target_fifths, active_time

        if measure["disputed"]:
            logger.warning(
                f"  Measure {label} (page {measure['page']}): the OMR passes disagreed; "
                "compare it with the original."
            )

        # A lone rest means "rest the whole bar", whatever length OMR gave it.
        if not any(n["pitch"] for n in line) and (len(line) <= 1 or measure["length"] < bar):
            line = [make_rest(bar, Fraction(0), None, 0, full_measure=True)]
            measure["length"] = bar

        if measure["length"] > bar and drop_false_dot(line, measure["length"] - bar):
            measure["length"] = bar
        short = bar - measure["length"]
        cutoff_at = None
        if short > 0 and not is_pickup:
            cutoff_at = len(line)
            line = line + rests(short, measure["length"])
            logger.warning(
                f"  Measure {label} (page {measure['page']}): {float(short):g} beat(s) "
                "missing; filled with rests."
            )
        elif short < 0:
            logger.warning(
                f"  Measure {label} (page {measure['page']}): {float(-short):g} beat(s) too "
                "many. OMR likely misread a rhythm."
            )

        # An OMR key that differs from the chosen one changes what unmarked notes mean.
        omr_fifths = measure["omr_fifths"] or 0
        stray = measure["stray"]
        if stray:
            logger.warning(
                f"  Measure {label}: read a loose accidental as a key change; it was applied "
                "to the first note only. Check it."
            )
        sounding = {}
        directions = list(measure["directions"])
        for barline in measure["barlines"]:
            if barline.get("location") == "left":
                element.append(copy.deepcopy(barline))

        for position, item in enumerate(line):
            while directions and directions[0][0] <= item["onset"]:
                direction = copy.deepcopy(directions.pop(0)[1])
                remove_children(direction, "offset", "staff", "voice")
                element.append(direction)
            if mark_cutoffs and position == cutoff_at:
                direction = ET.SubElement(element, "direction", placement="above")
                words = ET.SubElement(ET.SubElement(direction, "direction-type"), "words")
                words.set("font-size", "8")
                words.text = "[cutoff]"

            note = copy.deepcopy(item["element"])
            remove_children(note, "chord", "staff", "accidental")
            rest = note.find("rest")
            if rest is not None and not (len(line) == 1 and item["duration"] == bar):
                # oemer marks every rest as a whole-bar rest and gives no type.
                rest.attrib.pop("measure", None)
                for value, kind, dots in REST_VALUES:
                    if value == item["duration"]:
                        remove_children(note, "type", "dot")
                        set_child(note, "type", kind)
                        for _ in range(dots):
                            ET.SubElement(note, "dot")
            if item["pitch"]:
                step, alter, octave = item["pitch"]
                marked = item["element"].find("accidental") is not None
                if not marked and alter == key_alter(omr_fifths, item.get("original_step") or step):
                    alter = key_alter(source_fifths, step)
                if stray:
                    alter, stray = stray, None
                if transpose_semitones:
                    midi = midi_number(step, alter, octave) + transpose_semitones
                    where = STEPS.index(step) + 7 * octave + steps
                    step, octave = STEPS[where % 7], where // 7
                    alter = midi - midi_number(step, 0, octave)

                pitch = note.find("pitch")
                pitch.clear()
                ET.SubElement(pitch, "step").text = step
                if alter:
                    ET.SubElement(pitch, "alter").text = str(alter)
                ET.SubElement(pitch, "octave").text = str(octave)

                expected = sounding.get((step, octave), key_alter(target_fifths, step))
                if alter != expected and alter in ACCIDENTALS:
                    set_child(note, "accidental", ACCIDENTALS[alter])
                sounding[(step, octave)] = alter

                if not MIN_TPT_MIDI <= midi_number(step, alter, octave) <= MAX_TPT_MIDI:
                    sign = {-2: "bb", -1: "b", 1: "#", 2: "##"}.get(alter, "")
                    logger.warning(
                        f"  Range check (Measure {label}): written {step}{sign}{octave} is "
                        "outside standard trumpet range (F#3-G6) — check for torn-edge smudge."
                    )
            if not item["grace"]:
                set_child(note, "voice", "1")
            order_note(note)
            element.append(note)
            item["out"] = note

        for _, direction in directions:
            extra = copy.deepcopy(direction)
            remove_children(extra, "offset", "staff", "voice")
            element.append(extra)
        for barline in measure["barlines"]:
            if barline.get("location") != "left":
                element.append(copy.deepcopy(barline))
        out_measures.append((element, line))

    # One shared time unit for the whole score, so pages with different units merge.
    divisions = 1
    for _, line in out_measures:
        for item in line:
            d = item["duration"].denominator
            divisions = divisions * d // math.gcd(divisions, d)
    for element, line in out_measures:
        for item in line:
            if not item["grace"]:
                set_child(item["out"], "duration", str(int(item["duration"] * divisions)))
    out_measures[0][0].find("attributes/divisions").text = str(divisions)

    score = ET.Element("score-partwise", version="3.1")
    ET.SubElement(ET.SubElement(score, "work"), "work-title").text = title
    if composer:
        identification = ET.SubElement(score, "identification")
        ET.SubElement(identification, "creator", type="composer").text = composer
    score_part = ET.SubElement(ET.SubElement(score, "part-list"), "score-part", id="P1")
    ET.SubElement(score_part, "part-name").text = "B♭ Trumpet"
    ET.SubElement(score_part, "part-abbreviation").text = "B♭ Tpt."
    instrument = ET.SubElement(score_part, "midi-instrument", id="P1-I1")
    ET.SubElement(instrument, "midi-program").text = "57"
    part = ET.SubElement(score, "part", id="P1")
    part.extend(element for element, _ in out_measures)

    ET.ElementTree(score).write(output_xml_path, encoding="UTF-8", xml_declaration=True)
    logger.info(f"Saved clean MusicXML score to: {output_xml_path}")
    return Path(output_xml_path)