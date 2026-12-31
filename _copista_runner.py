"""Reads one page image with copista (KobiMusic's copisteria) and writes it as MusicXML.

Usage: python _copista_runner.py page.png out.musicxml
Runs in the Python that has copisteria; see COPISTA.md for the set-up.
"""
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

WEIGHTS = {
    "evidence-2m.pt": "7a3eb0362b44016e941680c5df1e133239576592ab134057c3dbac8e9f3b8838",
    "small/v7_obj-recall-30m_best.pt": "9f1db282271fb1064461387da4a2e15de14b099c49b619c21429cdc45be85cfe",
}
SOURCE = "https://huggingface.co/kobimusic/copista-28m/resolve/main/"
ALTERATION = {"accid_flat": -1, "accid_natural": 0, "accid_sharp": 1, "accid_dsharp": 2, "accid_dflat": -2}


# Bold printed digits, 16 by 24 dots each, one bit a dot: from the Edwin and Bravura fonts (SIL Open
# Font License 1.1) and a bold Times.
DIGITS = {
    "0": (
        "03c00ff01c383c3c3c3c7c3e7c3e783ef83ff81ff81ff81ff81ff81ff81ff83f783e7c3e7c3e3c3c3c3c1c780ff003c0",
        "03c00ff01e783c3c3c3c7c3e7c3e781ef81ff81ff81ff81ff81ff81ff81ff81f7c3e7c3e7c3e3c3c3e7c1e780ff003c0",
        "03c00e701c383c3c3c3c7c3e7c3e7c3efc3ffc3ffc3ffc3ffc3ffc3ffc3ffc3f7c3e7c3e7c3e3c3c3c3c1c380e7007c0",
    ),
    "1": (
        "006003e0ffe0ffe007e007e007e007e007e007e007e007e007e007e007e007e007e007e007e007e007e007f07fffffff",
        "03f807f807f80ff80ff81ff81ff83ff83bf873f863f8e3f8c3f803f803f803f803f803f803f803f803f807fc1ffe3fff",
        "007001f00ff07ff007f007f007f007f007f007f007f007f007f007f007f007f007f007f007f007f007f007f007f07fff",
    ),
    "2": (
        "07e01ff8387c303e703f7c1f7c1f7c3f7c3f7c3e187e007c00f801f003e0078307030c0318073fff7fff7ffffffefffe",
        "0fe018f8303c703ef83ffc3ffc3ffc3ffc3f7c7f387e00fc01f801c007000e001f013fe33ffe7ffe7ffef3fcc1fcc070",
        "07e00ff81ffc3ffc71fe40fe007e007e003c007c00780078007000e000c00180030006010c030fff1ffe3ffe7ffefffe",
    ),
    "3": (
        "07e01ff8387c783e7c3e7c3e7c3e3c3e003e007c07f00ff0007c003e003e303f783ff83ff83ff83f703e787c3ff80fe0",
        "07c01ff0387c783cfc3efe3efe3e7c3e3c7e00fc03f00fe001fc007e103e7c3ffc3ffc3ffc3ffc3ffc7e7c7c3ff80fe0",
        "03f00ff81ffc3ffe607e407e003e003c0078007000f807fe01fe007f003f001f001f000f000e600ef00cfc187f703f80",
    ),
    "4": (
        "00180038007800f800f801f803f803f806f80cf81cf818f830f870f860f8ffffffffffff00f800f800f800f807ff07ff",
        "07f007e007e007c007c007980f980f380e781e781cf83cf838f870f870f8e1f8ffff01f800f800f800f801f807fe07fe",
        "001c003c003c007c00fc01fc017c037c067c0c7c087c187c307c607cc07cffffffffffffffff007c007c007c007c007c",
    ),
    "5": (
        "3ffe3ffe3ffc3ffc3ff833c03000300033c03ff83dfc707e603e003f003f383f783ffc3ffc3ff83ef07e70fc3ff80fc0",
        "7ffc7ffc7ffc7ff87ff067c06000600067e07ff870fc407e007e003f7c3ffe3ffe3ffe3ffe3ffc7ef87e78fc3ff80fe0",
        "0fff0fff0ffe1ffe1ffc300030003f807fe07ff87ffcfffe01fe007f001f000f000f000700067006fc0cfe187ff01f80",
    ),
    "6": (
        "01f807fc0f1e1e3e3c3e3c3e7c3e7c08f800f8e0fbfcfffefe3efc3ffc3ffc1ff81ff81f7c1f7c3e3c3e3c3c0ff807e0",
        "03f0073c1e3c1c7e3c7e7c7e7c7c7c38fc00fc00fdf8fffcfe7efe3efc3ffc3f7c1f7c1f7c3f3c3e3c3e1e3c0f7807f0",
        "000f007801e003c00f800f001e003e003c007ff87ffc7c7efc3efc3ffc1ffc1ffc1f7c1f7c1f7c1e3e1e1e3c0f3803e0",
    ),
    "7": (
        "7fff7fff7fff7ffe7ffee00ce00cc018c038c0380070007000f001e001e003e003e007e007e007e007e007e007c00380",
        "0f019fc3ffe3fff7ffffffffc3fec1fe80ee800c001c003c007800f800f801f003f003f007f007e00fe00fe00fe00fe0",
        "3fff7fff7ffe7ffe7ffe600c801c001c00380038003800700070007000e000e000e001c001c001c00380038003800700",
    ),
    "8": (
        "07f01ffc3c3c381e781e781e781e7c1e7f3c7ff03ff83ffc0ffe1ffe78ff783ff00ff00ff00ff00e780e7c1c3ff80fe0",
        "07e01e78381c700ef006f006f806fc0eff9c7ffc7ff83ffc1ffe3fff71ff607fe03fc01fc01fe01e601e703c3ff80fe0",
        "07f01e3c3c1e781e781e7c1e7c1e7e1e7f1c3ff81ff00ff80ffc1dfe38fe787ff83ff81ff81ff81f781e783c3e780fe0",
    ),
    "9": (
        "07e01ff03c787c3c7c3ef83ef83ff83ff83ffc3ffc3f7c7f3fff1fdf0f1f003e103e7c3e7c3c7c3c7c7878f83fe01f80",
        "0fe01ef03c787c3c7c3cfc3ef83ef83efc3ffc3f7c7f7e7f3fff1fbf003f003f1c3e3e3e7e3e7e3c7e383c783ce00fc0",
        "07c01cf03c78783c783ef83ef83ff83ff83ff83ffc3f7c3f7e3f3ffe1ffe003e007c007800f801f003e007801e00f000",
    ),
}


