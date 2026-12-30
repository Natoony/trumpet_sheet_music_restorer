"""Rhythm quantization and MusicXML generation from audio transcription."""

import logging
from fractions import Fraction
from typing import List, Optional, Tuple

from music21 import (
    clef,
    converter,
    duration,
    instrument,
    key,
    metadata,
    meter,
    note,
    pitch,
    stream,
    tempo,
)

from app.schemas.audio import AudioSegment, TranscriptionResult
from app.utils.logging import get_logger

logger = get_logger(__name__)

# Standard note durations (quarter note = 1.0)
DURATION_MAP = {
    "whole": 4.0,
    "half": 2.0,
    "quarter": 1.0,
    "eighth": 0.5,
    "sixteenth": 0.25,
    "thirtysecond": 0.125,
}

# Tuplets
TUPLET_RATIOS = {
    "triplet": (2, 3),  # 2 in the time of 3
    "quintuplet": (4, 5),
    "septuplet": (4, 7),
}


def quantize_duration(
    duration_ql: float,
    tempo_bpm: float,
    time_sig: str,
    grid_resolution: float = 0.125,  # 16th note
) -> Tuple[float, Optional[str]]:
    """
    Quantize a duration in quarter lengths to the nearest standard duration.

    Returns:
        (quantized_duration, tuplet_type)
    """
    # Time signature denominator gives beat unit
    ts = meter.TimeSignature(time_sig)
    beat_unit = ts.beatDuration.quarterLength  # e.g., 1.0 for 4/4, 0.5 for 6/8

    # Snap to grid
    quantized = round(duration_ql / grid_resolution) * grid_resolution

    # Check for tuplets
    tuplet_type = None
    for name, (num, denom) in TUPLET_RATIOS.items():
        # Tuplet duration = beat_unit * num / denom
        tuplet_dur = beat_unit * num / denom
        if abs(quantized - tuplet_dur) < grid_resolution / 2:
            tuplet_type = name
            quantized = tuplet_dur
            break

    # Clamp to reasonable range
    quantized = max(0.0625, min(quantized, 4.0))  # 64th to whole

    return quantized, tuplet_type


def quantize_offset(
    offset_ql: float,
    grid_resolution: float = 0.125,
) -> float:
    """Quantize an offset to the nearest grid position."""
    return round(offset_ql / grid_resolution) * grid_resolution


def segments_to_music21(
    transcription: TranscriptionResult,
    transpose_semitones: int = 0,
    title: Optional[str] = None,
    composer: Optional[str] = None,
    override_key: Optional[str] = None,
    override_time: Optional[str] = None,
) -> stream.Score:
    """
    Convert transcription segments to a music21 Score.

    Args:
        transcription: TranscriptionResult from audio pipeline
        transpose_semitones: Transposition (e.g., +2 for concert to Bb trumpet)
        title: Score title
        composer: Composer name
        override_key: Force key signature
        override_time: Force time signature

    Returns:
        music21 Score object
    """
    score = stream.Score()
    md = metadata.Metadata()
    md.title = title or "Audio Transcription"
    if composer:
        md.composer = composer
    score.insert(0, md)

    part = stream.Part()
    tpt_inst = instrument.Trumpet()
    tpt_inst.partName = "B♭ Trumpet"
    tpt_inst.partAbbreviation = "B♭ Tpt."
    part.insert(0, tpt_inst)
    part.insert(0, clef.TrebleClef())

    # Determine key and time signature
    if override_key:
        k = key.Key(override_key.replace("b", "-"))
        active_key = key.KeySignature(k.sharps)
    elif transcription.estimated_key_signature:
        k = key.Key(transcription.estimated_key_signature)
        active_key = key.KeySignature(k.sharps)
    else:
        active_key = key.KeySignature(0)  # C major

    if override_time:
        active_ts = meter.TimeSignature(override_time)
    else:
        active_ts = meter.TimeSignature(transcription.estimated_time_signature)

    part.insert(0, active_key)
    part.insert(0, active_ts)

    # Add tempo marking
    if transcription.estimated_tempo_bpm:
        mm = tempo.MetronomeMark(number=transcription.estimated_tempo_bpm)
        part.insert(0, mm)

    # Convert segments to notes/rests
    current_offset = 0.0
    grid_res = 0.125  # 16th note grid

    for seg in transcription.segments:
        # Add rest if there's a gap
        gap = seg.start_time * (transcription.estimated_tempo_bpm / 60.0) - current_offset
        if gap > 0.02:  # Threshold for adding a rest
            rest_dur = quantize_duration(gap, transcription.estimated_tempo_bpm, active_ts.ratioString, grid_res)
            if rest_dur[0] > 0:
                r = note.Rest(quarterLength=rest_dur[0])
                part.insert(current_offset, r)
                current_offset += rest_dur[0]

        # Create note
        if seg.midi_note is not None:
            midi = seg.midi_note + transpose_semitones
            midi = max(0, min(127, midi))  # Clamp to MIDI range

            n = note.Note(midi)
            dur_ql = (seg.end_time - seg.start_time) * (transcription.estimated_tempo_bpm / 60.0)
            quant_dur, tuplet = quantize_duration(dur_ql, transcription.estimated_tempo_bpm, active_ts.ratioString, grid_res)

            n.duration = duration.Duration(quant_dur)
            n.quarterLength = quant_dur

            if tuplet:
                # Add tuplet marking (simplified)
                pass

            part.insert(current_offset, n)
            current_offset += quant_dur

    # Make measures
    measured = part.makeMeasures()
    measured.insert(0, active_key)
    measured.insert(0, active_ts)

    # Auto-beam
    try:
        measured.makeBeams(inPlace=True)
    except Exception as e:
        logger.debug(f"Auto-beaming failed: {e}")

    score.insert(0, measured)
    return score


def save_musicxml(score: stream.Score, output_path: str) -> str:
    """Save score as MusicXML."""
    score.write("musicxml", fp=output_path)
    return output_path


async def transcription_to_musicxml(
    transcription: TranscriptionResult,
    output_path: str,
    **kwargs,
) -> str:
    """Convert transcription to MusicXML file."""
    score = segments_to_music21(transcription, **kwargs)
    return save_musicxml(score, output_path)