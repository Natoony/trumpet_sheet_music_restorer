"""Puts a score together from its readings, and writes it out for any instrument."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

from instruments import INSTRUMENTS, arrange, out_of_range
from score_builder import NOTICES, build_score

from app.config import settings


def engrave(xml: bytes) -> bytes:
    """Turns MusicXML into a PDF with MuseScore."""
    import restore_score as rts  # loads OpenCV, which the API only needs here

    musescore = rts.find_musescore_executable(settings.MUSESCORE_PATH)
    with TemporaryDirectory(prefix="engrave_") as folder:
        source = Path(folder) / "score.musicxml"
        source.write_bytes(xml)
        return rts.engrave_pdf(source, source.with_suffix(".pdf"), musescore).read_bytes()


def rebuild_score(work_dir: Path, **options) -> bytes:
    """Merges the readings of every page and returns the score at concert pitch, as MusicXML."""
    return build_score(output_xml_path=work_dir / "score.musicxml", **options).read_bytes()


class Part:
    """A saved score, written out for one instrument."""

    def __init__(self, saved: bytes, instrument_id: str):
        self.score = ET.fromstring(saved)
        self.instrument_id = instrument_id
        # Scores saved by earlier versions are B-flat trumpet parts, and so are their PDFs.
        self.is_saved_as_is = (
            instrument_id == "concert" and self.score.find("part/measure/attributes/transpose") is None
        )
        arrange(self.score, instrument_id)

    def xml(self) -> bytes:
        return ET.tostring(self.score, encoding="UTF-8", xml_declaration=True)

    def out_of_range(self) -> list:
        return out_of_range(self.score, self.instrument_id)

    def to_check(self) -> list:
        """What the reader was unsure about. Older scores did not keep this."""
        kept = self.score.findtext(f"identification/miscellaneous/miscellaneous-field[@name='{NOTICES}']")
        return json.loads(kept) if kept else []