def fetch_weights(folder: Path) -> None:
    """Downloads the model files that are missing, and keeps only files with the expected checksum."""
    for name, checksum in WEIGHTS.items():
        target = folder / name
        if target.is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"[copista] Downloading {name} ...", flush=True)
        with urllib.request.urlopen(SOURCE + name, timeout=60) as reply:
            data = reply.read()
        if hashlib.sha256(data).hexdigest() != checksum:
            raise RuntimeError(f"The model file {name} did not arrive intact.")
        part = target.with_name(f"{target.name}.{os.getpid()}.part")
        part.write_bytes(data)
        part.replace(target)


def fix_accidentals(reading) -> None:
    """
    Gives each note the sharp, flat or natural printed for it, which then lasts for the bar.
    The model guesses alterations from context, and invents some that are not on the page.
    """
    layout, tokens = reading.layout, reading.tok
    real = lambda s: tokens[s.i]["real"]["p"] >= 0.5
    kind = lambda s: tokens[s.i]["cls"]["v"]
    bars = {}
    for s in layout.syms:
        if s.i in tokens and s.staff >= 0:
            bars.setdefault((s.staff, s.bar), []).append(s)
    curves = [s.box for s in layout.syms if s.cls == "curve"]
    before = None  # the last note, with its staff position and alteration
    for (staff, _), symbols in sorted(bars.items()):
        space, middle = layout.staves[staff].sp, layout.staves[staff].mid
        notes = sorted((s for s in symbols if kind(s).startswith("note") and real(s)), key=lambda s: s.cx)
        printed = {}
        for mark in symbols:
            alter = ALTERATION.get(kind(mark))
            if alter is None:
                continue
            # A flat's round part, not its middle, sits on the note's line.
            y = mark.box[3] - 0.6 * space if alter < 0 else mark.cy
            position = (middle - y) / (space / 2)
            near = [n for n in notes if 0 < n.cx - mark.cx < 4 * space
                    and abs(tokens[n.i]["pos"]["v"] - position) <= 1.2]
            if not near:
                continue
            note = min(near, key=lambda n: (n.cx - mark.cx) / space + abs(tokens[n.i]["pos"]["v"] - position))
            # A faint mark counts only when the model heard the same alteration.
            if real(mark) or tokens[note.i]["alter"]["v"] == alter:
                printed[note.i] = alter
        in_force = {}
        for note in notes:
            position = tokens[note.i]["pos"]["v"]
            if note.i in printed:
                in_force[position] = printed[note.i]
            heard = tokens[note.i]["alter"]
            held = False
            if note is notes[0] and note.i not in printed and before and before[1] == position:
                # Tied over the bar line: a curve joins the two notes, or the model heard it (across lines).
                held = heard["v"] == before[2] or any(
                    abs(box[0] - before[0].cx) < 2 * space and abs(box[2] - note.cx) < 2 * space for box in curves)
            heard["v"] = before[2] if held else in_force.get(position, "key")
            before = (note, position, heard["v"])


