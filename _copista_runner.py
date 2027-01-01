"""Reads one page image with copista (KobiMusic's copisteria) and writes it as MusicXML.

Usage: python _copista_runner.py page.png out.musicxml
Runs in the Python that has copisteria; see COPISTA.md for the set-up.
"""
import copy
import hashlib
import http.client
import os
import re
import sys
import urllib.request
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import escape

import cv2
import numpy as np

import stop_with_parent

WEIGHTS = {
    "evidence-2m.pt": "7a3eb0362b44016e941680c5df1e133239576592ab134057c3dbac8e9f3b8838",
    "small/v7_obj-recall-30m_best.pt": "9f1db282271fb1064461387da4a2e15de14b099c49b619c21429cdc45be85cfe",
}
SOURCE = "https://huggingface.co/kobimusic/copista-28m/resolve/main/"
# The text reader: PP-OCRv5 mobile by PaddlePaddle (Apache License 2.0), which finds lines of text and then reads them.
TEXT_SOURCE = "https://huggingface.co/PaddlePaddle/"
TEXT_FILES = {
    "find.onnx": ("PP-OCRv5_mobile_det_onnx/resolve/e6f4fa85f00e168c862bc462aebca69eef9b3d3d/inference.onnx",
                  "a431985659dc921974177a95adcfbb90fd9e51989a5e04d70d0b75f597b6e61d"),
    "read.onnx": ("latin_PP-OCRv5_mobile_rec_onnx/resolve/89d3a50e2c27e2e7cceeab0e944c25c807d5db4f/inference.onnx",
                  "7888113072263cb471b93f66dd5e2ad70548dc526fa1ace760d0d973dd121498"),
    "read.yml": ("latin_PP-OCRv5_mobile_rec_onnx/resolve/89d3a50e2c27e2e7cceeab0e944c25c807d5db4f/inference.yml",
                 "0bbe984570f597af3638e50bdf2e8276f3ab26a61966096538b3b0d1849f5c84"),
}
# Words that tell a player what to do. A line of text is kept when at least half of its words are here, so that
# lyrics, handwriting and misread ink stay out.
SMALL_WORDS = frozenset("a ad al alla all and as col con da dal for hold in ma no non off on one or the tre two with".split())
PLAYING_WORDS = frozenset("""
    accel accelerando adagio agitato allargando allegretto allegro andante andantino animato arco assai attacca
    ballad bell bells bend bis blues brassy breath breathe bright brightly brillante brio brush brushes bucket
    calando calmly calmo cantabile closed coda colla come cresc crescendo cue cued cup dark deciso decresc
    decrescendo dim diminuendo div divisi doit dolce dolcissimo doppio drag echo energico ensemble espr espress
    espressivo expressively fall fast faster fermata fine flowing flutter flz freely funk funky fuoco gently giocoso
    gioioso gliss glissando gradually grandioso grave grazioso growl hard harmon hat heavily heavy held intenso jazz
    largamente larghetto largo latin legato leggiero lento light lightly lip lively maestoso marc marcato march
    marcia meno misterioso moderate moderately moderato molto morendo mosso moto mute muted mysteriously nat
    naturale open opt optional ord ossia ottava passionato pesante piu pizz pizzicato più play players plunger poco
    poi prestissimo presto primo quasi rall rallentando rapido relaxed rip rit ritard ritardando riten ritenuto
    rubato scherzando scoop secco segno segue sempre senza shake short sim simile slow slower slowly smooth smoothly
    soft softly soli solo sonore sord sordino sost sostenuto spiccato spirito stacc staccato steady stem stopped
    straight stretto stringendo strong style suave sub subito sul sweetly swing swung tacet tasto tempo ten tenuto
    tongue tongued tranquillo trem tremolo trill tutta tutti unis unison vaudeville vib vibrato vivace vivo wa wah
    waltz warm warmly without
""".split())
# Where the player goes next. These stand at the end of their bar.
JUMP = re.compile(r"\W*(d\. ?[cs]\b\.?( al\b.*)?|(to|al) coda|fine)\W*", re.IGNORECASE)
DYNAMICS = frozenset("pppp ppp pp p mp mf f ff fff ffff fp fz sf sfz sffz sfp rf rfz".split())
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


def fetch_weights(folder: Path, files: dict) -> None:
    """Downloads the model files that are missing, and keeps only files with the expected checksum."""
    for name, (address, checksum) in files.items():
        target = folder / name
        if target.is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"[copista] Downloading {name} ...", flush=True)
        with urllib.request.urlopen(address, timeout=60) as reply:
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


