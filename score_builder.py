"""
Rebuilds OMR output (MusicXML / MXL) into one clean line of music at concert pitch.

The OMR engine's own barlines are kept, so a misread rhythm stays inside its
bar and is reported, instead of shifting every bar after it. Only the standard
library is used.
"""

import copy
import difflib
import json
import logging
import math
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import Callable, List, Optional

from instruments import (
    CLEFS, INSTRUMENTS, STEPS, arrange, key_alter, midi_number, order_note, out_of_range,
    remove_children, set_child, sounds, write_pitch,
)

logger = logging.getLogger("sheet_music_restorer")

MAJOR_FIFTHS = {
    "Cb": -7, "Gb": -6, "Db": -5, "Ab": -4, "Eb": -3, "Bb": -2, "F": -1,
    "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
}
# (quarter length, note type, dots)
REST_VALUES = [
    (Fraction(4), "whole", 0), (Fraction(3), "half", 1), (Fraction(2), "half", 0),
    (Fraction(3, 2), "quarter", 1), (Fraction(1), "quarter", 0),
    (Fraction(3, 4), "eighth", 1), (Fraction(1, 2), "eighth", 0),
    (Fraction(1, 4), "16th", 0), (Fraction(1, 8), "32nd", 0),
    (Fraction(1, 16), "64th", 0),
]
NOTICES = "bars-to-check"  # the <miscellaneous-field> that keeps what to compare with the page


class CannotRead(ValueError):
    """The file cannot be read, with a message written for the player."""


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
        raise ValueError(f"Unsupported MusicXML layout '{root.tag}' in {Path(path).name}")
    return root


def read_page(path: Path, page_number: int, instrument: dict, notice: Callable) -> List[dict]:
    """Turns one page of OMR output into a list of measures, as the instrument reads them."""
    clefs = instrument["clefs"]
    root = load_musicxml(path)
    # oemer needs extra repairs; its files are signed with its name.
    from_oemer = any("Oemer" in (c.text or "") for c in root.iter("creator"))
    parts = root.findall("part")
    if not parts:
        return []
    if any(p.find(".//note/pitch") is not None for p in parts[1:]):
        notice(f"Page {page_number} has several parts. Only the first was kept.")

    measures: List[dict] = []
    divisions = 1
    fifths: Optional[int] = None      # the key believed to be on the page
    omr_fifths: Optional[int] = None  # the key the engine used to spell pitches
    time_sig = None
    clef, clef_shift = clefs[0], 0
    left_out = {f.get("name"): f.text for f in root.iter("miscellaneous-field")}
    skipped_staff = "joined-staves" in left_out
    if "lost-staves" in left_out:
        count = int(left_out["lost-staves"])
        notice(f"Page {page_number}: " + ("1 line of music could not be read and is missing." if count == 1
                                          else f"{count} lines of music could not be read and are missing."))
    if "uncounted-rests" in left_out:
        count = int(left_out["uncounted-rests"])
        notice(f"Page {page_number}: " + (
            "the number over a long rest could not be read. The rest was written as one bar." if count == 1
            else f"the numbers over {count} long rests could not be read. Each rest was written as one bar."))
    pending_system = False
    tied = None

    for index, element in enumerate(parts[0].findall("measure")):
        new_system = index == 0 or element.find("print[@new-system='yes']") is not None
        measure = {"notes": [], "directions": [], "barlines": [], "page": page_number,
                   "new_system": new_system, "stray": None, "chords": False}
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
                for sign in child.findall("clef"):
                    if sign.get("number", "1") == "1":
                        clef, clef_shift = place_clef(sign, clef, instrument, page_number, notice)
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
                # A tied note keeps the sharp or flat of the note it is tied to, even in a new bar.
                ties = {tie.get("type") for tie in child.findall("tie")}
                if pitch and tied and "stop" in ties and (tied[0], tied[2]) == (pitch[0], pitch[2]):
                    pitch[1] = tied[1]
                if pitch:
                    tied = pitch if "start" in ties else None
                measure["notes"].append({
                    "element": child, "onset": onset, "duration": duration,
                    "pitch": pitch, "original_step": original_step, "voice": child.findtext("voice", "1"),
                    "grace": child.find("grace") is not None,
                    # copisteria fills up a bar with a rest that it hides, because the page does not show it.
                    "gap": child.get("print-object") == "no" and child.find("rest") is not None,
                })
            elif child.tag == "direction":
                measure["directions"].append((cursor, child))
            elif child.tag == "barline":
                measure["barlines"].append(child)

        if not measure["notes"] and length and not from_oemer:
            measure["notes"].append(dict(make_rest(length, Fraction(0), None, 0), gap=True))
        # oemer writes bars with nothing in them; they would shift the whole piece.
        if not measure["notes"]:
            pending_system = pending_system or new_system
            continue
        measure["new_system"] = measure["new_system"] or pending_system
        pending_system = False
        measure.update(length=length, fifths=fifths, omr_fifths=omr_fifths, time=time_sig, clef=clef)
        measures.append(measure)

    if skipped_staff:
        notice(
            f"Page {page_number} has several staves played together, such as a piano's two hands. "
            "Only the top staff was kept."
        )
    return measures


