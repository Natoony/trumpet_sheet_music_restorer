"""
Makes the instrument sounds in src/assets/samples from the FluidR3 soundfont.

The results are committed, so this only runs again when instruments.json gets a new "program":

    pip install numpy soundfile tinysoundfont
    python scripts/make_samples.py FluidR3_GM.sf2

The soundfont is in https://deb.debian.org/debian/pool/main/f/fluid-soundfont/fluid-soundfont_3.1.orig.tar.gz

Every General MIDI program becomes one FLAC file with a note every few semitones, one after another.
index.json says where each note is: [pitch as a MIDI number, start, loop start, loop end],
with times in seconds. Sounds that die away by themselves, such as a piano, have no loop: [pitch, start, end].
"""

import json
import sys
from pathlib import Path

import numpy as np
import soundfile
import tinysoundfont

RATE = 24000
APART = 5  # semitones between recorded notes, so a note is never moved by more than 3
DYING = {1, 7, 9, 10, 12, 13, 14, 15, 25, 26, 34, 47, 48, 106}
RING = 3.0
LOOP_FROM, LOOP_LENGTH, BLEND = 0.5, 0.8, 0.12
GAP = np.zeros(RATE // 20, np.float32)
LOUDNESS = 0.1

FRONTEND = Path(__file__).parents[1]


def record(synth, note: int, seconds: float) -> np.ndarray:
    synth.sounds_off()
    synth.generate(RATE // 10)
    synth.noteon(0, note, 90)
    sound = np.frombuffer(synth.generate(int(seconds * RATE)), np.float32).reshape(-1, 2).mean(axis=1)
    synth.noteoff(0, note)
    loud = np.abs(sound) > 0.01 * np.abs(sound).max()
    return sound[max(np.argmax(loud) - RATE // 500, 0):].copy()


def steady(sound: np.ndarray) -> np.ndarray:
    """Evens out swells once the note has started, because a loop would repeat them as a pulse."""
    size = RATE // 6
    total = np.cumsum(np.pad(sound.astype(np.float64) ** 2, (size // 2 + 1, size - size // 2), "edge"))
    level = np.sqrt((total[size:] - total[:-size])[: len(sound)] / size)
    start = int(LOOP_FROM * RATE) - int(BLEND * RATE)
    held = np.maximum(level, 0.1 * level[start])
    held[:start] = held[start]
    return (sound * held[start] / held).astype(np.float32)


def tuning(sound: np.ndarray, note: int) -> float:
    """How far the held note is from its name, in semitones. Choirs and high strings drift the most."""
    size = 1 << 17
    power = np.abs(np.fft.rfft(sound * np.hanning(len(sound)), size)) ** 2
    hz = np.fft.rfftfreq(size, 1 / RATE)
    pitch = 440 * 2 ** ((note - 69) / 12)
    off = weight = 0.0
    for harmonic in (1, 2, 3, 4):
        near = np.abs(hz / (pitch * harmonic) - 1) < 0.045
        if near.any():
            strength = power[near].sum()
            off += (power[near] * 12 * np.log2(hz[near] / (pitch * harmonic))).sum()
            weight += strength
    return round(off / weight, 2)


def loop(sound: np.ndarray):
    """Cuts the sound where it best matches an earlier moment, and blends the two so the join is not heard."""
    start, blend = int(LOOP_FROM * RATE), int(BLEND * RATE)
    before = sound[start - blend:start]
    first = start + int(LOOP_LENGTH * RATE)

    def likeness(end):
        there = sound[end - blend:end]
        return before @ there / (np.linalg.norm(before) * np.linalg.norm(there) + 1e-9)

    end = max(range(first, first + RATE // 3), key=likeness)
    there = sound[end - blend:end]
    match = likeness(end)
    fade = np.linspace(0, 1, blend, dtype=np.float32)
    # Alike waves add up, unlike ones only add their power. This keeps the level even in both cases.
    even = np.sqrt(fade**2 + (1 - fade) ** 2 + 2 * fade * (1 - fade) * max(match, 0))
    sound[end - blend:end] = (there * (1 - fade) + before * fade) / even
    after = sound[start:start + len(GAP)]  # players read a little past the loop
    return np.concatenate([sound[:end], after]), start, end, match


def main(soundfont: str) -> None:
    out = FRONTEND / "src/assets/samples"
    out.mkdir(parents=True, exist_ok=True)
    ranges = {}
    for entry in json.loads((FRONTEND.parent / "instruments.json").read_text(encoding="utf-8")):
        low, high = (note + entry["chromatic"] + 12 * entry["octave"] for note in entry["range"])
        old = ranges.get(entry["program"], (low, high))
        ranges[entry["program"]] = min(low, old[0]), max(high, old[1])

    synth = tinysoundfont.Synth(samplerate=RATE, gain=-6)
    font = synth.sfload(soundfont)
    index = {}
    for program, (low, high) in sorted(ranges.items()):
        synth.program_select(0, font, 0, program - 1)
        dying = program in DYING
        pieces, places, at, worst = [], [], 0, 1.0
        for note in range(low + 2, high + 3, APART):
            # The soundfont stops short of the top of some instruments, so take its last note instead.
            for note in range(note, note - APART, -1):
                sound = record(synth, note, RING if dying else 2.2)
                if sound.any():
                    break
            else:
                continue
            pitch = float(note)
            if dying:
                quiet = np.abs(sound) > 0.003 * np.abs(sound).max()
                sound = sound[: len(sound) - np.argmax(quiet[::-1])]
                tail = min(len(sound) // 2, RATE)
                sound[-tail:] *= np.linspace(1, 0, tail, dtype=np.float32) ** 2
                marks, level = [len(sound)], sound[: RATE // 2]
            else:
                sound, start, end, match = loop(steady(sound))
                pitch = round(note + tuning(sound[start:end], note), 2)
                marks, level, worst = [start, end], sound[start:end], min(worst, match)
            gain = min(LOUDNESS / np.sqrt(np.mean(level**2)), 0.9 / np.abs(sound).max())
            pieces += [sound * gain, GAP]
            places.append([pitch] + [round((at + mark) / RATE, 5) for mark in [0, *marks]])
            at += len(sound) + len(GAP)
        file = out / f"{program}.flac"
        soundfile.write(file, np.concatenate(pieces), RATE, subtype="PCM_16", compression_level=1.0)
        index[program] = places
        print(program, len(places), "notes", file.stat().st_size // 1024, "KB", f"{worst:.2f}")
    text = ",\n".join(f'  "{program}": {json.dumps(places)}' for program, places in index.items())
    (out / "index.json").write_text(f"{{\n{text}\n}}\n", encoding="utf-8")


main(sys.argv[1])