def drop_end_signs(reading) -> None:
    """A time signature after the last bar line announces the next line's. copisteria can take it for a bar with a note."""
    layout = reading.layout
    for system in layout.systems:
        last = [layout.bar_box(k, len(layout.staves[k].bars) - 1) for k in system.staves if len(layout.staves[k].bars) > 1]
        if len(last) < len(system.staves) or any(box[2] - box[0] > 4 * layout.sp for box in last):
            continue
        for k, columns in zip(system.staves, system.columns):
            bar = len(columns) - 1
            for symbol in layout.syms:
                if symbol.staff == k and symbol.bar == bar and symbol.i in reading.tok:
                    reading.tok[symbol.i]["real"]["p"] = 0.0
            columns.pop()
            layout.staves[k].bars.pop()


def mark_empty_bars(symbols: list, lost: list) -> tuple:
    """
    copisteria drops a bar at either end of a line when it finds nothing within 4 spaces of the staff, and the
    piece is then a bar short. Puts a stand-in rest in each bar that the detector is sure of, and adds its box to lost.
    """
    centre = lambda s: ((s["xyxy"][0] + s["xyxy"][2]) / 2, (s["xyxy"][1] + s["xyxy"][3]) / 2)
    added, sources = [], []
    for index, bar in enumerate(symbols):
        x1, y1, x2, y2 = bar["xyxy"]
        space = (y2 - y1) / 4
        if bar["cls"] != "measure" or bar["conf"] < 0.5:
            continue
        inside = [s for s in symbols if x1 <= centre(s)[0] <= x2 and y1 - 4 * space <= centre(s)[1] <= y2 + 4 * space]
        if any(s["cls"].startswith(("note", "rest", "multiRest", "mR", "repeat")) and s["conf"] >= 0.4 for s in inside):
            continue
        signs = [s["xyxy"][2] for s in inside if s["cls"].startswith(("clef", "keySig", "meterSig"))]
        left = max(signs, default=x1)
        if x2 - left < 5 * space:
            continue
        x, y = (left + x2) / 2, (y1 + y2) / 2
        box = [x - 0.6 * space, y - 0.5 * space, x + 0.6 * space, y]
        added.append({**bar, "cls": "rest_whole", "conf": 0.9, "xyxy": box, "attrs": {}, "attr_p": {}, "attr_dist": {},
                      "bbox": [box[0], box[1], box[2] - box[0], box[3] - box[1]]})
        sources.append(index)
        lost.append(box)
    return added, sources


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
    """The frames printed above a staff, as (the frame, the inside with everything but its text made white)."""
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
        boxes.append(([left + x, top + y, left + x + wide, top + y + tall], np.where(inside[glyphs], area[glyphs], 255).astype(np.uint8)))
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
        for box, text in find_boxes(image, staff, above) if starts else []:
            bar = min(range(len(starts)), key=lambda i: abs(starts[i] - (box[0] + box[2]) / 2))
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


