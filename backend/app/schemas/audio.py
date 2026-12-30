"""Audio-specific schemas."""

from typing import List, Optional

from pydantic import BaseModel, Field


class AudioSegment(BaseModel):
    """A detected note segment from audio."""

    start_time: float = Field(..., description="Start time in seconds")
    end_time: float = Field(..., description="End time in seconds")
    frequency_hz: float = Field(..., description="Fundamental frequency in Hz")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Pitch confidence")
    midi_note: Optional[int] = Field(default=None, description="Quantized MIDI note number")
    note_name: Optional[str] = Field(default=None, description="Note name (e.g., 'C4')")


class OnsetInfo(BaseModel):
    """Detected onset/attack."""

    time: float = Field(..., description="Onset time in seconds")
    strength: float = Field(..., ge=0.0, le=1.0, description="Onset strength")


class TranscriptionResult(BaseModel):
    """Complete audio transcription result."""

    segments: List[AudioSegment]
    onsets: List[OnsetInfo]
    estimated_tempo_bpm: float
    estimated_time_signature: str
    estimated_key_signature: Optional[str]
    duration_seconds: float
    sample_rate: int
    engine_used: str


class AudioUploadResponse(BaseModel):
    """Response after audio upload, before processing."""

    job_id: str
    upload_url: str
    expires_in: int
    max_duration_seconds: int
    supported_formats: List[str]


class LiveTranscriptionConfig(BaseModel):
    """Configuration for live microphone transcription."""

    sample_rate: int = 16000
    chunk_duration_ms: int = 100
    crepe_capacity: str = "tiny"
    confidence_threshold: float = 0.6
    onset_threshold: float = 0.3
    min_note_duration_ms: int = 80


class LiveTranscriptionChunk(BaseModel):
    """Single chunk result from live transcription."""

    timestamp: float  # seconds since start
    frequency_hz: Optional[float]
    confidence: float
    note_name: Optional[str]
    midi_note: Optional[int]
    is_onset: bool