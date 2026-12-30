"""
Repairs for recognition faults in oemer, applied by _oemer_runner.py.
Each was found by running oemer on pages whose correct notes were known.
"""

import numpy as np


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


def count_beams(ink: np.ndarray, head_box, unit: float):
    """
    Counts the beams or flags on a filled notehead, from the page image.

    ink is a boolean image, head_box the notehead, unit the staff line spacing.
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

    best = 0
    for side in (-1, 1):
        counts = []
        for offset in (0.25, 0.35, 0.45):
            x = int(round(stem_x + side * offset * unit))
            if 0 <= x < width:
                counts.append(sum(
                    1 for _, size in _runs(ink[ys, x]) if 0.27 * unit <= size <= 1.2 * unit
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
    kinds = [NoteType.QUARTER, NoteType.EIGHTH, NoteType.SIXTEENTH, NoteType.THIRTY_SECOND]
    for note in layers.get_layer("notes"):
        if note.invalid or note.label not in kinds:
            continue
        x1, y1, x2, y2 = note.bbox
        unit = get_unit_size((x1 + x2) // 2, (y1 + y2) // 2)
        beams = count_beams(ink, note.bbox, unit)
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


def apply() -> None:
    """Patches the installed oemer. Call before oemer.ete is imported."""
    import oemer.staffline_extraction as stafflines
    import oemer.symbol_extraction as symbols
    from oemer import layers
    from oemer.utils import get_global_unit_size

    # A trumpet part has one staff per line. Without this, oemer can pair two
    # lines as piano hands and then alter their rhythms to make them line up.
    stafflines.further_infer_track_nums = lambda *args, **kwargs: 1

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
        return gen_barlines([b for b in boxes if not is_stem(b, notes, unit)])

    symbols.gen_barlines = gen_real_barlines

    import oemer.rhythm_extraction as rhythm

    extract_rhythm = rhythm.extract

    def extract_then_recount(*args, **kwargs):
        result = extract_rhythm(*args, **kwargs)
        _recount_rhythms()
        return result

    rhythm.extract = extract_then_recount
    _split_false_chords()