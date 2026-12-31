"""
The real API for browser tests, with its own database and storage.

Reading a page takes minutes, so a stand-in returns a fixed score.
Set E2E_REAL_SCAN=1 to run the real thing.
"""

import asyncio
import os
import sys
import tempfile
from pathlib import Path

PORT = int(sys.argv[1])
work = Path(tempfile.mkdtemp(prefix="score_e2e_"))
os.environ.update(
    SECRET_KEY="browser-test-secret-key-of-32-characters",
    DATABASE_URL=f"sqlite+aiosqlite:///{(work / 'e2e.db').as_posix()}",
    LOCAL_STORAGE_PATH=str(work / "storage"),
    JOB_RUNNER="inline",
    ENVIRONMENT="development",
    DEBUG="true",  # lets the session cookie work over plain http
    RATELIMIT_STORAGE_URI="memory://",
)
sys.path.insert(0, str(Path(__file__).parents[2] / "backend"))

import uvicorn

from app.api.v1 import jobs
from app.pipelines import CannotRead
from app.workers import runner

SCORE = (Path(__file__).parents[2] / "backend/tests/data/saved_trumpet_part.musicxml").read_bytes()


def staff_pdf(pages: int) -> bytes:
    """A small PDF with staves on it."""
    staves = "\n".join(
        f"60 {top - 7 * line} m 535 {top - 7 * line} l S" for top in range(740, 100, -90) for line in range(5)
    ).encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[%s]/Count %d>>" % (b" ".join(b"4 0 R" for _ in range(pages)), pages),
        b"<</Length %d>>stream\n%s\nendstream" % (len(staves), staves),
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 3 0 R/Resources<<>>>>",
    ]
    pdf, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj%s\nendobj\n" % (number, body)
    start = len(pdf)
    pdf += b"xref\n0 5\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return pdf + b"trailer<</Size 5/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % start


async def stand_in(input_path, work_dir, options, progress_callback):
    if options.get("title") == "Unreadable":
        raise CannotRead("No staves were found on this page.")
    for step, progress, message in [
        ("load", 15, "Loaded 1 page(s)"),
        ("omr_1", 30, "Running OMR on page 1"),
        ("reconstruct", 75, "Putting the score together"),
        ("engrave", 90, "Engraving printable PDF with MuseScore..."),
    ]:
        await progress_callback(step, progress, f"[{step}] {message}")
        await asyncio.sleep(5 if options.get("title") == "Slow" else 0.7)
    return {"pdf_bytes": staff_pdf(1), "xml_bytes": SCORE, "page_count": 1, "engine": "stand-in"}


if not os.environ.get("E2E_REAL_SCAN"):
    runner.load_pipeline = lambda job_type: stand_in
    jobs.engrave = lambda xml: staff_pdf(2 if b"Alto saxophone" in xml else 1)

uvicorn.run("app.main:app", host="127.0.0.1", port=PORT, log_level="warning")
