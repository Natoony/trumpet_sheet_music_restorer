#!/usr/bin/env python3
"""
Streamlit UI for restore_score.py

Run locally with:
    python app.py
"""

import html
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional

if __name__ != "__main__":
    # The backend package is also called "app". Importing this file by mistake must not start a server.
    raise ImportError("This is the Streamlit app. Put backend/ before the project folder on sys.path.")

if sys.version_info < (3, 11):
    raise SystemExit(
        f"This app needs Python 3.11 or newer. You are using {sys.version.split()[0]}. "
        "Install a newer Python from https://www.python.org/downloads/ and run the app again."
    )

try:
    import streamlit as st
except ImportError:
    print("Streamlit is missing. Installing it with pip...")
    subprocess.run([sys.executable, "-m", "pip", "install", "streamlit"], check=True)
    import streamlit as st


def _in_streamlit() -> bool:
    """True when this code runs inside a Streamlit server, not as a plain script."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        return get_script_run_ctx() is not None
    except Exception:
        return False


if not _in_streamlit():
    # Started as `python app.py`: hand over to Streamlit, which opens the app in the browser.
    print("Starting Streamlit. The app opens in your browser. Press Ctrl+C to stop.", flush=True)
    raise SystemExit(
        subprocess.call([sys.executable, "-m", "streamlit", "run", str(Path(__file__).resolve())])
    )

try:
    # restore_score installs its own missing packages (opencv-python,
    # pymupdf, numpy) with pip before it imports them.
    import restore_score as rts
    from instruments import INSTRUMENTS, arrange
    from score_builder import build_score
except ImportError as exc:
    st.set_page_config(page_title="Sheet Music Restorer", layout="centered")
    st.error(
        "Could not import `restore_score.py`. Make sure `app.py` is in the "
        "same folder as `restore_score.py`, and that pip could install "
        "the missing packages (see the terminal for the pip error)."
    )
    st.exception(exc)
    st.stop()
except SystemExit as exc:
    st.set_page_config(page_title="Sheet Music Restorer", layout="centered")
    st.error(str(exc))
    st.stop()


SUPPORTED_EXTENSIONS = ["pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp"]
IMAGE_PREVIEW_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}

KEY_OPTIONS = [
    "Auto-detect",
    "C", "G", "D", "A", "E", "B", "F#",
    "F", "Bb", "Eb", "Ab", "Db", "Gb",
    "Am", "Em", "Bm", "F#m", "C#m",
    "Dm", "Gm", "Cm", "Fm", "Bbm",
]

TIME_OPTIONS = [
    "Auto-detect",
    "4/4", "3/4", "2/4", "6/8", "2/2", "3/8", "12/8", "5/4", "7/8",
]

PAGE_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=Karla:wght@400;500;600;700&display=swap');

:root {
  --paper: #F6F3EC;
  --paper-2: #FFFDF8;
  --ink: #1B2A24;
  --ink-soft: #4E5D55;
  --line: #D8D3C5;
  --brass: #9A6418;
  --brass-deep: #7C4E0F;
  --sage: #E4ECE3;
}

html, body, .stApp, [class*="st-"] {
  font-family: 'Karla', 'Segoe UI', sans-serif;
}
.stApp {
  background: var(--paper);
  color: var(--ink);
}
[data-testid="stHeader"] {
  background: transparent;
}
[data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu, footer {
  display: none;
}
.block-container {
  max-width: 1060px;
  padding-top: 1.75rem;
  padding-bottom: 4rem;
}

/* Hero */
.hero {
  display: flex;
  gap: 1.25rem;
  align-items: center;
  padding-bottom: 1.3rem;
  border-bottom: 1px solid var(--line);
}
.hero-mark svg {
  width: 68px;
  height: 68px;
  display: block;
  flex: 0 0 auto;
}
.hero h1 {
  font-family: 'Fraunces', Georgia, serif;
  font-weight: 600;
  font-size: clamp(2rem, 4vw, 2.85rem);
  line-height: 1.05;
  letter-spacing: -0.015em;
  color: var(--ink);
  margin: 0 0 0.5rem 0;
  padding: 0;
}
.hero-sub {
  color: var(--ink-soft);
  font-size: 1.02rem;
  line-height: 1.55;
  margin: 0;
  max-width: 64ch;
}

/* Steps */
.steps {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  margin: 1.4rem 0 1.6rem;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--paper-2);
  overflow: hidden;
}
.step {
  display: flex;
  gap: 0.8rem;
  align-items: flex-start;
  padding: 0.95rem 1.1rem;
}
.step + .step {
  border-left: 1px solid var(--line);
}
.step-num {
  font-family: 'Fraunces', Georgia, serif;
  font-size: 1.4rem;
  font-weight: 600;
  color: var(--brass);
  line-height: 1;
}
.step strong {
  display: block;
  font-size: 0.95rem;
  font-weight: 700;
  margin-bottom: 0.1rem;
}
.step-text {
  display: block;
  color: var(--ink-soft);
  font-size: 0.86rem;
  line-height: 1.4;
}

/* Five-line staff rule */
.staff-rule {
  height: 22px;
  margin: 1.9rem 0 1.2rem;
  background: repeating-linear-gradient(
    to bottom,
    var(--line) 0,
    var(--line) 1px,
    transparent 1px,
    transparent 5.25px
  );
}

.section-title {
  font-family: 'Fraunces', Georgia, serif;
  font-size: 1.6rem;
  font-weight: 600;
  margin: 0 0 0.4rem 0;
  color: var(--ink);
}
.sub-head {
  font-family: 'Fraunces', Georgia, serif;
  font-size: 1.15rem;
  font-weight: 600;
  margin: 1.4rem 0 0.5rem 0;
  color: var(--ink);
}

/* Uploader */
[data-testid="stFileUploaderDropzone"] {
  background: var(--paper-2);
  border: 1.5px dashed #B5AE99;
  border-radius: 14px;
  padding: 1.3rem 1.4rem;
  transition: border-color 0.15s ease, background 0.15s ease;
}
[data-testid="stFileUploaderDropzone"]:hover {
  border-color: var(--brass);
  background: #FFFBF1;
}
[data-testid="stFileUploaderDropzone"] button {
  border-radius: 9px;
  font-weight: 600;
}

/* Labels and captions */
label p {
  font-weight: 600;
  font-size: 0.88rem;
  color: var(--ink);
}
[data-testid="stCaptionContainer"] p {
  color: var(--ink-soft);
  font-size: 0.83rem;
}

/* Inputs */
div[data-baseweb="input"],
div[data-baseweb="select"] > div {
  border-radius: 9px;
  border-color: var(--line);
  background: var(--paper-2);
}

/* Buttons */
.stButton > button, .stDownloadButton > button {
  font-family: 'Karla', sans-serif;
  font-weight: 700;
  border-radius: 10px;
  padding: 0.6rem 1.05rem;
  transition: background 0.15s ease, border-color 0.15s ease;
}
button[data-testid="stBaseButton-primary"],
.stButton > button[kind="primary"],
.stDownloadButton > button[kind="primary"] {
  background: var(--brass);
  border: 1px solid var(--brass);
  color: #FFFDF8;
}
button[data-testid="stBaseButton-primary"]:hover,
.stButton > button[kind="primary"]:hover,
.stDownloadButton > button[kind="primary"]:hover {
  background: var(--brass-deep);
  border-color: var(--brass-deep);
  color: #FFFDF8;
}
button[data-testid="stBaseButton-secondary"],
.stButton > button[kind="secondary"],
.stDownloadButton > button[kind="secondary"] {
  background: var(--paper-2);
  border: 1px solid var(--line);
  color: var(--ink);
}
button[data-testid="stBaseButton-secondary"]:hover,
.stButton > button[kind="secondary"]:hover,
.stDownloadButton > button[kind="secondary"]:hover {
  border-color: var(--brass);
  color: var(--brass-deep);
}
.stButton > button:focus-visible,
.stDownloadButton > button:focus-visible {
  outline: 2px solid var(--brass);
  outline-offset: 2px;
}

/* Empty state */
.empty-state {
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 1.1rem 1.35rem;
  background: rgba(255, 253, 248, 0.6);
  margin-top: 1rem;
}
.empty-state h3 {
  font-family: 'Fraunces', Georgia, serif;
  font-size: 1.12rem;
  font-weight: 600;
  margin: 0 0 0.45rem 0;
}
.empty-state ul {
  margin: 0;
  padding-left: 1.1rem;
  color: var(--ink-soft);
  font-size: 0.9rem;
  line-height: 1.6;
}

/* File card */
.file-card {
  background: var(--paper-2);
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 1rem 1.15rem;
  margin-bottom: 0.9rem;
}
.file-kind {
  font-size: 0.8rem;
  font-weight: 700;
  color: var(--brass);
  margin-bottom: 0.15rem;
}
.file-name {
  font-family: 'Fraunces', Georgia, serif;
  font-size: 1.25rem;
  font-weight: 600;
  word-break: break-word;
  line-height: 1.25;
}
.file-size {
  color: var(--ink-soft);
  font-size: 0.85rem;
  margin-top: 0.2rem;
}

/* Settings summary */
.summary {
  border-top: 1px solid var(--line);
  margin-top: 1rem;
  padding-top: 0.75rem;
  font-size: 0.86rem;
  color: var(--ink-soft);
  line-height: 1.65;
}
.summary b {
  color: var(--ink);
  font-weight: 600;
}

.pdf-note {
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--paper-2);
  padding: 1.4rem 1.25rem;
  color: var(--ink-soft);
  font-size: 0.92rem;
  line-height: 1.5;
}

/* Images */
[data-testid="stImage"] img {
  border-radius: 10px;
  border: 1px solid var(--line);
  box-shadow: 0 8px 22px rgba(27, 42, 36, 0.08);
  background: #fff;
}

/* Chips */
.chips {
  display: flex;
  gap: 0.45rem;
  flex-wrap: wrap;
  margin: 0.15rem 0 1.1rem;
}
.chip {
  font-size: 0.8rem;
  font-weight: 600;
  padding: 0.26rem 0.7rem;
  border-radius: 999px;
  background: var(--sage);
  color: #24382E;
  border: 1px solid #C9D8CB;
}
.chip.warn {
  background: #F6E7CB;
  border-color: #E4C994;
  color: #6B4512;
}

/* Warning panel */
.warn-panel {
  background: #FBF1DC;
  border: 1px solid #E6CD9A;
  border-left: 4px solid var(--brass);
  border-radius: 10px;
  padding: 0.85rem 1.1rem;
  margin: 0.5rem 0 1.1rem;
}
.warn-panel strong {
  display: block;
  margin-bottom: 0.3rem;
  color: var(--ink);
}
.warn-panel ul {
  margin: 0;
  padding-left: 1.1rem;
}
.warn-panel li {
  color: #5B410F;
  font-size: 0.88rem;
  line-height: 1.5;
  margin-bottom: 0.15rem;
}

/* Tabs and expanders */
.stTabs [data-baseweb="tab-list"] {
  gap: 0.35rem;
  border-bottom: 1px solid var(--line);
}
.stTabs [data-baseweb="tab"] {
  font-weight: 600;
  color: var(--ink-soft);
}
[data-testid="stExpander"] details,
[data-testid="stExpander"] > div {
  border-radius: 12px;
  border-color: var(--line);
}

/* Sidebar */
[data-testid="stSidebar"] {
  background: #EDE8DB;
  border-right: 1px solid var(--line);
}
[data-testid="stSidebar"] > div:first-child {
  padding-top: 1.2rem;
}
.side-brand {
  font-family: 'Fraunces', Georgia, serif;
  font-size: 1.45rem;
  font-weight: 600;
  color: var(--ink);
  margin-bottom: 0.2rem;
}
.side-head {
  font-family: 'Fraunces', Georgia, serif;
  font-size: 1.05rem;
  font-weight: 600;
  color: var(--ink);
  margin: 1.2rem 0 0.35rem;
  padding-bottom: 0.35rem;
  border-bottom: 1px solid rgba(27, 42, 36, 0.16);
}
[data-testid="stSidebar"] .stCheckbox, [data-testid="stSidebar"] .stSelectbox,
[data-testid="stSidebar"] .stTextInput, [data-testid="stSidebar"] .stNumberInput {
  margin-bottom: -0.35rem;
}

@media (max-width: 760px) {
  .hero {
    flex-direction: column;
    align-items: flex-start;
  }
  .steps {
    grid-template-columns: 1fr;
  }
  .step + .step {
    border-left: 0;
    border-top: 1px solid var(--line);
  }
}
</style>
"""