def place_clef(sign: ET.Element, current: str, instrument: dict, page_number: int, notice: Callable):
    """Returns the clef the page must have, and the steps to move notes that were read in another."""
    clefs = instrument["clefs"]
    where = (sign.findtext("sign"), int(sign.findtext("line") or 0))
    read = next((name for name, (*place, _) in CLEFS.items() if tuple(place) == where), "treble")
    guessed = sign.get("print-object") == "no"  # the reader saw no clef
    clef = current if guessed else read if read in clefs else clefs[0]
    if guessed:
        notice(f"Page {page_number}: no clef was found at the start, so {clef} clef was used.")
    elif clef != read:
        notice(
            f"Page {page_number}: a {read} clef was read, which {instrument['name']} parts do not "
            f"use. Its notes were taken as {clef} clef."
        )
    shift = CLEFS[clef][2] - CLEFS[read][2]
    if instrument["octave"]:
        # With a small 8 on the clef, the reader gives the octave that is heard.
        shift -= 7 * int(sign.findtext("clef-octave-change") or 0)
    return clef, shift


def single_line(measure: dict) -> List[dict]:
    """Keeps the top note and one timeline, and marks the measure when that leaves notes out."""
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

    line, end = [], Fraction(0)
    # Pitched notes claim their time first; rests only fill what is left.
    for item in sorted(top.values(), key=lambda n: (n["pitch"] is None, n["onset"])):
        start, stop = item["onset"], item["onset"] + item["duration"]
        if any(start < o["onset"] + o["duration"] and o["onset"] < stop for o in line):
            continue
        line.append(item)
    line.sort(key=lambda n: n["onset"])

    pitched = sum(n["pitch"] is not None for n in timed)
    measure["chords"] = pitched > sum(n["pitch"] is not None for n in line)

    result = []
    for item in line:
        if item["onset"] > end:
            result.extend(dict(r, gap=True) for r in rests(item["onset"] - end, end))
        result.extend(g for g in graces if g["onset"] == item["onset"])
        graces = [g for g in graces if g["onset"] != item["onset"]]
        if item.get("gap"):
            result.extend(dict(r, gap=True) for r in rests(item["duration"], item["onset"]))
        else:
            result.append(item)
        end = item["onset"] + item["duration"]
    return result


def rests(length: Fraction, onset: Fraction) -> List[dict]:
    """Splits a gap into ordinary rest values. A gap in a triplet stays whole, for complete_tuplets to write."""
    if length.denominator & (length.denominator - 1):
        return [make_rest(length, onset, None, 0)]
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


