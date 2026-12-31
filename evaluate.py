"""
Measures accuracy against a score you have corrected by hand.

    python evaluate.py corrected.musicxml produced.musicxml
"""

import difflib
import sys

from instruments import INSTRUMENTS
from score_builder import midi_number, read_page, single_line


def bars(path):
    """A score as bars of (MIDI pitch or None for a rest, length in quarter notes)."""
    quiet = lambda message, bar=None: None
    return [
        tuple((midi_number(*n["pitch"]) if n["pitch"] else None, n["duration"])
              for n in single_line(m) if not n["grace"])
        for m in read_page(path, 1, INSTRUMENTS["concert"], quiet)
    ]


def compare(truth, produced):
    """Returns (share of notes and rests right, share of bars exactly right)."""
    a = [event for bar in truth for event in bar]
    b = [event for bar in produced for event in bar]
    events = difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_matching_blocks()
    whole = difflib.SequenceMatcher(a=truth, b=produced, autojunk=False).get_matching_blocks()
    return (
        sum(m.size for m in events) / max(len(a), len(b), 1),
        sum(m.size for m in whole) / max(len(truth), len(produced), 1),
    )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    notes, whole_bars = compare(bars(sys.argv[1]), bars(sys.argv[2]))
    print(f"Notes and rests correct: {notes:.1%}\nBars exactly correct:    {whole_bars:.1%}")