def detect_musescore_path() -> str:
    """Finds MuseScore using fixed Windows paths (works even if restore_score.py isn't patched)."""
    candidates = [
        r"C:\Program Files\MuseScore 4\bin\MuseScore4.exe",
        r"C:\Program Files\MuseScore Studio 4\bin\MuseScore4.exe",
        r"C:\Program Files\MuseScore 3\bin\MuseScore3.exe",
        r"C:\Program Files (x86)\MuseScore 3\bin\MuseScore3.exe",
        "/Applications/MuseScore 4.app/Contents/MacOS/mscore",
        "/Applications/MuseScore 3.app/Contents/MacOS/mscore",
        "mscore",
        "mscore4",
        "musescore",
        "MuseScore4",
    ]
    local_app_data_env = os.environ.get("LOCALAPPDATA")
    if local_app_data_env:
        local_app_data = Path(local_app_data_env)
        candidates.insert(
            4,
            str(local_app_data / "Programs" / "MuseScore 4" / "bin" / "MuseScore4.exe"),
        )
    for cand in candidates:
        found = shutil.which(cand)
        if found:
            return found
        if Path(cand).exists():
            return cand
    return ""


class UILogHandler(logging.Handler):
    """Collects log messages from restore_score so they can be shown in the UI."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: List[str] = []
        self.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


def run_restoration_pipeline(
    file_bytes: bytes,
    original_filename: str,
    do_deskew: bool,
    do_torn: bool,
    do_blurry: bool,
    dpi: int,
    min_width: int,
    engine_choice: str,
    audiveris_bin: str,
    musescore_input: str,
    title: str,
    composer: Optional[str],
    override_key: Optional[str],
    override_time: Optional[str],
    written_for: str,
    show_for: str,
    mark_cutoffs: bool,
    thorough: bool,
    status_container,
) -> dict:
    """Runs the full pipeline inside a temp directory and returns output bytes."""
    log_handler = UILogHandler()
    rts.logger.addHandler(log_handler)

    try:
        omr_engine = rts.resolve_omr_engine(engine_choice, audiveris_bin.strip() or "audiveris")

        with tempfile.TemporaryDirectory(prefix="sheet_music_") as tmp:
            tmp_dir = Path(tmp)
            input_path = tmp_dir / original_filename
            input_path.write_bytes(file_bytes)

            work_dir = tmp_dir / "work"
            work_dir.mkdir()

            status_container.write("Loading and normalizing resolution...")
            raw_pages = rts.load_input_pages(
                input_path=input_path,
                work_dir=work_dir,
                dpi=dpi,
                min_width=min_width,
                debug_dir=None,
            )

            xml_pages: List[List[Path]] = []
            restored_previews: List[bytes] = []

            for idx, raw_page in enumerate(raw_pages):
                status_container.write(f"Restoring page {idx + 1} of {len(raw_pages)}...")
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

                status_container.write(
                    f"Running OMR ({omr_engine}) on page {idx + 1} of {len(raw_pages)}..."
                )
                try:
                    readings = rts.read_page_with_omr(
                        raw_img_path=raw_page,
                        clean_page=clean_page,
                        work_dir=work_dir,
                        page_idx=idx,
                        do_deskew=do_deskew,
                        do_torn=do_torn,
                        do_blurry=do_blurry,
                        engine=omr_engine,
                        audiveris_bin=audiveris_bin.strip() or "audiveris",
                        thorough=thorough,
                    )
                except rts.CannotRead:
                    readings = []  # build_score tells the player which page is missing
                xml_pages.append(readings)

            status_container.write("Putting the score together...")
            stem = Path(original_filename).stem
            final_xml_path = tmp_dir / f"{stem}_{show_for}.musicxml"
            final_pdf_path = tmp_dir / f"{stem}_{show_for}.pdf"

            score_title = title.strip() or stem.replace("_", " ").title()
            build_score(
                xml_paths=xml_pages,
                output_xml_path=final_xml_path,
                title=score_title,
                composer=composer.strip() if composer and composer.strip() else None,
                override_key=override_key,
                override_time=override_time,
                written_for=written_for,
                mark_cutoffs=mark_cutoffs,
            )
            score = ET.parse(final_xml_path)
            arrange(score.getroot(), show_for)
            score.write(final_xml_path, encoding="UTF-8", xml_declaration=True)

            status_container.write("Engraving printable PDF with MuseScore...")
            pdf_bytes = None
            try:
                musescore_bin = rts.find_musescore_executable(musescore_input.strip() or None)
                rts.engrave_pdf(final_xml_path, final_pdf_path, musescore_bin)
                pdf_bytes = final_pdf_path.read_bytes()
            except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
                # Keep the minutes of OMR work: the MusicXML is still usable.
                rts.logger.warning(f"PDF not created: {exc}")

            return {
                "pdf_bytes": pdf_bytes,
                "pdf_name": final_pdf_path.name,
                "xml_bytes": final_xml_path.read_bytes(),
                "xml_name": final_xml_path.name,
                "restored_previews": restored_previews,
                "logs": log_handler.lines,
                "page_count": len(raw_pages),
                "engine": omr_engine,
            }
    finally:
        rts.logger.removeHandler(log_handler)


# ---------------------------------------------------------------------------
# UI building blocks
# ---------------------------------------------------------------------------

HERO_SVG = """
<svg viewBox="0 0 64 64" role="img" aria-label="Music staff and note" xmlns="http://www.w3.org/2000/svg">
  <rect width="64" height="64" rx="15" fill="#1B2A24"/>
  <g stroke="#F6F3EC" stroke-opacity="0.38" stroke-width="1.2">
    <line x1="10" y1="20" x2="54" y2="20"/>
    <line x1="10" y1="26" x2="54" y2="26"/>
    <line x1="10" y1="32" x2="54" y2="32"/>
    <line x1="10" y1="38" x2="54" y2="38"/>
    <line x1="10" y1="44" x2="54" y2="44"/>
  </g>
  <ellipse cx="24" cy="36" rx="6.5" ry="4.6" transform="rotate(-20 24 36)" fill="#D9A441"/>
  <path d="M30.2 34.2 V16.5 c4.6 1.4 8.4 4.6 9.6 9.4 c-2.2-2.4-5-3.6-8-3.8"
        fill="none" stroke="#D9A441" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""


