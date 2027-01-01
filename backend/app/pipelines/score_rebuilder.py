"""Puts a score together from its readings, and writes it out for any instrument."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

from instruments import INSTRUMENTS, arrange, out_of_range
from score_builder import NOTICES, build_score, join_rests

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

    def __init__(self, saved: bytes, instrument_id: str, composer: str | None = None):
        self.score = ET.fromstring(saved)
        self.instrument_id = instrument_id
        # Scores saved by earlier versions are B-flat trumpet parts, and so are their PDFs.
        is_same_part = instrument_id == "concert" and self.score.find("part/measure/attributes/transpose") is None
        arrange(self.score, instrument_id)
        changes = [join_rests(self.score), self._set_composer(composer)]
        self.is_saved_as_is = is_same_part and not any(changes)

    def _set_composer(self, name: str | None) -> bool:
        """Puts the name as it is now in the score, and tells whether it was different."""
        name = (name or "").strip()
        identification = self.score.find("identification")
        if identification is None:
            identification = ET.Element("identification")
            before = [e for e in self.score if e.tag in ("work", "movement-number", "movement-title")]
            self.score.insert(len(before), identification)
        old = identification.find("creator[@type='composer']")
        if name == ((old.text or "") if old is not None else ""):
            return False
        if old is not None:
            identification.remove(old)
        if name:
            creator = ET.Element("creator", type="composer")
            creator.text = name
            identification.insert(0, creator)
        return True

    def xml(self) -> bytes:
        return ET.tostring(self.score, encoding="UTF-8", xml_declaration=True)

    def out_of_range(self) -> list:
        return out_of_range(self.score, self.instrument_id)

    def to_check(self) -> list:
        """What the reader was unsure about. Older scores did not keep this."""
        kept = self.score.findtext(f"identification/miscellaneous/miscellaneous-field[@name='{NOTICES}']")
        return json.loads(kept) if kept else []