def choose_time(measures: List[dict], override: Optional[str], notice: Callable):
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
            notice(
                f"The time signature was read as {detected[0]}/{detected[1]}, but most bars hold "
                f"{float(common):g} quarter notes."
            )
        return detected
    if reliable:
        guess = {Fraction(4): ("4", "4"), Fraction(3): ("3", "4"), Fraction(2): ("2", "4")}
        # Three quarter beats is 6/8 when notes group around the middle of the bar.
        onsets = Counter(n["onset"] for m in measures for n in m["notes"])
        if common == 3 and onsets[Fraction(3, 2)] > onsets[Fraction(1)] + onsets[Fraction(2)]:
            guess[common] = ("6", "8")
        if common in guess:
            notice(
                f"No time signature was found. {guess[common][0]}/{guess[common][1]} fits most bars, "
                "so it was used."
            )
            return guess[common]
    notice("No time signature was found, so 4/4 was used.")
    return ("4", "4")


def signature(measure: dict) -> tuple:
    """What a bar says (pitches and lengths), for comparing two readings of it."""
    return tuple(
        (tuple(n["pitch"]) if n["pitch"] else None, n["duration"])
        for n in single_line(measure) if not n["grace"]
    )


def filled_length(measure: dict) -> Fraction:
    line = single_line(measure)
    return max((n["onset"] + n["duration"] for n in line), default=Fraction(0))


def settle_keys(readings: List[List[dict]]) -> None:
    """Replaces a key that only some readings of a page have by the commonest one they all have."""
    if not readings:
        return
    shared = set.intersection(*({m["fifths"] for m in reading} for reading in readings)) - {None}
    if not shared:
        return
    counts = Counter(m["fifths"] for reading in readings for m in reading)
    commonest = max(shared, key=lambda fifths: counts[fifths])
    for measure in (m for reading in readings for m in reading):
        if measure["fifths"] is not None and measure["fifths"] not in shared:
            measure["fifths"] = commonest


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


def repair_barlines(measures: List[dict], time: tuple, fixed: bool) -> List[dict]:
    """
    Fixes bars the engine cut wrongly: a missed barline leaves one double-length
    bar, and a stem read as a barline leaves two short halves.
    """
    result: List[dict] = []
    for index, measure in enumerate(measures):
        if not fixed and index and measure["time"] and measure["time"] != measures[index - 1]["time"]:
            time = measure["time"]
        bar = bar_length(time)
        line, length = measure["line"], measure["length"]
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
            previous["joined"] = True
            previous["chords"] = previous["chords"] or measure["chords"]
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


def lengthen_short_note(line: List[dict]) -> Optional[dict]:
    """
    Doubles the last note under a beam when an equal gap follows it, which a full bar does not
    have. The slashes of a tremolo look like more beams, so its notes are read too short.
    Returns the note when there was one.
    """
    for index, (item, after) in enumerate(zip(line, line[1:])):
        element, double = item["element"], item["duration"] * 2
        if (item["pitch"] is None or item["grace"] or not after.get("gap") or after["duration"] != item["duration"]
                or double not in (Fraction(1, 2), Fraction(1, 4)) or element.findtext("beam[@number='1']") != "end"):
            continue
        element = copy.deepcopy(element)
        beams = 1 if double == Fraction(1, 2) else 2
        for beam in element.findall("beam"):
            if int(beam.get("number")) > beams:
                element.remove(beam)
        remove_children(element, "dot")
        set_child(element, "type", next(kind for value, kind, _ in REST_VALUES if value == double))
        line[index:index + 2] = [dict(item, element=element, duration=double)]
        return line[index]
    return None


def stretch_hairpins(directions: List[tuple], line: List[dict]) -> List[tuple]:
    """A hairpin printed between the last note and the bar line starts on that note, or it would have no length."""
    kind = lambda direction: next((w.get("type") for w in direction.iter("wedge")), None)
    moved = []
    for index, (time, direction) in enumerate(directions):
        if kind(direction) in ("crescendo", "diminuendo") and \
                next((t for t, d in directions[index + 1:] if kind(d) == "stop"), None) == time:
            time = max((item["onset"] for item in line if item["onset"] < time), default=time)
        moved.append((time, direction))
    return sorted(moved, key=lambda entry: entry[0])


