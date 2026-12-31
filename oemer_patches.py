"""
Repairs for recognition faults in oemer, applied by _oemer_runner.py.
Each was found by running oemer on pages whose correct notes were known.
"""

import enum

import numpy as np

BLANK_CONTRAST = 40  # of 255; the faintest ink on a cleaned page differs more from the paper


def classify_rest(height: float, width: float, model_name: str):
    """
    Names a rest from its size in staff spaces, or None to leave it to oemer.

    oemer's rest model calls eighth rests quarter rests. Standard engraved
    shapes differ clearly: an eighth rest is about 1.7 spaces tall, a quarter
    rest about 3.0 tall and 1.1 wide, a sixteenth about 2.7 tall and 1.3 wide.
    """
    if 1.3 <= height <= 2.3:
        return "rest_8th"
    if 2.3 < height <= 3.5:
        if width < 1.2:
            return "rest_quarter"
        return "rest_8th" if model_name == "rests" else "rest_16th"
    return None


def classify_accidental(mask: np.ndarray):
    """
    Names a sharp, flat or natural from its shape, or None when unsure.

    oemer often calls flats naturals, then counts naturals in a key signature
    as sharps. The shapes differ at two corners: a sharp has ink top-right and
    bottom-left, a flat only bottom-left, a natural neither.
    """
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return None
    glyph = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1] > 0
    height, width = glyph.shape
    if height < 1.6 * width or height < 12:
        return None
    band, side = max(int(round(height * 0.15)), 1), max(int(round(width * 0.4)), 1)
    top_right = glyph[:band, -side:].any(axis=1).mean() > 0.5
    bottom_left = glyph[-band:, :side].any(axis=1).mean() > 0.5
    if top_right:
        return "sharp" if bottom_left else None
    return "flat" if bottom_left else "natural"


class CClef(enum.Enum):
    """The clefs oemer does not know. The value is the staff line they mark as middle C."""
    ALTO = 3
    TENOR = 4


# Steps from the note oemer would read in treble clef to the note in this clef.
C_CLEF_STEPS = {CClef.ALTO: -6, CClef.TENOR: -8}


def classify_clef(mask: np.ndarray):
    """
    Names a clef "treble", "bass" or "c" from its shape, or None for an empty box.

    oemer calls a C clef one of the other two. Only a C clef looks alike from top to
    bottom: on test pages it matched its mirror image by 56% or more, the others by 25%
    or less.
    """
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return None
    glyph = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1] > 0
    height, width = glyph.shape
    flipped = glyph[::-1]
    if (glyph & flipped).sum() / (glyph | flipped).sum() > 0.4:
        return "c"
    return "treble" if height > 2.1 * width else "bass"


def joined_rows(ink: np.ndarray, rows) -> set:
    """
    Finds the staves that are played together with the one above, as in piano music.

    rows holds, for each staff from the top, the (left, right, top, bottom) of its
    pieces across the page. Barlines run on between staves that belong together.
    """
    joined = set()
    for index in range(1, len(rows)):
        crossings = 0
        for (left, right, _, upper), (_, _, lower, _) in zip(rows[index - 1], rows[index]):
            gap = ink[int(upper) + 2:int(lower) - 2, int(left):int(right)]
            if gap.shape[0] < 5 or gap.shape[1] < 5:
                continue
            # A barline may lean a little, so its neighbours count too.
            wide = gap | np.roll(gap, 1, axis=1) | np.roll(gap, -1, axis=1)
            wide |= np.roll(wide, 2, axis=1) | np.roll(wide, -2, axis=1)
            crossings += len(_runs((wide.mean(axis=0) > 0.95)))
        if crossings >= 2:
            joined.add(index)
    return joined


def unread_staves(staff_ink: np.ndarray, staffs) -> int:
    """
    Counts the staves that are on the page and not among those oemer kept.

    staffs holds the (left, right, top, bottom) of the pieces it did keep.
    """
    import cv2

    if not len(staffs):
        return 0
    unit = float(np.median([(bottom - top) / 4 for _, _, top, bottom in staffs]))
    # Joins the five lines of a staff, and its lines where notes interrupt them.
    kernel = np.ones((int(1.6 * unit), int(3 * unit)), np.uint8)
    shapes = cv2.morphologyEx(staff_ink.astype(np.uint8), cv2.MORPH_CLOSE, kernel)
    _, _, boxes, _ = cv2.connectedComponentsWithStats(shapes)
    rows = []
    for x, y, width, height, _ in boxes[1:]:
        if width < 10 * unit or height < 3 * unit:
            continue
        kept = any(
            left < x + width and right > x and top < y + height and bottom > y
            for left, right, top, bottom in staffs
        )
        middle = y + height / 2
        if not kept and all(abs(middle - other) > 4 * unit for other in rows):
            rows.append(middle)
    return len(rows)