class TextReader:
    """Finds the lines of text on a page and reads them."""

    def __init__(self, folder: Path):
        import onnxruntime

        fetch_weights(folder, {name: (TEXT_SOURCE + path, checksum) for name, (path, checksum) in TEXT_FILES.items()})
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        self.finder, self.reader = (onnxruntime.InferenceSession(str(folder / name), options, ["CPUExecutionProvider"])
                                    for name in ("find.onnx", "read.onnx"))
        listed = (folder / "read.yml").read_text(encoding="utf-8").split("character_dict:\n")[1]
        listed = [line[4:] for line in listed.splitlines() if line.startswith("  - ")]
        # Only quotes are written in quotes. The first place means "nothing here".
        self.characters = [""] + ["'" if c == "''''" else c.strip("'\"") or c[1:2] for c in listed] + [" "]

    def find(self, page: np.ndarray, scale: float) -> list:
        """The boxes around the lines of text."""
        tall, wide = (max(32, round(side * scale / 32) * 32) for side in page.shape)
        small = cv2.resize(page, (wide, tall), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        picture = np.stack([(small - mean) / spread for mean, spread in
                            ((0.485, 0.229), (0.456, 0.224), (0.406, 0.225))])[None].astype(np.float32)
        sure = self.finder.run(None, {"x": picture})[0][0, 0]
        boxes = []
        for outline in cv2.findContours((sure > 0.3).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            x, y, w, h = cv2.boundingRect(outline)
            if min(w, h) < 4 or sure[y:y + h, x:x + w].mean() < 0.4:
                continue
            edge = 0.75 * w * h / (w + h)  # the model marks only the core of a line
            boxes.append([max(0, x - edge) * page.shape[1] / wide, max(0, y - edge) * page.shape[0] / tall,
                          (x + w + edge) * page.shape[1] / wide, (y + h + edge) * page.shape[0] / tall])
        return boxes

    def read(self, page: np.ndarray, box: list) -> tuple:
        """The text in a box, and how sure that is from 0 to 1."""
        x1, y1, x2, y2 = (max(0, int(side)) for side in box)
        line = page[y1:y2, x1:x2]
        if min(line.shape) < 4:
            return "", 0.0
        line = cv2.resize(line, (max(48, round(48 * line.shape[1] / line.shape[0])), 48),
                          interpolation=cv2.INTER_AREA if line.shape[0] > 48 else cv2.INTER_LINEAR)
        picture = np.repeat((line.astype(np.float32) / 127.5 - 1)[None, None], 3, axis=1)
        sure = self.reader.run(None, {"x": picture})[0][0]
        best = sure.argmax(axis=1)
        kept = [i for i, c in enumerate(best) if c and (i == 0 or c != best[i - 1])]
        text = "".join(self.characters[best[i]] for i in kept).strip()
        return text, float(sure[kept, best[kept]].mean()) if kept else 0.0


def read_lines(reader: TextReader, page: np.ndarray, reading) -> list:
    """Every line of text on the page that reads clearly, as (text, box)."""
    space = float(np.median([staff.sp for staff in reading.layout.staves]))
    page = page.copy()
    for staff in reading.layout.staves:
        for (x1, y1, x2, y2), _ in find_boxes(page, staff, 0):
            # A rehearsal mark and the word under it would be taken for one piece of text.
            edge = round(0.35 * space)
            page[max(0, y1 - edge):y2 + edge, max(0, x1 - edge):x2 + edge] = 255
    real = [(reading.tok[s.i]["cls"]["v"], s) for s in reading.layout.syms if s.staff >= 0 and s.i in reading.tok]
    dynamics = [s.box for name, s in real if name.startswith("dynam_")]
    # Each size misses a few words that the other one finds.
    boxes = [box for size in (10, 12) for box in reader.find(page, size / space)]
    # copisteria also sees words such as "cresc.", without reading them.
    edge = 0.25 * space
    boxes += [[s.box[0] - edge, s.box[1] - edge, s.box[2] + edge, s.box[3] + edge] for name, s in real if name == "dynam"]
    for box in list(boxes):
        # The word in front of a dynamic, such as "più ff", reads better without it.
        # Its letters are also less tall, so a closer box is tried as well.
        boxes += [[box[0], box[1] + top * space, x1 - 0.1 * space, box[3] - low * space]
                  for x1, y1, x2, y2 in dynamics for top, low in ((0, 0), (0.7, 1))
                  if box[0] + 1.5 * space < x1 < box[2] and box[1] < (y1 + y2) / 2 < box[3]]
    lines = []
    for box in boxes:
        text, sure = reader.read(page, box) if box[2] - box[0] > 1.5 * space else ("", 0)
        # The reader doubts the note of a tempo, because that is not a letter.
        if sure > (0.75 if re.search(r"=\s*\d{2,3}\)?$", text) else 0.85):
            lines.append((text, box))
        elif box[3] - box[1] > 3 * space:
            # Two lines of text that were found as one.
            tall = box[3] - box[1]
            middle = page[int(box[1] + 0.3 * tall):int(box[1] + 0.7 * tall), int(box[0]):int(box[2])].mean(axis=1)
            cut = box[1] + 0.3 * tall + int(middle.argmax())
            halves = [reader.read(page, half) for half in ([*box[:3], cut], [box[0], cut, *box[2:]])]
            if min(sure for _, sure in halves) > 0.85:
                lines.append((" ".join(text for text, _ in halves), box))
    return lines


def overlap(one: list, other: list) -> bool:
    """Whether two boxes share more than half of the smaller one."""
    area = lambda box: max(0, box[2] - box[0]) * max(0, box[3] - box[1])
    shared = [max(one[0], other[0]), max(one[1], other[1]), min(one[2], other[2]), min(one[3], other[3])]
    return shared[0] < shared[2] and area(shared) > min(area(one), area(other)) / 2


def words_in(text: str) -> list:
    return re.findall(r"[^\W\d_]+", text.lower())


def playing_words(lines: list, taken: list) -> list:
    """The words for the player, such as "growl" or "cresc.", as text boxes for copisteria's writer."""
    found = []
    for text, box in lines:
        text = re.sub(r"(^|\s)\d+$", "", text)  # a rehearsal mark next to the word
        before = re.match(r"[^\w(]+\s", text)  # a piece of a hairpin in front of it
        if before:
            box = [box[0] + (box[2] - box[0]) * before.end() / len(text), *box[1:]]
            text = text[before.end():]
        text = " ".join(word for word in text.split() if word not in DYNAMICS)
        words = words_in(text)
        known = [word for word in words if word in PLAYING_WORDS]
        small = [word for word in words if word in SMALL_WORDS]
        if not JUMP.fullmatch(text) and (
                len("".join(words)) < 3 or not known or 2 * len(known + small) < len(words)):
            continue
        if not any(overlap(box, other) for other in taken + [item["xyxy"] for item in found]):
            found.append({"text": text, "role": "words", "xyxy": box})
    return found


def place_words(words: list, reading) -> tuple:
    """
    Moves the left edge of each word to the note it belongs to, because copisteria looks there for the nearest
    note and passes over rests. Words over a bar without notes, such as a long rest, come back as marks:
    (staff, bar, MusicXML). So do "D.C.", "Fine" and the like, with True added because they end their bar.
    """
    layout, tokens = reading.layout, reading.tok
    placed, marks = [], []
    for item in words:
        x1, y1, x2, y2 = item["xyxy"]
        index, staff = min(enumerate(layout.staves), key=lambda s: max(s[1].y0 - y2, y1 - s[1].y1))
        slack = 1.5 * staff.sp
        words = (f'<direction placement="{"above" if y2 < staff.y1 else "below"}"><direction-type>'
                 f'<words>{escape(item["text"])}</words></direction-type></direction>')
        if staff.bars and JUMP.fullmatch(item["text"]):
            boxes = [layout.bar_box(index, b) for b in range(len(staff.bars))]
            # Printed up to the bar line or from it on; otherwise over the bar's last notes.
            reach, bar = min((min(abs(x1 - box[2]), abs(x2 - box[2])), b) for b, box in enumerate(boxes))
            if reach > 2 * slack:
                bar = max((b for b, box in enumerate(boxes) if box[0] <= (x1 + x2) / 2), default=0)
            marks.append((index, bar, words, True))
            continue
        # copisteria leaves out what is over 6 spaces away, such as the upper of two lines.
        far = staff.y0 - (y1 + y2) / 2 - 5.5 * staff.sp
        if 0 < far < 2.5 * staff.sp:
            y1, y2 = y1 + far, y2 + far
        kind = lambda s: tokens[s.i]["cls"]["v"] if s.i in tokens and tokens[s.i]["real"]["p"] >= 0.5 else ""
        notes, rests = (sorted((s for s in layout.syms if s.staff == index and kind(s).startswith(name)), key=lambda s: s.cx)
                        for name in ("note_", "rest_"))
        # A word stands over its note or just in front of it, which can be before the bar line.
        note = next((s for s in notes if x1 - slack / 3 <= s.cx <= x2 + 2 * slack), None)
        if note is None:
            bar = max((b for b in range(len(staff.bars)) if layout.bar_box(index, b)[0] <= x1 + slack), default=0)
            note = min((s for s in notes if s.bar == bar), key=lambda s: abs(s.cx - x1), default=None)
            if note and any(s.bar == bar and s.cx >= x1 - slack for s in rests):
                note = next((s for s in notes if s.cx > x1), note)  # over a rest: for what is played after it
            if note is None and staff.bars:
                marks.append((index, bar, words))
                continue
        placed.append({**item, "xyxy": [note.cx if note else x1, y1, x2, y2]})
    return placed, marks


NOT_A_NAME = re.compile(r"trumpet|cornet|horn\b|clarinet|sax|flute|oboe|bassoon|trombone|tuba|euphonium|violin|viola|cello|bass\b|"
                        r"guitar|piano|score|part\b|grade|band\b|copyright|\u00a9|publish|www\.", re.I)


def top_right(lines: list, staves: list) -> list:
    """The lines of text at the top right, above the first staff, from the top down."""
    first = min(staves, key=lambda staff: staff.y0)
    wide = first.x1 - first.x0
    found = []
    for text, box in sorted(lines, key=lambda line: line[1][1]):
        if box[3] <= first.y0 and box[0] >= first.x0 + 0.45 * wide and box[2] >= first.x1 - 0.2 * wide \
                and not any(overlap(box, other) for _, other in found):
            found.append((text, box))
    return found


def composer_name(lines: list, staves: list) -> str:
    """The name at the top right."""
    for text, _ in top_right(lines, staves):
        if re.match(r"(arr|trans|words by|lyrics|text|edited|ed\b)", text, re.I):
            return ""  # the names from here on are not the composer's
        text = re.sub(r"^((words and )?music by|composed by|by)[\s:]+", "", text, flags=re.I)
        text = re.sub(r"\s*[(\[]?\s*(b\.\s*)?\d{4}.*$", "", text).strip(" ,-")
        if re.fullmatch(r"(trad(itional)?|anon(ymous)?)\.?", text, re.I):
            return text
        names = text.split()
        if len(names) > 1 and len(words_in(text)) > 1 and not re.search(r"\d", text) and \
                all(name[0].isupper() or name in ("and", "de", "der", "di", "da", "van", "von", "la", "le", "&") for name in names) \
                and not NOT_A_NAME.search(text) \
                and not all(word in PLAYING_WORDS for word in words_in(text)):
            return text
    return ""


def arranger_credit(lines: list, staves: list) -> str:
    """The arranger as printed at the top right, such as "arr. Ada Lovelace", or over two lines."""
    texts = [text for text, _ in top_right(lines, staves)]
    for text, after in zip(texts, texts[1:] + [""]):
        if re.match(r"(arr|trans(cr|\.)|orch|adapt)", text, re.I):
            if not re.search(r"(\bby|^\w+\.?)\s*:?$", text, re.I):
                return text
            return f"{text}\n{after}" if after[:1].isupper() and not NOT_A_NAME.search(after) else ""
    return ""


def subtitle(lines: list, staves: list) -> str:
    """The smaller line in the middle, under the title."""
    first = min(staves, key=lambda staff: staff.y0)
    middle, near = (first.x0 + first.x1) / 2, 0.08 * (first.x1 - first.x0)
    tall = lambda box: box[3] - box[1]
    header = sorted(((text, box) for text, box in lines if box[3] < first.y0 and abs((box[0] + box[2]) / 2 - middle) < near),
                    key=lambda line: line[1][1])
    if not header:
        return ""
    _, title = max(header, key=lambda line: tall(line[1]))
    for text, box in header:
        if box[1] > (title[1] + title[3]) / 2 and tall(box) < 0.85 * tall(title):
            words = words_in(text)
            plain = len("".join(words)) > 3 and not NOT_A_NAME.search(text) and not re.match(r"(by|arr|trans|music|words)\b", text, re.I)
            return text if plain and not all(word in PLAYING_WORDS for word in words) else ""
    return ""


def beat_note(page: np.ndarray, box: list) -> tuple:
    """The note before the "=" of a tempo, as (its MusicXML type, dots), or None when it is not clear."""
    x1, y1, x2, y2 = box
    tall = y2 - y1
    left, top = max(0, int(x1 - 1.5 * tall)), max(0, int(y1 - 0.3 * tall))
    area = page[top:int(y2 + 0.1 * tall), left:int(x2)]
    ink = cv2.threshold(area, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    count, labels, sizes, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    edge = ink.shape[0]
    shapes = sorted(((*map(int, sizes[i][:4]), i) for i in range(1, count)
                     if sizes[i][1] > 0 and sizes[i][1] + sizes[i][3] < edge and sizes[i][3] > 0.05 * tall), reverse=True)
    # From the right: the digits, the "=" (one or two flat bars), perhaps a dot, and the note.
    bar = next((n for n, (x, y, w, h, _) in enumerate(shapes) if w > max(1.3 * h, 0.15 * tall) and h < 0.3 * tall
                and 0.6 * tall < y + h / 2 < 1.15 * tall), 0)
    digits = [h for x, y, w, h, _ in shapes[:bar] if h > 0.25 * tall]
    if not digits:
        return None
    digit, equals, dots = float(np.median(digits)), shapes[bar][0], 0
    for x, y, w, h, i in shapes[bar + 1:]:
        if equals - x > 2.5 * digit:
            break
        if h < 0.45 * digit and 0.6 * h < w < 1.6 * h and h > 0.1 * digit:
            dots += 1
        if h < 1.2 * digit:
            continue
        shape = labels[y:y + h, x:x + w] == i
        head = shape[-max(3, round(0.3 * digit)):]
        columns = np.nonzero(head.any(axis=0))[0]
        stem = int(shape[round(0.15 * h):round(0.5 * h)].sum(axis=0).argmax())
        # The stem stands at the right of the head. Brackets and letters have no such head.
        if stem < 0.25 * digit or dots > 1 or columns[0] > 0.2 * digit:
            return None
        flag = w - stem > 0.35 * digit
        middle = shape[-round(0.55 * digit):, :max(1, stem - 1)]
        rows = np.nonzero(middle.sum(axis=1) > 0.3 * stem)[0]
        filled = middle[rows.min():rows.max() + 1].mean() if len(rows) else 0
        if flag:
            return ("eighth", dots) if filled > 0.5 else None
        return ("quarter" if filled > 0.6 else "half", dots)
    return None


def read_tempos(page: np.ndarray, lines: list, staves: list) -> list:
    """The tempos above the staves, such as "Fast (q = 144)", as (box, MusicXML)."""
    found = []
    for text, box in lines:
        tempo = re.fullmatch(r"(?:(.*?)[\s(\[]+|)\S{0,2}\s*[=\-\u2013\u2014]\s*(?:ca?\.?\s*)?(\d{2,3})\s*[)\]]?\.?", text)
        below = [staff for staff in staves if 0 < staff.y0 - box[3] + staff.sp < 10 * staff.sp]
        if not tempo or not below or not 30 <= int(tempo[2]) <= 300 or any(overlap(box, other) for other, _ in found):
            continue
        note = beat_note(page, box)
        if note is None:
            continue
        words, boxes = (tempo[1] or "").strip(" (["), [box]
        if not words:
            # The name of the tempo can stand over, under or before the number.
            near = [(other, its) for other, its in lines if len(words_in(other)) and not re.search(r"\d|=", other)
                    and abs(its[1] - box[1]) < 1.6 * (box[3] - box[1]) and its[2] > box[0] - 6 * (box[3] - box[1])
                    and its[0] < box[2] + (box[3] - box[1]) and len("".join(words_in(other))) > 2]
            if near:
                words, its = near[0]
                boxes.append(its)
        kind, dots = note
        beats = QUARTERS[kind] * (Fraction(3, 2) if dots else 1) * int(tempo[2])
        found.append((box, '<direction placement="above">'
                      + (f"<direction-type><words>{escape(words)}</words></direction-type>" if words else "")
                      + f"<direction-type><metronome><beat-unit>{kind}</beat-unit>{'<beat-unit-dot/>' * dots}"
                      f'<per-minute>{tempo[2]}</per-minute></metronome></direction-type><sound tempo="{float(beats):g}"/></direction>'))
        found.extend((other, "") for other in boxes[1:])
    return found


def place_tempos(tempos: list, layout) -> list:
    """The tempos as marks: (staff, bar, MusicXML)."""
    marks = []
    for box, direction in tempos:
        below = [(staff.y0, index) for index, staff in enumerate(layout.staves) if staff.y0 > box[3] - staff.sp and staff.bars]
        if direction and below:
            index = min(below)[1]
            bars = range(len(layout.staves[index].bars))
            marks.append((index, min(bars, key=lambda bar: abs(layout.bar_box(index, bar)[0] - box[0])), direction))
    return marks


def drawn_slashes() -> list:
    """Drawings of three slashes through a stem, 10 dots to a staff space, as different fonts print them."""
    drawings, fine = [], 40
    for period in (0.72, 0.85, 1.0):
        for width in (1.2, 1.5):
            for slope in (0.35, 0.6):
                drawing = np.zeros((int((2 * period + 2) * fine), 3 * fine), np.float32)
                middle, side, half = 1.5 * fine, width / 2 * fine, 0.21 * fine
                cv2.rectangle(drawing, (int(middle - 0.06 * fine), 0), (int(middle + 0.06 * fine), len(drawing)), 1, -1)
                for y in ((1 + i * period) * fine for i in range(3)):
                    low, high = y + slope * side, y - slope * side
                    cv2.fillPoly(drawing, [np.int32([[middle - side, low - half], [middle + side, high - half],
                                                     [middle + side, high + half], [middle - side, low + half]])], 1)
                drawings.append(cv2.resize(drawing, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA))
    return drawings


def slashed_notes(reading, page: np.ndarray) -> list:
    """The notes with three slashes through the stem: flutter tonguing, or a tremolo."""
    # shortcut: three slashes only. One or two would need a check of their own against beams and other marks.
    layout, tokens = reading.layout, reading.tok
    drawings, smooth, found = drawn_slashes(), {}, []
    bare = np.zeros((37, 30), np.float32)
    bare[:, 14:16] = 1
    # The flags of a 32nd note look like slashes.
    notes = [s for s in layout.syms if s.staff >= 0 and s.i in tokens and tokens[s.i]["real"]["p"] >= 0.5
             and re.fullmatch("note_(whole|half|quarter|eighth|16th)", tokens[s.i]["cls"]["v"])]
    # Print that shows through from the back of the page is much fainter than the notes.
    heads = [255 - int(page[int(s.cy), int(s.cx)]) for s in notes if not re.search("whole|half", tokens[s.i]["cls"]["v"])]
    faint = 0.4 * float(np.median(heads)) if heads else 80
    for s in notes:
        space = layout.staves[s.staff].sp
        size = round(space)
        if size not in smooth:
            smooth[size] = cv2.GaussianBlur(255 - page, (0, 0), size / 20)
        fit = 0
        for x, y in ((s.box[2] - 1, s.cy - 5.2 * space), (s.box[0] + 1, s.cy + 0.2 * space)):  # stem up, stem down
            scale = 10 / space
            move = np.float32([[scale, 0, 18 - x * scale], [0, scale, -y * scale]])
            around = np.maximum(cv2.warpAffine(smooth[size], move, (36, 50)).astype(np.float32) - faint, 0)
            fits = lambda drawing: float(cv2.matchTemplate(around, drawing, cv2.TM_CCOEFF_NORMED).max())
            best = max(map(fits, drawings))
            if best > fits(bare):  # a stem without slashes fits the bare stem better
                fit = max(fit, best)
        # On the test pages, slashes fit from 0.55 up, and everything else up to 0.45.
        if fit > 0.5:
            found.append(s)
    return found


def add_slashes(reading, page: np.ndarray) -> None:
    """Gives the slashed notes a mark that copisteria's writer puts on them."""
    from copisteria import write

    write.ORNAMENT["slashes"] = "tremolo"
    for note in slashed_notes(reading, page):
        mark = copy.copy(note)
        mark.i, mark.cls, mark.attrs = len(reading.layout.syms), "slashes", {}
        reading.layout.syms.append(mark)
        reading.tok[mark.i] = {"real": {"v": True, "p": 1.0}, "cls": {"v": "slashes", "p": 1.0}}


def check_dynamics(reader: TextReader, reading, page: np.ndarray, lines: list, words: list) -> None:
    """Drops a dynamic that is a letter of a word or the number over a long rest, and looks again for an sffz."""
    layout, tokens = reading.layout, reading.tok
    for s in layout.syms:
        name = tokens[s.i]["cls"]["v"] if s.staff >= 0 and s.i in tokens else ""
        if not name.startswith("dynam_"):
            continue
        in_word = any(box[0] < s.cx < box[2] and box[1] < s.cy < box[3] and name[6:] not in text.split()
                      for text, box in lines if any(box is word for word in words))
        texts = []
        for edge in (0.1, 0.25, 0.4, 0.6):
            edge *= layout.staves[s.staff].sp
            texts.append(reader.read(page, [s.box[0] - edge, s.box[1] - edge, s.box[2] + edge, s.box[3] + edge])[0])
        if in_word or all(text.isdigit() for text in texts):
            tokens[s.i]["real"]["p"] = 0.0
        # The detector takes sffz for sfz, sfp or fff. No other dynamic has read as "sff" on the test pages.
        elif any(text.startswith("sff") for text in texts):
            tokens[s.i]["cls"]["v"] = "dynam_sffz"


def group_sextuplets(reader: TextReader, reading, page: np.ndarray) -> None:
    """Six notes under a printed 6 are one group, where the model can see two triplets."""
    layout, tokens = reading.layout, reading.tok
    real = lambda s: s.i in tokens and tokens[s.i]["real"]["p"] >= 0.5
    for number in [s for s in layout.syms if s.staff >= 0 and real(s) and tokens[s.i]["cls"]["v"] == "tupletNum"]:
        space = layout.staves[number.staff].sp
        edge = 0.3 * space
        box = number.box
        if reader.read(page, [box[0] - edge, box[1] - edge, box[2] + edge, box[3] + edge])[0] != "6":
            continue
        notes = sorted((s for s in layout.syms if (s.staff, s.bar) == (number.staff, number.bar) and real(s)
                        and tokens[s.i]["cls"]["v"].startswith("note_") and tokens[s.i]["grace"]["v"] == "none"),
                       key=lambda s: s.cx)
        groups = [notes[i:i + 6] for i in range(len(notes) - 5)]
        groups = [group for group in groups if len({tokens[s.i]["cls"]["v"] for s in group}) == 1
                  and all(b.cx - a.cx > 0.5 * space for a, b in zip(group, group[1:]))]
        away = lambda group: abs((group[0].cx + group[-1].cx) / 2 - number.cx)
        group = min(groups, key=away, default=None)
        if group and away(group) < 1.5 * space:
            for s in group:
                tokens[s.i]["tup"]["v"] = "6/4"
                if "tup_p" in tokens[s.i]:
                    tokens[s.i]["tup_p"] = np.eye(len(tokens[s.i]["tup_p"]))[4]  # where copisteria lists 6/4


def write_marks(score: str, marks: list, layout, counts: list) -> str:
    """Puts each mark, as (staff, bar, its MusicXML), at the start of its bar, or at the end when True follows."""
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
        print("[copista] The bars do not add up, so the rehearsal marks and tempos were left out.", flush=True)
        return score
    for staff, bar, direction, *at_end in marks:
        start = rf'<measure number="{numbers[staff, bar]}"[^>]*>'
        if at_end:
            score = re.sub(rf'({start}.*?)(?=<barline location="right"|</measure>)', lambda m: m[0] + direction, score,
                           count=1, flags=re.DOTALL)
        else:
            score = re.sub(start, lambda m: m[0] + direction, score, count=1)
    return score


def bar_middles(detector, page: np.ndarray, scale: float, symbols: list) -> tuple:
    """
    The detector finds one symbol at each point, so the box around a whole bar or triplet hides a note, rest or
    accidental right in its middle. Looks again at those spots with the bar lines or the other notes cut away.
    """
    page = cv2.resize(page, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    centre = lambda box: ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    others = [centre(s["xyxy"]) for s in symbols if s["cls"].partition("_")[0] in ("note", "rest", "accid")]
    spots = []
    heights = [s["xyxy"][3] - s["xyxy"][1] for s in symbols if s["cls"] == "measure" and s["conf"] >= 0.3]
    for group in symbols:
        if not heights or not group["cls"].startswith("tuplet_") or group["conf"] < 0.1:
            continue
        (x, y), space = centre(group["xyxy"]), np.median(heights) / 4
        # The hidden note is as high or low as its neighbours, give or take, and the box is only roughly there.
        near = [a - x for a, b in others if abs(b - y) < 6 * space]
        before, after = max((d for d in near if d < 0), default=-3 * space), min((d for d in near if d >= 0), default=3 * space)
        known = any(abs(x - a) < 0.6 * space and abs(y - b) < 0.6 * space for a, b, *_ in spots)
        if min(-before, after) > 0.8 * space and not known:
            spots.append((x, y, space, [x + before + 0.3 * space, y, x + after - 0.3 * space, y]))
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


def text_reader(folder: Path):
    """The text reader, or None: a page without its words is still worth having."""
    try:
        return TextReader(folder)
    except (ImportError, OSError, RuntimeError, http.client.HTTPException) as problem:
        print(f"[copista] The words on the page are not read: {problem}", flush=True)
        return None


def read_page(image_path: Path) -> str:
    import torch
    from PIL import Image

    # copisteria asks for the unsafe loader; plain numbers only, so a model file can never run code.
    load = torch.load
    torch.load = lambda *args, **options: load(*args, **{**options, "weights_only": True})

    from copisteria import detect, front, paths, read, write
    from copisteria.revise import read_revised
    from copisteria.vision.page.staves import find_staves

    fetch_weights(paths.MODELS, {name: (SOURCE + name, checksum) for name, checksum in WEIGHTS.items()})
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
    lost = []
    empty, sources = mark_empty_bars(symbols, lost)
    if empty:
        features = np.concatenate([features[:len(symbols)], features[sources], features[len(symbols):]])
        symbols = symbols + empty
    for symbol in symbols:
        # Nothing else looks like the thick bar of a long rest, and its bar folds away when it is doubted.
        if symbol["cls"] == "multiRest" and symbol["conf"] > 0.25:
            symbol["conf"] = 0.95
    reading = read_revised(symbols, page.width, page.height, read.load_model(paths.EVIDENCE), attention=False,
                           image=page, cands=faint, feats=features)
    grey, layout = np.asarray(page), reading.layout
    for symbol in layout.syms:
        if symbol.i in reading.tok and list(symbol.box) in lost:
            reading.tok[symbol.i]["real"]["p"] = 0.0
    drop_end_signs(reading)
    fix_accidentals(reading)
    settle_voices(reading)
    header = ""
    texts, marks = [], [
        (staff, bar, f'<direction placement="above"><direction-type><rehearsal>{name}</rehearsal></direction-type></direction>')
        for staff, bar, name in rehearsal_marks(layout, grey)]
    reader = text_reader(paths.MODELS / "text") if layout.staves else None
    if reader:
        lines = read_lines(reader, grey, reading)
        tempos = read_tempos(grey, lines, layout.staves)
        texts = playing_words(lines, [box for box, _ in tempos])
        check_dynamics(reader, reading, grey, lines, [item["xyxy"] for item in texts])
        texts, over_rests = place_words(texts, reading)
        group_sextuplets(reader, reading, grey)
        marks += over_rests + place_tempos(tempos, layout)
        composer = composer_name(lines, layout.staves)
        if composer:
            texts.append({"text": composer, "role": "pgHead_composer", "xyxy": [0, 0, 0, 0]})
        # score_builder picks these up.
        header = "".join(f'<creator type="{kind}">{escape(text)}</creator>' for kind, text in (
            ("arranger", arranger_credit(lines, layout.staves)), ("subtitle", subtitle(lines, layout.staves))) if text)
    settle_lengths(reading)
    add_slashes(reading, grey)
    counts, unclear = rest_counts(reading, grey)
    score = write.write(reading, texts=counts + texts, image=page)
    score = re.sub(r"<tremolo\s*/>", '<tremolo type="single">3</tremolo>', score)
    score = write_marks(score, marks, layout, counts)
    score = score.replace("</identification>", header + "</identification>", 1)
    if unclear:
        # score_builder reports this to the player.
        field = f'<miscellaneous><miscellaneous-field name="uncounted-rests">{unclear}</miscellaneous-field></miscellaneous>'
        score = score.replace("</identification>", field + "</identification>", 1)
    return score


if __name__ == "__main__":
    stop_with_parent.watch()
    Path(sys.argv[2]).write_text(read_page(Path(sys.argv[1])), encoding="utf-8")
