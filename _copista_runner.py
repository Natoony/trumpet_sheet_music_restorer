"""Reads one page image with copista (KobiMusic's copisteria) and writes it as MusicXML.

Usage: python _copista_runner.py page.png out.musicxml
Runs in the Python that has copisteria; see COPISTA.md for the set-up.
"""
import hashlib
import os
import re
import sys
import urllib.request
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

WEIGHTS = {
    "evidence-2m.pt": "7a3eb0362b44016e941680c5df1e133239576592ab134057c3dbac8e9f3b8838",
    "small/v7_obj-recall-30m_best.pt": "9f1db282271fb1064461387da4a2e15de14b099c49b619c21429cdc45be85cfe",
}
SOURCE = "https://huggingface.co/kobimusic/copista-28m/resolve/main/"
QUARTERS = {"breve": Fraction(8), "whole": Fraction(4), "half": Fraction(2), "quarter": Fraction(1), "eighth": Fraction(1, 2),
            "16th": Fraction(1, 4), "32nd": Fraction(1, 8), "64th": Fraction(1, 16), "128th": Fraction(1, 32)}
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

# The capitals of rehearsal marks, kept the same way: Edwin, and a bold Times and Arial.
LETTERS = {
    "A": (
        "0180018001c003c003c003c003e007e007e004e004f00cf008f0087008781ff81ff81038303c303c303c703efc7ffc7f",
        "000000800180018001c003c003c003c003e005e005e004e008f008f0087008781ff810781038203c203c203c603ef87f",
        "03c003c003c007e007e007e007e00ef00e700e701e701c781c381c383c383ffc3ffc3ffc7ffe781e700e700ef00ff00f",
    ),
    "B": (
        "fff0fffc3c3e3c1e3c1e3c1e3c1e3c1e3c1e3c3c3e783ff03ffc3c1e3c1e3c0f3c0f3c0f3c0f3c0f3c1e3c3efffcfff0",
        "fff03e783e3c3e1e3e1e3e1e3e1e3e1e3e1e3e3c3e783ff03e783e3e3e1e3e1f3e1f3e0f3e1f3e1f3e1e3e3e3e7cfff0",
        "fff0fff8fffcfffcf03ef01ef01ef01ef01ef07cfff8fff8fffcfffef01ef00ff00ff00ff00ff01ffffefffefffcfff0",
    ),
    "C": (
        "03e30fff1e1f3c0f3c07780778037803f803f800f800f800f800f800f800f801f80378037c023c063c0e1f1c0ff803e0",
        "01f107fd0f071e033c033801780178017800f800f800f000f800f800f800f8007800780078003c013c021e060ffc03f0",
        "03e00ff81ffc3ffe3e3e781f780ff00cf000f000f000f000f000f000f000f008f00f780f781f7e3e3ffe1ffc0ff803e0",
    ),
    "D": (
        "ffe0fff83c3c3c3c3c1e3c1e3c1e3c0f3c0f3c0f3c0f3c0f3c0f3c0f3c0f3c0f3c0f3c1e3c1e3c1e3c3c3c78fff0ffe0",
        "ffc03cf03c383c3c3c1c3c1e3c1e3c1e3c0f3c0f3c0f3c0f3c0f3c0f3c0f3c0f3c0e3c1e3c1e3c1c3c1c3c383c70ffc0",
        "ffe0fff0fff8fffcf07ef01ef01ef01ff00ff00ff00ff00ff00ff00ff00ff00ff00ff01ef01ef03efffcfff8fff0ffe0",
    ),
    "E": (
        "ffffffff3e0f3e073e073e033e233e233e203e603ee03fe03fe03e603e203e213e233e033e033e073e073e0fffffffff",
        "fffe3ffe3e0e1e061e021e021e221e201e201e201e601fe01ee01e601e201e201e201e211e011e011e033e073e0efffe",
        "fffffffffffffffff000f000f000f000f000fffcfffefffefffef800f000f000f000f000f000f000ffffffffffffffff",
    ),
    "F": (
        "ffffffff3e0f3e071e031e031e331e311e311e701ef01ff01ff01e701e301e301e301e001e001e003e003e00ff80ffc0",
        "ffff3fff1e071e031e011e011e011e001e101e101e301ff01ff01e301e101e101e001e001e001e001e001e003f00ffc0",
        "fffffffffffffffff800f800f800f800f800f800fffefffefffefffcf800f800f800f800f800f800f800f800f800f800",
    ),
    "G": (
        "03c40ffc1c3c3c1c380c780c7804f004f004f000f000f000f000f07ff03ef01cf01c701c781c781c383c1c7c0fe40784",
        "03e00e3c1c1c380c3804780470047000f000f000f000f000f000f000f03ef01c701c701c781c381c381c1c1c0e3c03e0",
        "03e00ff81ffc3ffe3e3e781e780ff00cf000f000f000f07ff07ff07ff07ff00ff00f780f780f3e3f3fff1ffe0ffc03e0",
    ),
    "H": (
        "fffffe7f3c3c381c3c3c381c3c3c381c3c3c381c3c3c3ffc3ffc381c3c3c381c3c3c381c3c3c381c3c3c3c3cfe7ffe7f",
        "fe7f3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3ffc3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3c3cfe7f",
        "f00ff00ff00ff00ff00ff00ff00ff00ff00ffffffffffffffffff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00f",
    ),
    "I": (
        "ffffffff0ff00fe00fe00fe00fe00fe00fe00fe00fe00fe00fe00fe00fe00fe00fe00fe00fe00fe00fe00ff0ffffffff",
        "ffff0ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff0ffff",
        "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
    ),
    "J": (
        "03ff01ff0078007800780078007800780078007800780078007878787878fc78fc78f878f878c0f840f061f03fc00f80",
        "07ff01f800f800f800f800f800f800f800f800f800f800f800f800f800f800f860f8f0f8f8f8f8f8f1f071f031e01f80",
        "001f001f001f001f001f001f001f001f001f001f001f001f001f001f001f001ff81ff81ff81ffc3e7ffe3ffc1ff80fe0",
    ),
    "K": (
        "ff7eff7e3c1c3c183c303c303c603cc03cc03dc03de03fe03fe03ef03cf03cf03c783c783c7c3c3c3c3c3c3eff7fff7f",
        "fe3e3c1c381838103830382038403880398039003b803f803fc03bc039e039e038f038f038f038783878383c3c3efe7f",
        "f01ef03ef07cf078f0f0f1f0f3e0f3c0f7c0ff80ffc0ffc0ffe0fde0f9e0f8f0f0f0f078f078f07cf03cf03ef01ef01f",
    ),
    "L": (
        "ff80ff803e003e003e003e003e003e003e003e003e003e003e003e003e003e013e033e033e033e073e073e1fffffffff",
        "ff803e003e003e003e003e003e003e003e003e003e003e003e003e003e003e003e013e013e013e033e033e073ffffffe",
        "f800f800f800f800f800f800f800f800f800f800f800f800f800f800f800f800f800f800f800f800ffffffffffffffff",
    ),
    "M": (
        "fc3ffc3f3c3c3c3c3c3c3c3c2e7c2e5c2e5c2e5c2e5c2f5c27dc279c279c279c279c239c231c231c231c731cfb3ff93f",
        "f81f781e381c3c1c3c3c1c2c1c2c1c0c0e0c0e4c0e4c0e4c0e0c070c078c078c078c030c030c030c030c030c601ef03f",
        "f81ff81ffc1ffc3ffc3ffc3ffc3ffc3fee77ee77ee77ee77ee77e767e7e7e7e7e7e7e7e7e7e7e3c7e3c7e3c7e3c7e3c7",
    ),
    "N": (
        "f83ffc1f3c0e3e0c3e043f043f043f84378437c433c433e431e431f430fc30fc307c307c303c303c301c701cfc0cfc0c",
        "fc1f3c043e043e043f042f042f84278427c423e423e421f421f420fc207c207c203c203c201c201c200c200c7004f804",
        "f00ff80ff80ffc0ffc0ffe0ffe0fff0fff0fff8ff78ff7cff3cff3eff1eff1fff0fff07ff07ff03ff03ff01ff01ff00f",
    ),
    "O": (
        "07e00ff01c38383c381c781e781e701ef01ff00ff00ff00ff00ff00ff00ff00ff01e781e781e781c383c1c380ff007e0",
        "07e00e701c38381c381c781e700e700ef00ff00ff00ff00ff00ff00ff00ff00f700e700e781e381c381c1c380e7003c0",
        "07e00ff01ff83ffc7c3e781e700ef00ff00ff00fe007e007e007e007f00ff00ff00f700e781e7c3e3ffc1ff80ff007e0",
    ),
    "P": (
        "fff8fffc3c3e3c1e3c1f3c0f3c0f3c0f3c1f3c1f3c1e3e7c3ff83f803c003c003c003c003c003c003c003e00ff80ff80",
        "fff03e7c1e3e1e1e1e1f1e1f1e1f1e1f1e1f1e1e1e3e1e7c1ff01e001e001e001e001e001e001e001e001e003e00ff80",
        "fff0fffcfffefffef03ff01ff00ff00ff00ff01ff03ffffefffefffcfff0f000f000f000f000f000f000f000f000f000",
    ),
    "Q": (
        "07c00e701c38381c781c701ef01ef01ef01ff01ff01ff01ef7de7cfe7c7e3c7c3c781c780ff000780079007f003e001c",
        "07e00c301818381c781e700ef00ff00ff00ff00ff00ff00ff00f700e700e781e381c1c380e7003c001e001e000f8003e",
        "07c01ff03ff83ffc7c3c781ef01ef00ef00ee00ee00ee00ee00ee00ef00ef09e71fe78fc3efc3ffc1ffe0fff00060002",
    ),
    "R": (
        "fff0fff83c783c3c3c3c3c3c3c3c3c3c3c3c3c383ff03fe03ce03c703c703c783c783c783c793c793c793c3fff3eff1c",
        "ffe03cf03c783c383c383c3c3c3c3c3c3c3c3c383c783cf03fe03de03de03cf03cf03cf03c783c783c3c3c3c3c1efe1f",
        "ffe0fff8fffcfffcf03cf01ef01ef01ef01cf03cfffcfff8fff0ffc0f1e0f1f0f0f8f078f07cf03cf03cf01ef01ef00f",
    ),
    "S": (
        "0fc63ffe703e601ee00ee00ef006f806ff02ffe07ff87ffc3ffe0fff03ffc03fc00fc007e007f007f00efc1ceff8c7f0",
        "0fc0187c301c700cf006f006f802fc00ff007fc07ff03ff80ffc07fe01fe007f803f801fc00fc00ee00ef01cdc3887e0",
        "07e01ff83ffc7ffe7c3e781e701e78007c007fc03ff01ffc0ffe01fe003f000ff00ff00ff81f7c3f7ffe3ffc1ff807f0",
    ),
    "T": (
        "ffffffffe3c7e3c7c3c3c3c3c3c383c183c103c003c003c003c003c003c003c003c003c003c003c003c003c01ff81ff8",
        "ffffffffc3c383c183c183c103c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c007c00ff0",
        "ffffffffffffffff03c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c0",
    ),
    "U": (
        "ff3fff3f3c0e3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c0c3c081c181ff80ff007e0",
        "ff1f3c0c3c043c043c043c043c043c043c043c043c043c043c043c043c043c043c043c043c003c081c081e100ff007c0",
        "f00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff81f7c3e7ffe3ffc1ff807f0",
    ),
    "V": (
        "fe3ffe3f7c0e3c0c3c0c3c081c081e181e181e100e100f300f300f200f2007e007e007c007c003c003c0038003800180",
        "fe1f78063c043c043c041c081e081e081e000e100f100f100f20072007a0078003c003c003c003800180018001000100",
        "f00ff00f700e780e781e781e381c3c1c3c3c3c3c1c381e381e781e780e700f700ff00ff007e007e007e003e003c003c0",
    ),
    "W": (
        "fbeffbef71c671c671c439c439c439c439e439ec39e819e81de81ff81e781e781e701e700e700e700c300c300c300420",
        "f3e771c271c271c271c230c030e038e438e439e4196419601d701c781c781e780e380e300c300c300c30043004000000",
        "e3c7e3c7e3c7e3c7e3c663c663c663c667e677ee766e766e766c366c3e6c3e7c3e7c3c3c3c3c3c3c3c381c381c381c38",
    ),
    "X": (
        "ff7eff7e7c3c3c183e181e301f200f600fc00fc007c007c003c003e003e007f00cf00cf818f81878387c383cfefffeff",
        "ff3e7c0c3c083e081e101f100f200f2007c007c007c003c003e003e003e002f004f00cf808781878103c303c303efc7f",
        "781e781e3c3c3c3c1e781e780ff00ff007f007e003e003c007e007e007f00ff00ff01e781e783c3c3c3c781e781ef00f",
    ),
    "Y": (
        "ff3fff3f7c1e3c0c3e081e181f181f300f300fa007e007e007c003c003c003c003c003c003c003c003c003c00ff00ff0",
        "fe0f7c063c043c041e081e081e080f100f100f1007a007a007c003c003c003c003c003c003c003c003c003c003c00ff0",
        "f00f781e781e3c1c3c3c3c381e781e780ff00ff007e007e003c003c003c003c003c003c003c003c003c003c003c003c0",
    ),
    "Z": (
        "7fff7fff7c3f703e607e607c60fc40f841f801f003f003e007e007c00fc00f811f833f033e037e077c0ffc1fffffffff",
        "3ffe3ffc307c2078607840f840f001f001e003e003c007c0078007800f800f001f011e013e013c037c077c0f7ffefffe",
        "7ffe7ffe7ffe7ffe003e007c007c00f801f001f003e007c007c00f801f001f003e007c007c00f800ffffffffffffffff",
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


def settle_voices(reading) -> None:
    """Notes under one beam are in one voice, and a rest printed above or below a note is in another."""
    layout, tokens = reading.layout, reading.tok
    bars = {}
    for s in layout.syms:
        if s.staff >= 0 and s.i in tokens and tokens[s.i]["real"]["p"] >= 0.5:
            bars.setdefault((s.staff, s.bar), []).append((s, tokens[s.i]))
    for (staff, _), symbols in bars.items():
        space = layout.staves[staff].sp
        kind = lambda token: token["cls"]["v"].partition("_")[0]
        notes = [(s, token) for s, token in symbols if kind(token) == "note"]
        for beam, _ in (item for item in symbols if kind(item[1]) == "beam"):
            under = [token for s, token in notes
                     if beam.box[0] - 0.7 * space <= s.cx <= beam.box[2] + 0.7 * space
                     and s.attrs.get("stem_dir") in ("both", "down" if beam.cy > s.cy else "up")]
            voices = [token["voice"]["v"] for token in under]
            for token in under:
                token["voice"]["v"] = max(voices, key=voices.count)
        for rest, token in (item for item in symbols if kind(item[1]) == "rest"):
            if any(rest.box[0] < s.box[2] and s.box[0] < rest.box[2] and token["voice"]["v"] == other["voice"]["v"]
                   for s, other in notes):
                token["voice"]["v"] = 2 if token["voice"]["v"] == 1 else 1


def settle_lengths(reading) -> None:
    """
    Checks each bar against the meter. When the printed lengths fill it exactly they are believed over the
    model's own timing. When it is too long by exactly a rest that the model doubts, that rest is taken out.
    """
    def length(token, tuplet):
        printed = QUARTERS.get(token["cls"]["v"].partition("_")[2], Fraction(1)) * (2 - Fraction(1, 2 ** token["dots"]["v"]))
        return printed if tuplet in ("none", "other") else printed / Fraction(tuplet)

    layout, tokens = reading.layout, reading.tok
    bars, tuplets = {}, set()
    for s in sorted(layout.syms, key=lambda s: s.cx):
        token = tokens.get(s.i)
        if s.staff >= 0 and token and token["cls"]["v"].startswith("tuplet"):
            tuplets.add((s.staff, s.bar))
        if (s.staff >= 0 and token and token["real"]["p"] >= 0.5
                and token["cls"]["v"].partition("_")[0] in ("note", "rest")
                and token.get("grace", {"v": "none"})["v"] == "none" and token.get("chord", 0) <= 0.5):
            bars.setdefault((s.staff, s.bar, token["voice"]["v"]), []).append(token)
    times = {}  # the meter in force, by the staff's place in its system
    for system in layout.systems:
        for place, staff in enumerate(system.staves):
            for bar, head in enumerate(layout.staves[staff].bars):
                time = tokens.get(head, {}).get("time", {}).get("v")
                times[place] = time or times.get(place)
                if not times[place] or times[place] == "other":
                    continue
                full = 4 * Fraction(times[place])
                for voice in (1, 2):
                    line = bars.get((staff, bar, voice), [])
                    excess = sum(length(t, t["tup"]["v"]) for t in line) - full
                    doubted = [t for t in line if t["cls"]["v"].startswith("rest") and t["real"]["p"] < 0.9
                               and length(t, t["tup"]["v"]) == excess]
                    if doubted:
                        false = min(doubted, key=lambda t: t["real"]["p"])
                        false["real"]["p"] = 0.0
                        line = [t for t in line if t is not false]
                    if (staff, bar) in tuplets or sum(length(t, "none") for t in line) != full:
                        continue
                    onset = 0
                    for token in line:
                        token["tup"]["v"], token["onset"], token["onset_p"] = "none", float(onset), 1.0
                        if "onset_beat_p" in token:
                            # copisteria counts a beat in 48 steps.
                            token["onset_beat_p"] = np.eye(len(token["onset_beat_p"]))[int(onset)]
                            token["onset_frac_p"] = np.eye(len(token["onset_frac_p"]))[int(onset % 1 * 48)]
                            token["tup_p"] = np.eye(len(token["tup_p"]))[0]  # no tuplet
                        onset += length(token, "none")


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
            found.append({"text": text, "bar": (s.staff, s.bar),
                          "xyxy": [s.box[0], staff.y0 - 2 * space, s.box[2], staff.y0 - space]})
        else:
            unclear += 1
    return found, unclear


def find_boxes(image: np.ndarray, staff, top: float) -> list:
    """The frames printed above a staff, as (middle, the inside with everything but its text made white)."""
    space = staff.sp
    left, top = max(0, int(staff.x0 - 3 * space)), max(0, int(top), int(staff.y0 - 9 * space))
    area = image[top:max(top, int(staff.y0)), left:int(staff.x1 + 2 * space)]
    if min(area.shape) < 2 * space:
        return []
    ink = cv2.adaptiveThreshold(cv2.GaussianBlur(area, (0, 0), space / 12), 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                cv2.THRESH_BINARY_INV, int(3 * space) | 1, 15)
    outlines, tree = cv2.findContours(ink, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    boxes = []
    for outline, (_, _, _, parent) in zip(outlines, tree[0] if tree is not None else []):
        x, y, wide, tall = cv2.boundingRect(outline)
        # Only a hole in the ink can be the inside of a frame.
        if parent < 0 or not (1.3 * space < tall < 4.5 * space and space < wide < 8 * space):
            continue
        if cv2.contourArea(outline) < 0.8 * wide * tall:
            continue
        inside = np.zeros(area.shape, np.uint8)
        cv2.drawContours(inside, [outline], -1, 1, -1)
        inside = cv2.erode(inside, np.ones((3, 3), np.uint8), iterations=max(1, round(space / 12)))
        part = (slice(y, y + tall), slice(x, x + wide))
        text = np.where(inside[part], ink[part], 0)
        count, labels, sizes, _ = cv2.connectedComponentsWithStats(text, connectivity=8)
        large = [i for i in range(1, count) if sizes[i][3] > 0.35 * tall]
        if not large:
            continue
        rows, columns = np.nonzero(np.isin(labels, large))
        glyphs = (slice(y + rows.min(), y + rows.max() + 1), slice(x + columns.min(), x + columns.max() + 1))
        boxes.append((left + x + wide / 2, np.where(inside[glyphs], area[glyphs], 255).astype(np.uint8)))
    return boxes


def match_shape(text: np.ndarray, known: dict) -> tuple:
    """How well one printed character fits the best of the known shapes, and which one that is."""
    # The white edge gives a solid shape, such as a plain I, something to stand out from.
    soft = lambda shape: cv2.GaussianBlur(np.pad(shape, 2).astype(np.float32), (0, 0), 1).ravel()
    dark = soft(cv2.resize(255 - text, (16, 24), interpolation=cv2.INTER_AREA))
    fits = []
    for name, shapes in known.items():
        for packed in shapes:
            shape = np.unpackbits(np.frombuffer(bytes.fromhex(packed), np.uint8)).reshape(24, 16)
            fits.append((float(np.corrcoef(dark, soft(shape))[0, 1]), name))
    return max(fits)


def read_boxed_number(text: np.ndarray) -> str:
    """Reads the number in a frame digit by digit, or as a whole when its digits touch."""
    ink = cv2.threshold(text, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    count, _, sizes, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    digits = sorted(tuple(sizes[i][:4]) for i in range(1, count) if sizes[i][3] > 0.5 * text.shape[0])
    if all(wide < 1.15 * tall for _, _, wide, tall in digits):
        fits = [match_shape(text[y:y + tall, x:x + wide], DIGITS) for x, y, wide, tall in digits]
        return "".join(digit for _, digit in fits) if all(fit > 0.7 for fit, _ in fits) else ""
    space = text.shape[0] / 1.8
    edge = round(1.2 * space)
    return read_number(cv2.copyMakeBorder(text, edge, edge, edge, edge, cv2.BORDER_CONSTANT, value=255), space)


def rehearsal_marks(layout, image: np.ndarray) -> list:
    """Reads the boxed numbers and letters above the staves, as (staff, bar, text)."""
    # shortcut: a number or one letter in a frame. Circled marks and ones like AA or A1 are left out.
    found = []
    for index, staff in enumerate(layout.staves):
        above = max((other.y1 for other in layout.staves if other.y1 < staff.y0), default=0)
        starts = [layout.bar_box(index, bar)[0] for bar in range(len(staff.bars))]
        for middle, text in find_boxes(image, staff, above) if starts else []:
            bar = min(range(len(starts)), key=lambda i: abs(starts[i] - middle))
            found.append((index, bar, text))
    # A page marks its sections with numbers or with letters, and B looks much like 8.
    wide = [text.shape[1] > 1.3 * text.shape[0] for *_, text in found]
    narrow = [text for (*_, text), is_wide in zip(found, wide) if not is_wide]
    numbers = any(wide) or sum(match_shape(t, DIGITS)[0] for t in narrow) > sum(match_shape(t, LETTERS)[0] for t in narrow)
    marks = []
    for staff, bar, text in found:
        if numbers:
            name = read_boxed_number(text)
        else:
            fit, name = match_shape(text, LETTERS)
            name = name if fit > 0.7 else ""
        if name:
            marks.append((staff, bar, name))
    return marks


def write_marks(score: str, marks: list, layout, counts: list) -> str:
    """Puts each rehearsal mark at the start of its bar."""
    long_rests = {item["bar"]: int(item["text"]) for item in counts}
    parts = score.count("<score-part ")
    numbers, number = {}, 1
    for system in layout.systems:
        bars = {}
        for staff, columns in zip(system.staves, system.columns):
            for bar, column in enumerate(columns):
                bars.setdefault(column, []).append((staff, bar))
        for column in sorted(bars):
            numbers.update(dict.fromkeys(bars[column], number))
            # copisteria writes out the bars of a long rest only when the page has a single part.
            number += max(long_rests.get(bar, 1) for bar in bars[column]) if parts == 1 else 1
    if number - 1 != score.count("<measure ") / max(parts, 1):
        print("[copista] The bars do not add up, so the rehearsal marks were left out.", flush=True)
        return score
    for staff, bar, text in marks:
        direction = ('<direction placement="above"><direction-type>'
                     f"<rehearsal>{text}</rehearsal></direction-type></direction>")
        score = re.sub(rf'<measure number="{numbers[staff, bar]}"[^>]*>', lambda m: m[0] + direction, score, count=1)
    return score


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
    settle_voices(reading)
    settle_lengths(reading)
    counts, unclear = rest_counts(reading, np.asarray(page))
    score = write.write(reading, texts=counts, image=page)
    score = write_marks(score, rehearsal_marks(reading.layout, np.asarray(page)), reading.layout, counts)
    if unclear:
        # score_builder reports this to the player.
        field = f'<miscellaneous><miscellaneous-field name="uncounted-rests">{unclear}</miscellaneous-field></miscellaneous>'
        score = score.replace("</identification>", field + "</identification>", 1)
    return score


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(read_page(Path(sys.argv[1])), encoding="utf-8")