def is_stem(barline_box, note_boxes, unit: float) -> bool:
    """A tall stroke touching a notehead at one end is a stem, not a barline."""
    x1, y1, x2, y2 = barline_box
    for nx1, ny1, nx2, ny2 in note_boxes:
        gap = max(nx1 - x2, x1 - nx2, 0)
        if gap <= 0.25 * unit and ny1 <= y2 + 0.5 * unit and ny2 >= y1 - 0.5 * unit:
            return True
    return False


def _runs(column):
    """(start, length) of each unbroken stretch of ink in a 1-D boolean array."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], column.astype(np.int8), [0]))))
    return [(int(a), int(b - a)) for a, b in zip(edges[::2], edges[1::2])]


def line_thickness(ink: np.ndarray) -> float:
    """The height of a staff line in pixels. Most upright strokes of ink on a page of music cross one."""
    edges = np.diff(np.pad(ink.astype(np.int8), ((1, 1), (0, 0))), axis=0)
    # Read column by column, the start and the end of each stroke come in the same order.
    lengths = np.nonzero(edges.T == -1)[1] - np.nonzero(edges.T == 1)[1]
    return float(np.median(lengths)) if len(lengths) else 0.0


def count_beams(ink: np.ndarray, head_box, unit: float, line: float = 0.0):
    """
    Counts the beams or flags on a filled notehead, from the page image.

    ink is a boolean image, head_box the notehead, unit the staff line spacing and
    line the height of a staff line, which a blurred photo can make as thick as a flag.
    Returns None when no clear stem is found.
    """
    height, width = ink.shape
    x1, y1, x2, y2 = head_box
    middle = (y1 + y2) // 2
    reach = int(6 * unit)
    top, bottom = max(middle - reach, 0), min(middle + reach, height)

    stem = None  # (length, x, tip, direction)
    for x in range(max(int(x1 - 0.3 * unit), 0), min(int(x2 + 0.3 * unit) + 1, width)):
        for start, length in _runs(ink[top:bottom, x]):
            first, last = top + start, top + start + length - 1
            if last < y1 or first > y2:
                continue
            up, down = middle - first, last - middle
            candidate = (up, x, first, 1) if up >= down else (down, x, last, -1)
            if stem is None or candidate[0] > stem[0]:
                stem = candidate
    if stem is None or stem[0] < 2.0 * unit:
        return None

    length, stem_x, tip, direction = stem
    # Look from the stem tip toward the head, stopping short of the head itself.
    depth = int(min(2.3 * unit, length - 0.9 * unit))
    start_y = tip - int(0.2 * unit) * direction
    ys = start_y + direction * np.arange(depth)
    ys = ys[(ys >= 0) & (ys < height)]

    thinnest = max(0.27 * unit, 1.5 * line)
    best = 0
    for side in (-1, 1):
        counts = []
        for offset in (0.25, 0.35, 0.45):
            x = int(round(stem_x + side * offset * unit))
            if 0 <= x < width:
                counts.append(sum(
                    1 for _, size in _runs(ink[ys, x]) if thinnest <= size <= 1.2 * unit
                ))
        if counts:
            best = max(best, int(np.median(counts)))
    return min(best, 3)


def _recount_rhythms() -> None:
    """Replaces oemer's quarter/eighth/sixteenth decision with a measured one."""
    import cv2

    from oemer import layers
    from oemer.notehead_extraction import NoteType
    from oemer.utils import get_unit_size

    image = layers.get_layer("original_image")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    ink = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 51, 15
    ) > 0
    line = line_thickness(ink)
    kinds = [NoteType.QUARTER, NoteType.EIGHTH, NoteType.SIXTEENTH, NoteType.THIRTY_SECOND]
    for note in layers.get_layer("notes"):
        if note.invalid or note.label not in kinds:
            continue
        x1, y1, x2, y2 = note.bbox
        unit = get_unit_size((x1 + x2) // 2, (y1 + y2) // 2)
        beams = count_beams(ink, note.bbox, unit, line)
        if beams is not None:
            note.force_set_label(kinds[beams])


def split_by_position(note_ids, centers, unit: float):
    """
    Groups noteheads that really sound together. oemer can read two beamed
    eighths as one chord; chord notes share a horizontal position, and these
    do not. (Seconds in a true chord sit about 1.2 spaces apart.)
    """
    groups = []
    for note_id in sorted(note_ids, key=lambda n: centers[n]):
        if groups and centers[note_id] - centers[groups[-1][-1]] <= 1.6 * unit:
            groups[-1].append(note_id)
        else:
            groups.append([note_id])
    return groups


def _split_false_chords() -> None:
    import copy

    import oemer.build_system as build
    from oemer import layers
    from oemer.utils import get_global_unit_size

    get_voices = build.get_voices

    def get_separate_voices():
        notes = layers.get_layer("notes")
        unit = get_global_unit_size()
        result = []
        for voice in get_voices():
            centers = {n: (notes[n].bbox[0] + notes[n].bbox[2]) / 2 for n in voice.note_ids}
            parts = split_by_position(voice.note_ids, centers, unit)
            if len(parts) == 1:
                result.append(voice)
                continue
            for part in parts:
                single = copy.copy(voice)
                single.note_ids = part
                single.x_center = sum(centers[n] for n in part) / len(part)
                result.append(single)
        for index, voice in enumerate(result):
            voice.id = index
        return result

    build.get_voices = get_separate_voices


def _keep_top_staves(found: dict) -> None:
    """
    Reads only the top staff where several are played together.

    Without this, a piano's left hand is read as the line of music after the
    right hand. `found` collects what was left out, for the score to report.
    """
    import oemer.build_system as build
    import oemer.staffline_extraction as stafflines
    from oemer import layers

    # Each staff is numbered as a line of its own. oemer's own pairing also pairs
    # the lines of a single part, and then alters their rhythms to match.
    stafflines.further_infer_track_nums = lambda *args, **kwargs: 1
    extract = stafflines.extract
    filter_peaks = stafflines.filter_line_peaks

    # oemer drops lines that stand out by more than 15 deviations. On a page with only
    # one or two staves, every staff line does.
    stafflines.filter_line_peaks = lambda peaks, norm, *args: filter_peaks(peaks, np.minimum(norm, 15), *args)
    sort_symbols, build_identity = build.sort_symbols, build.build_identity

    def extract_and_join(*args, **kwargs):
        staffs, zones = extract(*args, **kwargs)
        for column in staffs:
            for index, staff in enumerate(column):
                staff.group = index  # oemer leaves a hole where it gave up on a line
        ink = (layers.get_layer("symbols_pred") > 0) | (layers.get_layer("staff_pred") > 0)
        found["joined"] = joined_rows(ink, [
            [(s.x_left, s.x_right, s.y_upper, s.y_lower) for s in row] for row in staffs.T
        ])
        found["lost"] = unread_staves(layers.get_layer("staff_pred") > 0, [
            (s.x_left, s.x_right, s.y_upper, s.y_lower) for s in staffs.flat
        ])
        return staffs, zones

    def sort_top_symbols(voices):
        groups = sort_symbols(voices)
        return {group: items for group, items in groups.items() if group not in found["joined"]}

    def build_identity_with_gaps():
        from xml.etree.ElementTree import SubElement

        identity = build_identity()
        extra = SubElement(identity, "miscellaneous")
        for name in ("joined", "lost"):
            count = len(found[name]) if name == "joined" else found[name]
            if count:
                SubElement(extra, "miscellaneous-field", name=f"{name}-staves").text = str(count)
        return identity

    stafflines.extract = extract_and_join
    build.sort_symbols = sort_top_symbols
    build.build_identity = build_identity_with_gaps


def _read_c_clefs() -> None:
    """Teaches oemer the alto and tenor clefs."""
    import oemer.build_system as build
    import oemer.symbol_extraction as symbols
    from oemer import layers
    from oemer.utils import find_closest_staffs, get_global_unit_size

    parse_clefs_keys = symbols.parse_clefs_keys
    gen_clefs, decode_clef = symbols.gen_clefs, build.decode_clef
    get_chroma, decode_note = build.get_chroma_pitch, build.decode_note
    treble, bass = symbols.ClefType.G_CLEF, symbols.ClefType.F_CLEF
    letters = "CDEFGAB"

    def parse_all_clefs(page, unit, *args, **kwargs):
        # A C clef holds more ink than oemer allows a clef, which then passes for an accidental.
        clefs, keys, clef_names, key_names = parse_clefs_keys(page, unit, *args, **kwargs)
        rest = []
        for box, name in zip(keys, key_names):
            x1, y1, x2, y2 = box
            if y2 - y1 > 3.5 * unit and x2 - x1 < 2.5 * unit and classify_clef(page[y1:y2, x1:x2]) == "c":
                clefs, clef_names = [*clefs, box], [*clef_names, "gclef"]
            else:
                rest.append((box, name))
        return clefs, [box for box, _ in rest], clef_names, [name for _, name in rest]

    def gen_all_clefs(boxes, labels):
        clefs = gen_clefs(boxes, labels)
        page = layers.get_layer("clefs_keys_pred")
        for clef in clefs:
            x1, y1, x2, y2 = clef.bbox
            if y2 - y1 < 3 * get_global_unit_size():
                continue  # part of a clef, too little to tell from its shape
            name = classify_clef(page[y1:y2, x1:x2])
            if name == "c":
                middle = (y1 + y2) / 2
                staff, _ = find_closest_staffs((x1 + x2) // 2, (y1 + y2) // 2)
                raised = (staff.y_center - middle) / staff.unit_size > 0.5
                clef._label = CClef.TENOR if raised else CClef.ALTO
            elif name:
                clef.label = treble if name == "treble" else bass
        return clefs

    def get_any_chroma(position, clef):
        if clef not in C_CLEF_STEPS:
            return get_chroma(position, clef)
        return letters[(letters.index(get_chroma(position, treble)) + C_CLEF_STEPS[clef]) % 7]

    def decode_any_note(note, clef, *args, **kwargs):
        if clef not in C_CLEF_STEPS:
            return decode_note(note, clef, *args, **kwargs)
        element = decode_note(note, treble, *args, **kwargs)
        if element is not None:
            step, octave = element.find("pitch/step"), element.find("pitch/octave")
            place = letters.index(step.text) + 7 * int(octave.text) + C_CLEF_STEPS[clef]
            step.text, octave.text = letters[place % 7], str(place // 7)
        return element

    def decode_any_clef(clef):
        element = decode_clef(clef)
        if clef.label in C_CLEF_STEPS:
            element.find("clef/sign").text = "C"
            element.find("clef/line").text = str(clef.label.value)
        if clef.bbox is None:  # oemer found none, and guessed
            element.find("clef").set("print-object", "no")
        return element

    symbols.parse_clefs_keys = parse_all_clefs
    symbols.gen_clefs = gen_all_clefs
    build.get_chroma_pitch = get_any_chroma
    build.decode_note = decode_any_note
    build.decode_clef = decode_any_clef


def window_starts(length: int, window: int, step: int):
    """Where each window begins along one side, so that the windows cover all of it."""
    return [*range(0, max(length - window, 0), step), max(length - window, 0)]


def predict_page(image: np.ndarray, predict_window, window: int, classes: int, step: int):
    """
    Runs a model over the page in overlapping windows and averages what it says.

    Windows holding only paper are not worth the second each one takes: they are background.
    """
    total = np.zeros((*image.shape[:2], classes), np.float32)
    for y in window_starts(image.shape[0], window, step):
        for x in window_starts(image.shape[1], window, step):
            part = image[y:y + window, x:x + window]
            if int(part.max()) - int(part.min()) < BLANK_CONTRAST:
                total[y:y + window, x:x + window, 0] += 1
            else:
                total[y:y + window, x:x + window] += predict_window(part)
    # Every class is divided by the same count, so the average is not needed to rank them.
    return np.argmax(total, axis=-1), total


def _infer(model_path, img_path, step_size=None, batch_size=1, manual_th=None, use_tf=False):
    """Replaces oemer's inference, which looks at every spot four times, blank paper included."""
    import os
    import pickle

    import cv2
    import onnxruntime
    from oemer.inference import resize_image
    from PIL import Image

    with open(os.path.join(model_path, "metadata.pkl"), "rb") as handle:
        info = pickle.load(handle)
    session = onnxruntime.InferenceSession(
        os.path.join(model_path, "model.onnx"), providers=[p for p in onnxruntime.get_available_providers() if p != "AzureExecutionProvider"],
    )
    image = np.array(resize_image(Image.fromarray(cv2.imread(img_path))))
    window = info["input_shape"][1]
    return predict_page(
        image, lambda part: session.run(info["output_names"], {"input": part[None]})[0][0],
        window, info["output_shape"][-1], step_size or window * 3 // 4,
    )


def touching_shapes(shapes: np.ndarray, marks: np.ndarray) -> np.ndarray:
    """Keeps the connected shapes that share a pixel with a mark. Both are 0 or 1 for each pixel."""
    from scipy import ndimage

    labels, count = ndimage.label(shapes)
    keep = np.zeros(count + 1, dtype=bool)
    keep[labels[marks > 0]] = True
    keep[0] = False
    return keep[labels].astype(shapes.dtype)


def apply() -> None:
    """Patches the installed oemer. Call before oemer.ete is imported."""
    import oemer.bbox as bbox

    merge_nearby = bbox.merge_nearby_bbox
    # A single line of music without sharps or flats has one clef and nothing to merge it with.
    bbox.merge_nearby_bbox = lambda boxes, *args, **kwargs: (
        merge_nearby(boxes, *args, **kwargs) if len(boxes) > 1 else list(boxes)
    )

    import oemer.inference as inference
    import oemer.symbol_extraction as symbols
    from oemer import layers
    from oemer.utils import find_closest_staffs, get_global_unit_size

    inference.inference = _infer
    found: dict = {"joined": set(), "lost": 0}
    _keep_top_staves(found)
    _read_c_clefs()

    predict = symbols.predict

    def predict_by_size(region, model_name):
        if model_name in ("rests", "rests_above8"):
            ys, xs = np.nonzero(region)
            if len(ys):
                unit = get_global_unit_size()
                name = classify_rest(
                    (ys.max() - ys.min() + 1) / unit,
                    (xs.max() - xs.min() + 1) / unit,
                    model_name,
                )
                if name:
                    return name
        if model_name == "sfn":
            name = classify_accidental(region)
            if name:
                return name
        return predict(region, model_name)

    symbols.predict = predict_by_size

    gen_barlines = symbols.gen_barlines

    def gen_real_barlines(boxes):
        unit = get_global_unit_size()
        notes = [n.bbox for n in layers.get_layer("notes") if not n.invalid]
        barlines = gen_barlines([b for b in boxes if not is_stem(b, notes, unit)])
        if found["joined"]:
            for barline in barlines:
                # The middle of a barline through two staves is near neither. Its top is on the upper one.
                x1, y1, x2, _ = barline.bbox
                barline.group = find_closest_staffs((x1 + x2) // 2, int(y1 + 2 * unit))[0].group
        return barlines

    symbols.gen_barlines = gen_real_barlines

    import oemer.build_system as build

    slot_duration = build.Measure.get_time_slot_dura

    def get_plain_durations(measure, x_center):
        # oemer's 16-bit lengths cannot go below zero: a step back became one of 65,000 beats.
        index, durations = slot_duration(measure, x_center)
        return index, [int(duration) for duration in durations]

    build.Measure.get_time_slot_dura = get_plain_durations

    def parse_barlines(group_map, stems_rests, all_symbols, min_height_unit_ratio=3.75):
        # The same result as oemer's own, which searches the whole page again for every shape.
        marks = np.where(stems_rests - group_map > 1, 1, 0)
        shapes = np.where(all_symbols - group_map > 1, 1, 0)
        lines = symbols.find_lines(touching_shapes(shapes, marks))
        return symbols.filter_barlines(lines, min_height_unit_ratio)

    symbols.parse_barlines = parse_barlines

    import oemer.rhythm_extraction as rhythm

    extract_rhythm = rhythm.extract

    def extract_then_recount(*args, **kwargs):
        result = extract_rhythm(*args, **kwargs)
        _recount_rhythms()
        return result

    rhythm.extract = extract_then_recount
    _split_false_chords()