def read_number(area: np.ndarray, space: float) -> str:
    """The number printed in a small part of the page, or "" when it is not clear."""
    # At 10 pixels a staff space the shapes are clear and the search is quick.
    area = cv2.resize(area, None, fx=10 / space, fy=10 / space, interpolation=cv2.INTER_AREA)
    if min(area.shape) < 30:
        return ""
    # Room below, because the number often touches the staff; faint marks are the paper's own texture.
    area = cv2.copyMakeBorder(area, 0, 4, 0, 0, cv2.BORDER_CONSTANT, value=255)
    dark = np.maximum(165 - cv2.GaussianBlur(area, (0, 0), 0.8).astype(np.float32), 0)
    fit = {digit: np.zeros(area.shape[1]) for digit in DIGITS}
    for digit, shapes in DIGITS.items():
        for known in shapes:
            shape = np.unpackbits(np.frombuffer(bytes.fromhex(known), np.uint8)).reshape(24, 16).astype(np.float32)
            for tall in (15, 16, 17, 18, 19, 21):
                for wide in ((0.5, 0.6) if digit == "1" else (0.6, 0.7, 0.8, 0.9, 1.0)):
                    size = (round(tall * wide), tall)
                    pattern = cv2.copyMakeBorder(cv2.resize(shape, size, interpolation=cv2.INTER_AREA), 2, 2, 2, 2, cv2.BORDER_CONSTANT)
                    score = cv2.matchTemplate(dark, cv2.GaussianBlur(pattern, (0, 0), 1), cv2.TM_CCOEFF_NORMED).max(0)
                    middle = pattern.shape[1] // 2
                    here = fit[digit][middle:middle + len(score)]
                    np.maximum(here, score, out=here)
    number = {}
    while len(number) < 3:
        x = int(np.max(list(fit.values()), axis=0).argmax())
        near = slice(max(0, x - 6), x + 7)
        second, first = sorted((fit[digit][near].max(), digit) for digit in fit)[-2:]
        if first[0] < 0.7:
            break
        if first[0] - second[0] < 0.03:
            return ""
        number[x] = first[1]
        for digit in fit:
            fit[digit][max(0, x - 8):x + 9] = 0
    places = sorted(number)
    if any(b - a > 22 for a, b in zip(places, places[1:])):
        return ""
    return "".join(number[x] for x in places)


def rest_counts(reading, image: np.ndarray) -> tuple:
    """
    Reads the numbers printed over long rests. Returns them as the text boxes that
    copisteria's writer looks for, and how many could not be read.
    """
    found, unclear = [], 0
    for s in reading.layout.syms:
        if s.staff < 0 or s.i not in reading.tok or reading.tok[s.i]["cls"]["v"] != "multiRest":
            continue
        staff = reading.layout.staves[s.staff]
        space = staff.sp
        above = image[max(0, int(staff.y0 - 4 * space)):max(0, int(staff.y0 - 0.05 * space)),
                      max(0, int(s.cx - 3 * space)):int(s.cx + 3 * space)]
        text = read_number(above, space)
        if text and 0 < int(text) < 200:
            found.append({"text": text, "xyxy": [s.box[0], staff.y0 - 2 * space, s.box[2], staff.y0 - space]})
        else:
            unclear += 1
    return found, unclear