def render_header() -> None:
    st.markdown(
        f"""
        <div class="hero">
          <div class="hero-mark">{HERO_SVG}</div>
          <div>
            <h1>Sheet Music Restorer</h1>
            <p class="hero-sub">
              Turn a torn, tilted, or blurry scan into a clean part for any instrument.
              Upload an image or PDF. The app cleans the page, reads the notes with OMR,
              and builds a printable PDF you can download.
            </p>
          </div>
        </div>
        <div class="steps">
          <div class="step">
            <span class="step-num">1</span>
            <div><strong>Upload the scan</strong><span class="step-text">A photo, a scan, or a multi-page PDF.</span></div>
          </div>
          <div class="step">
            <span class="step-num">2</span>
            <div><strong>Restore and read</strong><span class="step-text">Clean the image, then run OMR on each page.</span></div>
          </div>
          <div class="step">
            <span class="step-num">3</span>
            <div><strong>Download the part</strong><span class="step-text">Get the PDF to print and the MusicXML to edit.</span></div>
          </div>
        </div>
        <div class="staff-rule" aria-hidden="true"></div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar() -> dict:
    with st.sidebar:
        st.markdown('<div class="side-brand">Restoration settings</div>', unsafe_allow_html=True)

        st.markdown('<div class="side-head">Clean-up</div>', unsafe_allow_html=True)
        do_deskew = st.checkbox("Straighten tilted pages", value=True)
        do_torn = st.checkbox("Mask torn edges and dark borders", value=True)
        do_blurry = st.checkbox("Remove shadows, sharpen blur", value=True)

        st.markdown('<div class="side-head">Score details</div>', unsafe_allow_html=True)
        title = st.text_input("Title (optional)", placeholder="Defaults to filename")
        composer = st.text_input("Composer (optional)")
        key_choice = st.selectbox("Key signature", KEY_OPTIONS, index=0)
        time_choice = st.selectbox(
            "Time signature", TIME_OPTIONS, index=0,
            help="oemer cannot read time signatures. Set it here for the best result.",
        )
        name_of = lambda choice: INSTRUMENTS[choice]["name"]
        written_for = st.selectbox(
            "Written for", list(INSTRUMENTS), format_func=name_of,
            help="The instrument this page was written for. The scan cannot show it.",
        )
        show_for = st.selectbox("Show for", list(INSTRUMENTS), format_func=name_of)
        mark_cutoffs = st.checkbox("Label padded cutoff bars with [cutoff]", value=False)

        thorough = st.checkbox(
            "Thorough mode (more accurate, about twice as slow)",
            value=True,
            help="Reads each page from two differently cleaned images and votes bar by bar.",
        )

        with st.expander("Advanced / tool paths"):
            engine_choice = st.selectbox("OMR engine", ["auto", "oemer", "audiveris"], index=0)
            dpi = st.slider("PDF rasterization DPI", min_value=200, max_value=600, value=400, step=50)
            min_width = st.number_input(
                "Minimum image width (px)",
                min_value=1200,
                max_value=4800,
                value=2400,
                step=200,
            )
            musescore_path = st.text_input("MuseScore executable path", value=detect_musescore_path())
            audiveris_path = st.text_input("Audiveris executable path", value="audiveris")

    return {
        "do_deskew": do_deskew,
        "do_torn": do_torn,
        "do_blurry": do_blurry,
        "title": title,
        "composer": composer,
        "key_choice": key_choice,
        "time_choice": time_choice,
        "written_for": written_for,
        "show_for": show_for,
        "mark_cutoffs": mark_cutoffs,
        "thorough": thorough,
        "engine_choice": engine_choice,
        "dpi": int(dpi),
        "min_width": int(min_width),
        "musescore_path": musescore_path,
        "audiveris_path": audiveris_path,
    }


def render_uploaded_panel(file_name: str, file_bytes: bytes, suffix: str, opts: dict, scan_clicked_ref: dict) -> None:
    col_info, col_preview = st.columns([1.05, 1], gap="large")

    with col_info:
        size_kb = len(file_bytes) / 1024
        kind = "PDF file" if suffix == ".pdf" else "Image file"
        st.markdown(
            f"""
            <div class="file-card">
              <div class="file-kind">{kind}</div>
              <div class="file-name">{html.escape(file_name)}</div>
              <div class="file-size">{size_kb:.1f} KB</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        scan_clicked_ref["clicked"] = st.button(
            "Scan and Restore Score", type="primary", width="stretch"
        )
        st.caption(
            "oemer needs a few minutes per page, longer in thorough mode. "
            "Progress shows below and in your terminal."
        )

        cleanups = []
        if opts["do_deskew"]:
            cleanups.append("straighten")
        if opts["do_torn"]:
            cleanups.append("torn edges")
        if opts["do_blurry"]:
            cleanups.append("blur and shadows")
        clean_text = ", ".join(cleanups) if cleanups else "none"
        key_text = opts["key_choice"]
        time_text = opts["time_choice"]
        st.markdown(
            f"""
            <div class="summary">
              <b>Clean-up:</b> {clean_text}<br>
              <b>Key:</b> {key_text} &nbsp; <b>Time:</b> {time_text}<br>
              <b>Written for:</b> {INSTRUMENTS[opts["written_for"]]["name"]} &nbsp;
              <b>Show for:</b> {INSTRUMENTS[opts["show_for"]]["name"]}<br>
              <b>Cutoff labels:</b> {"on" if opts["mark_cutoffs"] else "off"}
              <b>Thorough mode:</b> {"on" if opts.get("thorough", False) else "off"}
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_preview:
        if suffix in IMAGE_PREVIEW_EXTENSIONS:
            st.image(file_bytes, caption="Your scan", width="stretch")
        else:
            st.markdown(
                '<div class="pdf-note">PDF uploaded. The cleaned page images and the '
                'restored score appear here after you scan.</div>',
                unsafe_allow_html=True,
            )


def start_new_scan() -> None:
    st.session_state.pop("scan_result", None)
    st.session_state.pop("last_upload_id", None)
    st.session_state["upload_gen"] = st.session_state.get("upload_gen", 0) + 1
    st.rerun()


def render_result(result: dict, original_bytes: bytes, suffix: str) -> None:
    st.markdown('<div class="staff-rule" aria-hidden="true"></div>', unsafe_allow_html=True)

    warnings = [
        line.replace("[WARNING]", "").strip()
        for line in result["logs"]
        if "[WARNING]" in line
    ]

    head_left, head_right = st.columns([3, 1], vertical_alignment="center")
    with head_left:
        chips = (
            f'<span class="chip">{result["page_count"]} page(s)</span>'
            f'<span class="chip">OMR: {html.escape(result["engine"])}</span>'
        )
        if warnings:
            chips += f'<span class="chip warn">{len(warnings)} warning(s)</span>'
        st.markdown(
            f'<div class="section-title">Restored part ready</div><div class="chips">{chips}</div>',
            unsafe_allow_html=True,
        )
    with head_right:
        if st.button("Start a new scan", type="secondary", width="stretch"):
            start_new_scan()

    dl_col1, dl_col2 = st.columns(2)
    with dl_col1:
        if result["pdf_bytes"]:
            st.download_button(
                label="Download PDF",
                data=result["pdf_bytes"],
                file_name=result["pdf_name"],
                mime="application/pdf",
                type="primary",
                width="stretch",
            )
            st.caption("Ready to print.")
        else:
            st.error("No PDF was made. Download the MusicXML, or check the MuseScore path.")
    with dl_col2:
        st.download_button(
            label="Download MusicXML",
            data=result["xml_bytes"],
            file_name=result["xml_name"],
            mime="application/vnd.recordare.musicxml+xml",
            type="secondary",
            width="stretch",
        )
        st.caption("Open and edit in MuseScore.")

    if warnings:
        items = "".join(f"<li>{html.escape(w)}</li>" for w in warnings)
        st.markdown(
            f'<div class="warn-panel"><strong>Check these before you print</strong><ul>{items}</ul></div>',
            unsafe_allow_html=True,
        )

    if original_bytes and suffix in IMAGE_PREVIEW_EXTENSIONS and result["restored_previews"]:
        st.markdown('<div class="sub-head">Before and after</div>', unsafe_allow_html=True)
        before_col, after_col = st.columns(2)
        with before_col:
            st.image(original_bytes, caption="Original upload", width="stretch")
        with after_col:
            st.image(
                result["restored_previews"][0],
                caption="Cleaned page sent to OMR",
                width="stretch",
            )

    tab_pages, tab_log = st.tabs(["Cleaned pages", "Processing log"])
    with tab_pages:
        previews = result["restored_previews"]
        if previews:
            for idx, img_bytes in enumerate(previews, start=1):
                st.image(img_bytes, caption=f"Cleaned page {idx}", width="stretch")
        else:
            st.write("No cleaned page previews are available.")
    with tab_log:
        st.code("\n".join(result["logs"]) or "No log messages.")


def main() -> None:
    st.set_page_config(page_title="Sheet Music Restorer", layout="wide")
    st.markdown(PAGE_CSS, unsafe_allow_html=True)

    opts = render_sidebar()
    render_header()

    gen = st.session_state.get("upload_gen", 0)
    source = st.segmented_control(
        "Add your score",
        ["Upload a file", "Take a photo"],
        default="Upload a file",
        key=f"source_{gen}",
    )
    if source is None:
        source = "Upload a file"

    file_name = None
    file_bytes = b""
    if source == "Take a photo":
        captured = st.camera_input(
            "Take a photo of the sheet music",
            key=f"camera_{gen}",
            help="Hold the page flat, fill the frame, and keep all four corners visible.",
        )
        if captured is not None:
            file_bytes = captured.getvalue()
            file_name = "camera_photo.jpg"
    else:
        uploaded_file = st.file_uploader(
            "Sheet music scan (image or PDF)",
            type=SUPPORTED_EXTENSIONS,
            key=f"upload_{gen}",
        )
        if uploaded_file is not None:
            file_bytes = uploaded_file.getvalue()
            file_name = uploaded_file.name

    if file_name is None:
        st.session_state.pop("scan_result", None)
        st.session_state.pop("last_upload_id", None)
        if source == "Take a photo":
            st.markdown(
                """
                <div class="empty-state">
                  <h3>No photo yet</h3>
                  <ul>
                    <li>Allow the browser to use your camera when it asks.</li>
                    <li>Lay the page flat with all four corners in the frame.</li>
                    <li>Take the photo below, then press Scan and Restore Score.</li>
                  </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                """
                <div class="empty-state">
                  <h3>No scan yet</h3>
                  <ul>
                    <li>Use a flat page with all four corners in the frame.</li>
                    <li>Photos around 1200 px wide or more work best.</li>
                    <li>PDFs with several pages are supported; the app cleans each page.</li>
                    <li>If the key or time signature is torn off, set it in the sidebar.</li>
                  </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
        return

    upload_id = f"{file_name}:{len(file_bytes)}"
    if st.session_state.get("last_upload_id") != upload_id:
        st.session_state["last_upload_id"] = upload_id
        st.session_state.pop("scan_result", None)

    suffix = Path(file_name).suffix.lower()
    st.session_state["original_bytes"] = file_bytes
    st.session_state["original_suffix"] = suffix

    scan_ref = {"clicked": False}
    render_uploaded_panel(file_name, file_bytes, suffix, opts, scan_ref)

    if scan_ref["clicked"]:
        override_key = None if opts["key_choice"] == "Auto-detect" else opts["key_choice"]
        override_time = None if opts["time_choice"] == "Auto-detect" else opts["time_choice"]

        with st.status("Restoring sheet music...", expanded=True) as status:
            try:
                result = run_restoration_pipeline(
                    file_bytes=file_bytes,
                    original_filename=file_name,
                    do_deskew=opts["do_deskew"],
                    do_torn=opts["do_torn"],
                    do_blurry=opts["do_blurry"],
                    dpi=opts["dpi"],
                    min_width=opts["min_width"],
                    engine_choice=opts["engine_choice"],
                    audiveris_bin=opts["audiveris_path"],
                    musescore_input=opts["musescore_path"],
                    title=opts["title"],
                    composer=opts["composer"],
                    override_key=override_key,
                    override_time=override_time,
                    written_for=opts["written_for"],
                    show_for=opts["show_for"],
                    mark_cutoffs=opts["mark_cutoffs"],
                    thorough=opts.get("thorough", False),
                    status_container=status,
                )
                st.session_state["scan_result"] = result
                status.update(
                    label=f"Done. Restored {result['page_count']} page(s) using {result['engine']}.",
                    state="complete",
                    expanded=False,
                )
            except subprocess.CalledProcessError as exc:
                status.update(label="Processing failed", state="error", expanded=True)
                st.error(
                    f"External tool failed (exit code {exc.returncode}). "
                    "Check the terminal for the exact error output."
                )
            except Exception as exc:
                status.update(label="Processing failed", state="error", expanded=True)
                st.error(str(exc))

    result = st.session_state.get("scan_result")
    if result:
        render_result(
            result,
            st.session_state.get("original_bytes", b""),
            st.session_state.get("original_suffix", ""),
        )


if __name__ == "__main__":
    main()