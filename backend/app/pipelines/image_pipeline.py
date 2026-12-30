"""Image processing pipeline - wraps the existing restore_trumpet_score logic."""

import logging
import tempfile
from pathlib import Path
from typing import Awaitable, Callable, List, Optional

from app.config import settings
from app.utils.logging import get_logger

logger = get_logger(__name__)

# Import the existing pipeline functions
# We'll adapt restore_trumpet_score.py to work as a library
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import restore_trumpet_score as rts


async def run_image_pipeline(
    input_path: Path,
    work_dir: Path,
    options: dict,
    progress_callback: Optional[Callable[[str, int, str], Awaitable[None]]] = None,
) -> dict:
    """
    Run the complete image restoration pipeline.

    Args:
        input_path: Path to input image/PDF
        work_dir: Working directory for intermediate files
        options: Processing options from job
        progress_callback: Async callback(step_name, progress_percent, log_message)

    Returns:
        Dict with pdf_bytes, xml_bytes, page_count, engine, logs
    """
    work_dir.mkdir(parents=True, exist_ok=True)

    # Extract options
    do_deskew = options.get("do_deskew", True)
    do_torn = options.get("do_torn", True)
    do_blurry = options.get("do_blurry", True)
    dpi = options.get("dpi", 400)
    min_width = options.get("min_width", 2400)
    engine_choice = options.get("engine_choice", "auto")
    override_key = options.get("override_key")
    override_time = options.get("override_time")
    transpose_semitones = options.get("transpose_semitones", 0)
    mark_cutoffs = options.get("mark_cutoffs", False)
    thorough = options.get("thorough", True)  # Default to thorough mode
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
        # Step 1: Load and normalize
        await log_step("load", 10, "Loading and normalizing resolution...")
        raw_pages = rts.load_input_pages(
            input_path=input_path,
            work_dir=work_dir,
            dpi=dpi,
            min_width=min_width,
            debug_dir=None,
        )
        await log_step("load", 15, f"Loaded {len(raw_pages)} page(s)")

        # Step 2: Preprocess each page and run OMR
        xml_pages: List[List[Path]] = []
        restored_previews = []
        omr_dir = work_dir / "omr_output"
        omr_dir.mkdir(exist_ok=True)

        # Resolve OMR engine
        omr_engine = rts.resolve_omr_engine(engine_choice, settings.AUDIVERIS_PATH)
        await log_step("omr", 20, f"Using OMR engine: {omr_engine}")

        for idx, raw_page in enumerate(raw_pages):
            page_progress = 20 + int(50 * idx / len(raw_pages))
            await log_step(f"page_{idx+1}", page_progress, f"Processing page {idx+1}/{len(raw_pages)}")

            # Preprocess
            clean_page = rts.preprocess_page(
                raw_img_path=raw_page,
                work_dir=work_dir,
                page_idx=idx,
                do_deskew=do_deskew,
                do_torn=do_torn,
                do_blurry=do_blurry,
                debug_dir=None,
            )
            restored_previews.append(clean_page.read_bytes())

            # OMR - now returns List[Path] (multiple readings per page)
            await log_step(f"omr_{idx+1}", page_progress + 5, f"Running OMR on page {idx+1}")
            readings = rts.read_page_with_omr(
                raw_img_path=raw_page,
                clean_page=clean_page,
                work_dir=work_dir,
                page_idx=idx,
                do_deskew=do_deskew,
                do_torn=do_torn,
                do_blurry=do_blurry,
                engine=omr_engine,
                audiveris_bin=settings.AUDIVERIS_PATH,
                thorough=thorough,
            )
            xml_pages.append(readings)

        # Step 3: Reconstruct score using score_builder
        await log_step("reconstruct", 75, "Reconstructing B-flat Trumpet score...")
        stem = input_path.stem
        final_xml_path = work_dir / f"{stem}_trumpet.musicxml"
        final_pdf_path = work_dir / f"{stem}_trumpet_restored.pdf"

        score_title = title.strip() if title else stem.replace("_", " ").title()

        rts.reconstruct_trumpet_score(
            xml_paths=xml_pages,
            output_xml_path=final_xml_path,
            title=score_title,
            composer=composer.strip() if composer and composer.strip() else None,
            override_key=override_key,
            override_time=override_time,
            transpose_semitones=transpose_semitones,
            mark_cutoffs=mark_cutoffs,
        )

        # Step 4: Engrave PDF
        await log_step("engrave", 90, "Engraving printable PDF with MuseScore...")
        musescore_bin = rts.find_musescore_executable(settings.MUSESCORE_PATH)
        rts.engrave_pdf(final_xml_path, final_pdf_path, musescore_bin)

        # Read outputs
        pdf_bytes = final_pdf_path.read_bytes()
        xml_bytes = final_xml_path.read_bytes()

        await log_step("complete", 100, "Pipeline completed successfully")

        return {
            "pdf_bytes": pdf_bytes,
            "xml_bytes": xml_bytes,
            "page_count": len(raw_pages),
            "engine": omr_engine,
            "restored_previews": restored_previews,
            "logs": logs,
        }

    except Exception as e:
        logger.exception("Pipeline failed", error=str(e))
        logs.append(f"[ERROR] {e}")
        raise