def bar_middles(detector, page: np.ndarray, scale: float, symbols: list) -> tuple:
    """
    The detector finds one symbol at each point, so the box around a whole bar hides a note, rest or
    accidental right in the bar's middle. Looks again at those spots with the bar lines cut away.
    """
    page = cv2.resize(page, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    centre = lambda box: ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    others = [centre(s["xyxy"]) for s in symbols if s["cls"].partition("_")[0] in ("note", "rest", "accid")]
    spots = []
    for bar in symbols:
        if bar["cls"] != "measure" or bar["conf"] < 0.3:
            continue
        (x, y), space = centre(bar["xyxy"]), (bar["xyxy"][3] - bar["xyxy"][1]) / 4
        if not any(abs(x - a) < 0.6 * space and abs(y - b) < 0.6 * space for a, b in others):
            spots.append((x, y, space, bar["xyxy"]))
    if not spots:
        return [], None
    # All cut-outs go on one sheet. The spot is off-centre in its cut-out, so nothing hides it again.
    wide, tall, across = 160, 192, 8
    sheet = np.full((tall * -(-len(spots) // across), wide * across), 255, np.uint8)
    corners = []
    for i, (x, y, space, bar) in enumerate(spots):
        left, top = round(x * scale) - 64, round(y * scale) - 96
        inset = 0.4 * space
        x1, x2 = max(left, 0, round((bar[0] + inset) * scale)), min(left + wide - 8, round((bar[2] - inset) * scale))
        y1, y2 = max(top, 0), min(top + tall, page.shape[0])
        column, row = i % across * wide, i // across * tall
        if x2 > x1:
            sheet[row + y1 - top:row + y2 - top, column + x1 - left:column + x2 - left] = page[y1:y2, x1:x2]
        corners.append((left - column, top - row))
    found, _, features = detector.run_array(sheet.astype(np.float32) / 255, 1.0, conf=0.3, cand_conf=0.3)
    kept = []
    for i, symbol in enumerate(found):
        if symbol["cls"].partition("_")[0] not in ("note", "rest", "accid"):
            continue
        x, y = centre(symbol["xyxy"])
        spot = int(y // tall) * across + int(x // wide)
        if spot >= len(spots):
            continue
        dx, dy = corners[spot]
        box = [(symbol["xyxy"][0] + dx) / scale, (symbol["xyxy"][1] + dy) / scale,
               (symbol["xyxy"][2] + dx) / scale, (symbol["xyxy"][3] + dy) / scale]
        x, y = centre(box)
        if max(abs(x - spots[spot][0]), abs(y - spots[spot][1])) < 0.6 * spots[spot][2]:
            kept.append(i)
            symbol["xyxy"] = box
            symbol["bbox"] = [box[0], box[1], box[2] - box[0], box[3] - box[1]]
    return [found[i] for i in kept], features[kept]


def read_page(image_path: Path) -> str:
    import torch
    from PIL import Image

    # copisteria asks for the unsafe loader; plain numbers only, so a model file can never run code.
    load = torch.load
    torch.load = lambda *args, **options: load(*args, **{**options, "weights_only": True})

    from copisteria import detect, front, paths, read, write
    from copisteria.revise import read_revised
    from copisteria.vision.page.staves import find_staves

    fetch_weights(paths.MODELS)
    page = Image.open(image_path).convert("L")
    long_side = max(page.size)
    detector = detect.Detector()
    ink = Image.fromarray(front.clean_page(np.asarray(page)))
    size = detect.imgsz_for(find_staves(ink).spacing, long_side)
    symbols, faint, features = detector.run_array(*detector.prepare(page, size), cand_conf=0.01)
    seen = detect.measure_space(symbols)
    better = detect.imgsz_for(seen, long_side)
    if seen and abs(better / size - 1) > detect.SPACE_AGREE:
        # The staff finder was fooled; read again at the size that the bars themselves show.
        size = better
        symbols, faint, features = detector.run_array(*detector.prepare(page, size), cand_conf=0.01)
    hidden, their_features = bar_middles(detector, np.asarray(page), size / long_side, symbols)
    if hidden:
        features = np.concatenate([features[:len(symbols)], their_features, features[len(symbols):]])
        symbols = symbols + hidden
    for symbol in symbols:
        # Nothing else looks like the thick bar of a long rest, and its bar folds away when it is doubted.
        if symbol["cls"] == "multiRest" and symbol["conf"] > 0.25:
            symbol["conf"] = 0.95
    reading = read_revised(symbols, page.width, page.height, read.load_model(paths.EVIDENCE), attention=False,
                           image=page, cands=faint, feats=features)
    fix_accidentals(reading)
    counts, unclear = rest_counts(reading, np.asarray(page))
    score = write.write(reading, texts=counts, image=page)
    if unclear:
        # score_builder reports this to the player.
        field = f'<miscellaneous><miscellaneous-field name="uncounted-rests">{unclear}</miscellaneous-field></miscellaneous>'
        score = score.replace("</identification>", field + "</identification>", 1)
    return score


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(read_page(Path(sys.argv[1])), encoding="utf-8")