def complete_tuplets(line: List[dict]) -> bool:
    """
    Groups triplets and the like again from the note lengths, and fills a group that misses a
    note with a rest. MuseScore refuses the whole score if one group is broken, and the
    groups that the reader marks can be. Returns True when a rest was added.
    """
    def is_power_of_two(value: Fraction) -> bool:
        return value.numerator & (value.numerator - 1) == 0 and value.denominator & (value.denominator - 1) == 0

    def printed(item) -> tuple:
        """(notes in the group, the ratio of printed to sounding length)"""
        count = int(item["element"].findtext("time-modification/actual-notes") or 0)
        normal = int(item["element"].findtext("time-modification/normal-notes") or 0)
        if count > 0 and normal > 0 and is_power_of_two(Fraction(1, (item["duration"] * count / normal).denominator)):
            return count, Fraction(count, normal)
        odd = item["duration"].denominator
        while odd % 2 == 0:
            odd //= 2
        return odd, Fraction(odd, 2 ** (odd.bit_length() - 1))

    def closes(lengths: List[Fraction], count: int) -> bool:
        unit = sum(lengths) / count
        return is_power_of_two(unit) and unit >= min(lengths)

    out, padded, onset = [], False, Fraction(0)
    while line:
        count, ratio = (1, Fraction(1)) if line[0]["grace"] else printed(line[0])
        size, fill = 1, Fraction(0)
        if ratio != 1:
            run = []
            for item in line:
                if not item["grace"] and printed(item)[1] != ratio:
                    break
                run.append(item)
            lengths = [n["duration"] * ratio for n in run if not n["grace"]]
            for count in (count, ratio.numerator):
                timed = next((t for t in range(1, len(lengths) + 1) if closes(lengths[:t], count)), None)
                if timed:
                    break
            else:
                timed, unit = len(lengths), Fraction(1, 16)
                while unit < min(lengths) or unit * count < sum(lengths):
                    unit *= 2
                fill = unit * count - sum(lengths)
                padded = True
            size = [i for i, n in enumerate(run, 1) if not n["grace"]][timed - 1]

        group = []
        for item in line[:size]:
            written = item["duration"] * ratio
            if ratio != 1 and not item["grace"] and item["element"].find("type") is None:
                group.extend(rests(written, onset))  # a gap inside the group
            else:
                group.append(dict(item, element=copy.deepcopy(item["element"]), duration=written))
        group.extend(rests(fill, onset))
        del line[:size]

        timed_notes = [n for n in group if not n["grace"]]
        for item in group:
            element = item["element"]
            for notations in element.findall("notations"):
                remove_children(notations, "tuplet")
            item.update(onset=onset, duration=item["duration"] / ratio)
            onset += item["duration"]
            remove_children(element, "time-modification")
            if ratio == 1 or item["grace"]:
                continue
            modification = ET.SubElement(element, "time-modification")
            ET.SubElement(modification, "actual-notes").text = str(count)
            ET.SubElement(modification, "normal-notes").text = str(count / ratio)
            for mark, edge in (("start", timed_notes[0]), ("stop", timed_notes[-1])):
                if item is edge:
                    notations = element.find("notations")
                    if notations is None:
                        notations = ET.SubElement(element, "notations")
                    ET.SubElement(notations, "tuplet", type=mark)
        out.extend(group)
    line[:] = out
    return padded


def join_rests(score: ET.Element) -> bool:
    """
    Marks runs of empty bars as one long rest, in place, and tells whether it changed anything.

    The bars stay in the file, so numbering and playback do not change. A rehearsal mark,
    a new key or time, a repeat or a double bar starts a new rest, as in print.
    """
    if score.find(".//multiple-rest") is not None:
        return False
    runs, running = [], False
    for measure in score.iterfind("part/measure"):
        notes = measure.findall("note")
        if measure.get("number") == "0" or not notes or any(
            note.find("rest") is None or note.find("notations") is not None for note in notes
        ):
            running = False
            continue
        others = [e for e in measure if e.tag != "note"]
        closing = [e for e in others if e.tag == "barline" and e.get("location") != "left"]
        if running and len(others) == len(closing):
            runs[-1].append(measure)
        else:
            runs.append([measure])
        running = not closing

    runs = [run for run in runs if len(run) > 1]
    for run in runs:
        for measure in run:
            first, *rest = measure.findall("note")
            total = sum(int(note.findtext("duration")) for note in (first, *rest))
            for note in rest:
                measure.remove(note)
            remove_children(first, "type", "dot", "time-modification")
            first.find("rest").set("measure", "yes")
            set_child(first, "duration", str(total))
        attributes = ET.Element("attributes")
        ET.SubElement(ET.SubElement(attributes, "measure-style"), "multiple-rest").text = str(len(run))
        run[0].insert(list(run[0]).index(run[0].find("note")), attributes)
    return bool(runs)


