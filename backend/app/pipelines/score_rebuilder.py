"""Shared score reconstruction logic for both image and audio pipelines.

This wraps the score_builder.py module which handles OMR MusicXML reconstruction
with support for multiple OMR readings per page, vote-based fusion, and
trumpet-specific range validation.
"""

import logging
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

# Add parent directory to path for restore_trumpet_score import
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import score_builder as sb
import restore_trumpet_score as rts

from app.config import settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


def rebuild_trumpet_score(
    xml_paths: List[Path],
    output_xml_path: Path,
    output_pdf_path: Path,
    title: str,
    composer: Optional[str] = None,
    override_key: Optional[str] = None,
    override_time: Optional[str] = None,
    transpose_semitones: int = 0,
    mark_cutoffs: bool = False,
) -> None:
    """
    Rebuild a clean B-flat trumpet score from MusicXML files.

    Each element of xml_paths can be either a single Path (one reading) or
    a list of Paths (multiple OMR readings of the same page, which will be
    merged by voting bar by bar).
    """
    logger.info("Reconstructing B-flat Trumpet score...")

    score_builder.build_score(
        xml_paths=xml_paths,
        output_xml_path=output_xml_path,
        title=title,
        composer=composer,
        override_key=override_key,
        override_time=override_time,
        transpose_semitones=transpose_semitones,
        mark_cutoffs=mark_cutoffs,
    )
    logger.info(f"Saved clean MusicXML score to: {output_xml_path}")

    # Engrave PDF with MuseScore
    logger.info("Engraving final printable PDF with MuseScore...")
    musescore_bin = rts.find_musescore_executable(settings.MUSESCORE_PATH)
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [musescore_bin, str(output_xml_path), "-o", str(output_pdf_path)]
    subprocess.run(cmd, check=True)
    if not output_pdf_path.exists():
        raise RuntimeError(f"MuseScore finished without creating output PDF: {output_pdf_path}")


def _parse_key_signature(key_str: str) -> str:
    """Parses key signature string for compatibility."""
    return key_str or "C"