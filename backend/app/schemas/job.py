"""Job request/response schemas."""

import unicodedata
import uuid
from datetime import datetime
from typing import Annotated, Any, Dict, List, Optional

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, field_validator

from app.models.job import JobStatus, JobType
from app.pipelines.score_rebuilder import INSTRUMENTS


def printable(text: str) -> str:
    """Drops control characters and the two non-characters, which MusicXML and PostgreSQL cannot hold."""
    return "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cs") and c not in "\ufffe\uffff")


def _known_key(v: Optional[str]) -> Optional[str]:
    if v is None or v == "Auto-detect":
        return None
    valid_keys = {
        "C", "G", "D", "A", "E", "B", "F#",
        "F", "Bb", "Eb", "Ab", "Db", "Gb",
        "Am", "Em", "Bm", "F#m", "C#m",
        "Dm", "Gm", "Cm", "Fm", "Bbm",
    }
    if v not in valid_keys:
        raise ValueError(f"Invalid key signature: {v}")
    return v


def _known_time(v: Optional[str]) -> Optional[str]:
    if v is None or v == "Auto-detect":
        return None
    valid_times = {"4/4", "3/4", "2/4", "6/8", "2/2", "3/8", "12/8", "5/4", "7/8"}
    if v not in valid_times:
        raise ValueError(f"Invalid time signature: {v}")
    return v


Text = Annotated[str, StringConstraints(max_length=200), AfterValidator(printable)]
KeyName = Annotated[Optional[str], AfterValidator(_known_key)]
TimeName = Annotated[Optional[str], AfterValidator(_known_time)]


class ImageProcessingOptions(BaseModel):
    """Options for image/PDF processing."""

    do_deskew: bool = True
    do_torn: bool = True
    do_blurry: bool = True
    thorough: bool = False
    dpi: int = Field(default=400, ge=200, le=600)
    min_width: int = Field(default=2400, ge=1200, le=4800)
    engine_choice: str = Field(default="auto", pattern="^(auto|oemer|audiveris)$")
    override_key: KeyName = None
    override_time: TimeName = None
    written_for: str = "concert"  # the instrument the page was written for
    mark_cutoffs: bool = False
    title: Optional[Text] = None
    composer: Optional[Text] = None

    @field_validator("written_for")
    @classmethod
    def validate_instrument(cls, v: str) -> str:
        if v not in INSTRUMENTS:
            raise ValueError(f"Unknown instrument: {v}")
        return v


class AudioProcessingOptions(BaseModel):
    """Options for audio processing."""

    engine: str = Field(default="auto", pattern="^(crepe|basic-pitch|pyin|auto)$")
    crepe_capacity: str = Field(default="tiny", pattern="^(tiny|small|medium|large)$")
    onset_threshold: float = Field(default=0.3, ge=0.0, le=1.0)
    min_note_duration_ms: int = Field(default=50, ge=10, le=500)
    quantize_rhythm: bool = True
    tempo_hint_bpm: Optional[float] = Field(default=None, ge=40, le=240)
    time_signature_hint: TimeName = None
    key_signature_hint: KeyName = None
    title: Optional[Text] = None
    composer: Optional[Text] = None


class HybridProcessingOptions(BaseModel):
    """Options for hybrid (image + audio) processing."""

    image_options: ImageProcessingOptions
    audio_options: AudioProcessingOptions
    fusion_strategy: str = Field(default="best", pattern="^(best|merge|image-primary|audio-primary)$")


class JobCreate(BaseModel):
    """Request to create a new processing job."""

    job_type: JobType
    options: Dict[str, Any]  # Validated per job_type in the endpoint

    @field_validator("options")
    @classmethod
    def validate_options(cls, v: Dict[str, Any], info) -> Dict[str, Any]:
        job_type = info.data.get("job_type")
        if job_type == JobType.IMAGE:
            ImageProcessingOptions(**v)
        elif job_type == JobType.AUDIO:
            AudioProcessingOptions(**v)
        elif job_type == JobType.HYBRID:
            HybridProcessingOptions(**v)
        return v


class JobResponse(BaseModel):
    """Job response (list view)."""

    id: uuid.UUID
    job_type: JobType
    status: JobStatus
    title: str
    original_filename: str
    progress: int
    current_step: Optional[str]
    page_count: Optional[int]
    duration_seconds: Optional[float]
    created_at: datetime
    completed_at: Optional[datetime]
    error_message: Optional[str]

    class Config:
        from_attributes = True


class JobDetail(JobResponse):
    """Job response with full details."""

    started_at: Optional[datetime]
    options: Dict[str, Any]
    original_file_size: int
    original_content_type: str
    steps_completed: List[str]
    logs: List[str]
    omr_engine_used: Optional[str] = None
    audio_engine_used: Optional[str] = None


class NoteOutOfRange(BaseModel):
    bar: str
    note: str


class BarsToCheck(BaseModel):
    text: str
    bars: List[int]


class PartDetail(BaseModel):
    """What to look out for in a finished score, shown for one instrument."""

    out_of_range: List[NoteOutOfRange]
    to_check: List[BarsToCheck]


class JobChange(BaseModel):
    """What a player can change on a saved score."""

    composer: Optional[Text]


class JobProgressUpdate(BaseModel):
    """WebSocket progress update."""

    job_id: uuid.UUID
    status: JobStatus
    progress: int
    current_step: Optional[str]
    started_at: Optional[datetime]
    steps_completed: List[str]
    logs: List[str]
    error_message: Optional[str] = None


class JobCancelRequest(BaseModel):
    """Request to cancel a job."""

    job_id: uuid.UUID


class JobListParams(BaseModel):
    """Query parameters for job listing."""

    status: Optional[JobStatus] = None
    job_type: Optional[JobType] = None
    search: Optional[str] = Field(default=None, max_length=200)
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    sort_by: str = Field(default="created_at", pattern="^(created_at|updated_at|completed_at)$")
    sort_order: str = Field(default="desc", pattern="^(asc|desc)$")


class JobListResponse(BaseModel):
    """Paginated job list response."""

    items: List[JobResponse]
    total: int
    limit: int
    offset: int