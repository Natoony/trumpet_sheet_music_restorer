"""Audio package exports."""

from app.audio.transcription import (
    transcribe_audio_file,
    CREPEPredictor,
    BasicPitchPredictor,
    detect_onsets_librosa,
    segment_notes_from_pitch,
)
from app.audio.quantization import (
    segments_to_music21,
    transcription_to_musicxml,
    quantize_duration,
    quantize_offset,
)

__all__ = [
    "transcribe_audio_file",
    "CREPEPredictor",
    "BasicPitchPredictor",
    "detect_onsets_librosa",
    "segment_notes_from_pitch",
    "segments_to_music21",
    "transcription_to_musicxml",
    "quantize_duration",
    "quantize_offset",
]