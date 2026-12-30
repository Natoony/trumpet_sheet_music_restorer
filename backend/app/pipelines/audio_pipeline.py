"""Audio processing pipeline."""

import logging
import tempfile
from pathlib import Path
from typing import Callable, Awaitable, Optional

from app.config import settings
from app.audio.transcription import transcribe_audio_file
from app.audio.quantization import transcription_to_musicxml
from app.pipelines.score_rebuilder import rebuild_trumpet_score
from app.utils.logging import get_logger
from app.utils.storage import get_storage

logger = get_logger(__name__)

# A recording is at concert pitch. A B-flat trumpet part is written a whole tone higher.
CONCERT_TO_TRUMPET = 2


async def run_audio_pipeline(
    input_path: Path,
    work_dir: Path,
    options: dict,
    progress_callback: Optional[Callable[[str, int, str], Awaitable[None]]] = None,
) -> dict:
    """
    Run the complete audio transcription pipeline.

    Args:
        input_path: Path to input audio file
        work_dir: Working directory for intermediate files
        options: Processing options from job
        progress_callback: Async callback(step_name, progress_percent, log_message)

    Returns:
        Dict with pdf_bytes, xml_bytes, page_count (1), engine, logs
    """
    work_dir.mkdir(parents=True, exist_ok=True)

    # Extract options
    engine = options.get("engine", "auto")
    crepe_capacity = options.get("crepe_capacity", "tiny")
    onset_threshold = options.get("onset_threshold", 0.3)
    min_note_duration_ms = options.get("min_note_duration_ms", 50)
    quantize_rhythm = options.get("quantize_rhythm", True)
    tempo_hint_bpm = options.get("tempo_hint_bpm")
    time_signature_hint = options.get("time_signature_hint")
    key_signature_hint = options.get("key_signature_hint")
    transpose_semitones = options.get("transpose_semitones", 0)
    title = options.get("title")
    composer = options.get("composer")

    logs = []

    async def log_step(step: str, progress: int, message: str = ""):
        log_msg = f"[{step}] {message}" if message else f"[{step}]"
        logs.append(log_msg)
        logger.info(message or step, progress=progress)
        if progress_callback:
            await progress_callback(step, progress, log_msg)

    try:
        # Step 1: Transcribe audio
        await log_step("transcribe", 10, "Transcribing audio to notes...")
        transcription = await transcribe_audio_file(
            audio_path=input_path,
            engine=engine,
            crepe_capacity=crepe_capacity,
            onset_threshold=onset_threshold,
            min_note_duration_ms=min_note_duration_ms,
            quantize_rhythm=quantize_rhythm,
            tempo_hint_bpm=tempo_hint_bpm,
            time_signature_hint=time_signature_hint,
            key_signature_hint=key_signature_hint,
        )
        await log_step("transcribe", 50, f"Detected {len(transcription.segments)} notes")

        # Step 2: Convert to MusicXML
        await log_step("musicxml", 55, "Generating MusicXML...")
        xml_path = work_dir / "transcription.musicxml"
        await transcription_to_musicxml(
            transcription=transcription,
            output_path=str(xml_path),
            title=title,
            composer=composer,
            override_time=time_signature_hint,
        )

        # Step 3: Rebuild as trumpet score (apply range checks, healing, etc.)
        await log_step("rebuild", 70, "Rebuilding as B-flat Trumpet score...")
        final_xml_path = work_dir / f"{input_path.stem}_trumpet.musicxml"
        final_pdf_path = work_dir / f"{input_path.stem}_trumpet_restored.pdf"

        rebuild_trumpet_score(
            xml_paths=[xml_path],
            output_xml_path=final_xml_path,
            output_pdf_path=final_pdf_path,
            title=title or input_path.stem.replace("_", " ").title(),
            composer=composer,
            override_key=key_signature_hint,
            transpose_semitones=CONCERT_TO_TRUMPET + transpose_semitones,
        )

        # Read outputs
        pdf_bytes = final_pdf_path.read_bytes()
        xml_bytes = final_xml_path.read_bytes()

        await log_step("complete", 100, "Audio pipeline completed successfully")

        return {
            "pdf_bytes": pdf_bytes,
            "xml_bytes": xml_bytes,
            "page_count": 1,
            "engine": transcription.engine_used,
            "logs": logs,
        }

    except Exception as e:
        logger.exception("Audio pipeline failed", error=str(e))
        logs.append(f"[ERROR] {e}")
        raise