def build_score(
    xml_paths: List,
    output_xml_path: Path,
    title: str,
    composer: Optional[str] = None,
    override_key: Optional[str] = None,
    override_time: Optional[str] = None,
    written_for: str = "concert",
    mark_cutoffs: bool = False,
) -> Path:
    """
    Merges OMR pages into one line of music and writes it at concert pitch.

    Each entry of xml_paths is one page: a file, or a list of files holding
    different readings of that page, which are merged bar by bar. The pages were
    written for the instrument `written_for`, and override_key is the key they print.
    An empty list is a page that could not be read.
    """
    instrument = INSTRUMENTS[written_for]
    notices: dict = {}

    def notice(text: str, bar: Optional[int] = None) -> None:
        bars = notices.setdefault(text, [])
        if bar is not None and bar not in bars:
            bars.append(bar)
        logger.warning(f"  {text}" if bar is None else f"  Measure {bar}: {text}")

    wanted = bar_length(tuple(override_time.split("/"))) if override_time else None
    measures: List[dict] = []
    for index, page in enumerate(xml_paths):
        paths = page if isinstance(page, (list, tuple)) else [page]
        if not measures:
            # oemer signs its files as if it were the composer.
            header = {c.get("type"): c.text for p in paths for c in load_musicxml(p).iterfind("identification/creator")
                      if c.text and "Oemer" not in c.text}
        readings = [read_page(p, index + 1, instrument, notice) for p in paths]
        readings = [r for r in readings if r]
        if not readings:
            notice(f"Page {index + 1} was left out, because no notes could be read on it. If it has music, scan it again on its own.")
            continue
        settle_keys(readings)
        merged, disputed = combine_readings(readings, wanted)
        for position, measure in enumerate(merged):
            measure["disputed"] = position in disputed
        measures.extend(merged)
    if not any(n["pitch"] for m in measures for n in m["notes"]):
        raise CannotRead(
            "The app found no notes on this page. That can happen even when the photo is clear."
        )

    forced_fifths = key_fifths(override_key) if override_key else None
    first_fifths = next((m["fifths"] for m in measures if m["fifths"] is not None), None)
    if forced_fifths is None and first_fifths is None:
        notice("No key signature was found, so none was used.")
        first_fifths = 0

    for measure in measures:
        measure["line"] = single_line(measure)
        measure["length"] = max(
            (n["onset"] + n["duration"] for n in measure["line"]), default=Fraction(0)
        )

    active_time = choose_time(measures, override_time, notice)
    measures = repair_barlines(measures, active_time, fixed=bool(override_time))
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
        if source_fifths != previous_read and previous_read is not None and forced_fifths is None:
            notice("The key signature seems to change here.", number + 1)
        previous_read = source_fifths

        is_pickup = index == 0 and len(measures) > 1 and 0 < measure["length"] < bar
        if not is_pickup:
            number += 1
        label = 0 if is_pickup else number

        element = ET.Element("measure", number=str(label))
        if is_pickup:
            element.set("implicit", "yes")
            logger.info("  First bar is short; treated as a pickup.")
        if source_fifths != written_fifths or active_time != written_time:
            attributes = ET.SubElement(element, "attributes")
            if index == 0:
                ET.SubElement(attributes, "divisions")
            if source_fifths != written_fifths:
                key = ET.SubElement(attributes, "key")
                ET.SubElement(key, "fifths").text = str(source_fifths)
            if active_time != written_time:
                time = ET.SubElement(attributes, "time")
                ET.SubElement(time, "beats").text = active_time[0]
                ET.SubElement(time, "beat-type").text = active_time[1]
            if index == 0:
                sign, line_number, _ = CLEFS[measure["clef"]]
                clef = ET.SubElement(attributes, "clef")
                ET.SubElement(clef, "sign").text = sign
                ET.SubElement(clef, "line").text = str(line_number)
                if sounds(instrument):
                    shift = ET.SubElement(attributes, "transpose")
                    ET.SubElement(shift, "chromatic").text = str(sounds(instrument))
            written_fifths, written_time = source_fifths, active_time

        if measure["disputed"]:
            notice("The readings of the page did not agree.", label)
        if measure["chords"]:
            notice("Several notes sound together. Only the top one was kept.", label)
        if measure.get("joined"):
            notice("Two half bars were joined into one.", label)

        missing = any(n.get("gap") for n in line)
        # A lone rest means "rest the whole bar", whatever length OMR gave it.
        if not any(n["pitch"] for n in line) and (len(line) <= 1 or measure["length"] < bar):
            line = [make_rest(bar, Fraction(0), None, 0, full_measure=True)]
            measure["length"] = bar

        if measure["length"] > bar and drop_false_dot(line, measure["length"] - bar):
            measure["length"] = bar
        longer = measure["length"] == bar and lengthen_short_note(line)
        if longer:
            # A note that shows slashes was short because of them, so there is nothing to check.
            if longer["element"].find("notations/ornaments/tremolo") is None:
                notice("A note was too short for its bar, so it was made longer.", label)
        elif missing:
            notice("Part of the bar could not be read, so a rest was put there.", label)
        if complete_tuplets(line):
            notice("A triplet or similar group was missing a note, so a rest was added.", label)
        measure["length"] = line[-1]["onset"] + line[-1]["duration"]
        short = bar - measure["length"]
        cutoff_at = None
        if short > 0 and not is_pickup:
            cutoff_at = len(line)
            line = line + rests(short, measure["length"])
            notice("The bar was too short, so rests were added.", label)
        elif short < 0:
            notice("The bar is too long. A rhythm was probably misread.", label)

        # An OMR key that differs from the chosen one changes what unmarked notes mean.
        omr_fifths = measure["omr_fifths"] or 0
        stray = measure["stray"]
        if stray:
            notice("A loose accidental was given to the first note.", label)
        directions = stretch_hairpins(measure["directions"], line)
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
            if rest is not None and note.find("time-modification") is None and not (len(line) == 1 and item["duration"] == bar):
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
                write_pitch(note, step, alter, octave)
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
    work = ET.SubElement(score, "work")
    if header.get("subtitle"):
        ET.SubElement(work, "work-number").text = header["subtitle"]  # MuseScore prints it under the title
    ET.SubElement(work, "work-title").text = title
    identification = ET.SubElement(score, "identification")
    for kind, name in (("composer", composer or header.get("composer")), ("arranger", header.get("arranger"))):
        if name:
            ET.SubElement(identification, "creator", type=kind).text = name
    ET.SubElement(ET.SubElement(score, "part-list"), "score-part", id="P1")
    part = ET.SubElement(score, "part", id="P1")
    part.extend(element for element, _ in out_measures)

    # Real parts go a little past the usual range, and the app names those notes on its own.
    for found in out_of_range(score, written_for, beyond=4):
        notice(f"A note is far outside the range of {instrument['name']}, so it may be a smudge.", found["bar"])
    arrange(score, "concert")
    join_rests(score)
    if notices:
        field = ET.SubElement(ET.SubElement(identification, "miscellaneous"), "miscellaneous-field", name=NOTICES)
        field.text = json.dumps([{"text": text, "bars": bars} for text, bars in notices.items()], ensure_ascii=False)

    ET.ElementTree(score).write(output_xml_path, encoding="UTF-8", xml_declaration=True)
    logger.info(f"Saved clean MusicXML score to: {output_xml_path}")
    return Path(output_xml_path)