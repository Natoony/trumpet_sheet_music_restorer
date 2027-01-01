#!/usr/bin/env python3
"""
Sheet music restoration: reads a worn page and engraves it again
============================================================================
Restores torn, cutoff, skewed, or blurry sheet music images/PDFs into a clean,
print-ready PDF score using multi-stage OpenCV restoration,
Optical Music Recognition (copista, oemer or Audiveris), music21 score reconstruction,
and MuseScore vector PDF engraving.

Prioritizes restoration & transcription accuracy over execution speed.
"""

import importlib
import importlib.util
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional, Tuple


def install_missing_packages(required: List[Tuple[str, str]]) -> None:
    """Installs any package in ``required`` (import name, pip name) that is missing."""
    missing = [pip_name for module_name, pip_name in required if importlib.util.find_spec(module_name) is None]
    if not missing:
        return

    print(f"[install] Installing missing packages with pip: {', '.join(missing)} ...", flush=True)
    cmd = [sys.executable, "-m", "pip", "install", *missing]
    try:
        subprocess.run(cmd, check=True)
    except (subprocess.CalledProcessError, OSError) as exc:
        raise SystemExit(
            "Could not install the missing packages: " + ", ".join(missing)
            + "\nRun this command manually: " + " ".join(cmd)
        ) from exc

    # Make the new packages importable in this process right away.
    importlib.invalidate_caches()


# Auto-install the modules this script needs before importing them.
install_missing_packages([
    ("cv2", "opencv-python"),
    ("pymupdf", "pymupdf"),
    ("numpy", "numpy"),
    ("PIL", "pillow"),
])

import cv2
try:
    import pymupdf as fitz  # PyMuPDF 1.24 and newer
except ImportError:  # older PyMuPDF only has the fitz module name
    import fitz
import numpy as np
from PIL import Image

import stop_with_parent
from score_builder import CannotRead, build_score, load_musicxml

# Configure clear, informative logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(message)s",
)
logger = logging.getLogger("sheet_music_restorer")

MAX_PAGES = 30  # reading takes minutes a page
MAX_PIXELS = 100_000_000  # a page; A3 at 600 DPI is 70 million
UNREADABLE_PAGE = "The app could not read this page. That can happen even when the photo is clear."


# ---------------------------------------------------------------------------
# 1. INPUT LOADING & RESOLUTION NORMALIZATION
# ---------------------------------------------------------------------------

def load_input_pages(
    input_path: Path,
    work_dir: Path,
    dpi: int = 400,
    min_width: int = 2400,
    debug_dir: Optional[Path] = None,
) -> List[Path]:
    """
    Loads an image or multi-page PDF and converts each page into a high-DPI,
    resolution-normalized grayscale PNG ready for restoration.
    """
    if not input_path.exists():
        raise FileNotFoundError("The uploaded file could not be found.")

    saved_paths: List[Path] = []

    def save(img: np.ndarray) -> None:
        h, w = img.shape[:2]
        # Upscale low-resolution screenshots/photos so staff lines & flags are crisp
        scale = max(min_width / float(w), 1)
        if h * w * scale * scale > MAX_PIXELS:
            raise CannotRead(f"Page {len(saved_paths) + 1} is too large, or too tall and narrow, to read.")
        if scale > 1:
            new_w, new_h = int(round(w * scale)), int(round(h * scale))
            logger.info(
                f"  Page {len(saved_paths) + 1}: Upscaling from {w}x{h} to {new_w}x{new_h} (Lanczos4) for OMR precision..."
            )
            img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)

        out_path = work_dir / f"step0_raw_page_{len(saved_paths) + 1:03d}.png"
        cv2.imwrite(str(out_path), img)
        if debug_dir:
            cv2.imwrite(str(debug_dir / out_path.name), img)
        saved_paths.append(out_path)

    suffix = input_path.suffix.lower()

    if suffix == ".pdf":
        logger.info(f"Rasterizing PDF at {dpi} DPI for maximum notation clarity...")
        try:
            doc = fitz.open(str(input_path))
        except Exception as exc:  # its message names the file's place on the server
            raise CannotRead("This PDF could not be opened. It may be damaged.") from exc
        if len(doc) == 0:
            raise CannotRead("This PDF has no pages.")
        if len(doc) > MAX_PAGES:
            raise CannotRead(
                f"This PDF has {len(doc)} pages. At most {MAX_PAGES} can be read at once, so please split it."
            )
        for page_idx, page in enumerate(doc):
            if page.rect.width * page.rect.height * (dpi / 72) ** 2 > MAX_PIXELS:
                raise CannotRead(f"Page {page_idx + 1} of this PDF is too large to read.")
            pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                pix.height, pix.width
            )
            logger.info(f"  Loaded PDF page {page_idx + 1}/{len(doc)} ({pix.width}x{pix.height} px)")
            save(img)
    else:
        # OpenCV unpacks the whole image at once, and a small file can hold a huge one.
        try:
            with Image.open(input_path) as header:
                pixels = header.width * header.height
        except Image.DecompressionBombError:
            pixels = MAX_PIXELS + 1
        except OSError:
            pixels = 0  # OpenCV may still know it
        if pixels > MAX_PIXELS:
            raise CannotRead("This image is too large to read.")
        img = cv2.imread(str(input_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise CannotRead("This image could not be opened. Try a JPG, PNG or PDF.")
        logger.info(f"Loaded image ({img.shape[1]}x{img.shape[0]} px)")
        save(img)

    return saved_paths


# ---------------------------------------------------------------------------
# 2. HIGH-PRECISION OPENCV IMAGE RESTORATION
# ---------------------------------------------------------------------------

def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    """Orders 4 corner points as: top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def find_paper_mask(img: np.ndarray) -> Optional[np.ndarray]:
    """
    Returns a mask of the paper when the image shows a real paper boundary
    (desk, torn edge, scanner lid), or None when there is none.

    A shadow also splits a page into "bright" and "dark", but it fades smoothly.
    A paper edge is a sharp step. Only a sharp step counts, so shadowed music
    is never cropped or painted white.
    """
    h, w = img.shape[:2]
    scale = min(1.0, 1000.0 / max(h, w))
    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    # Closing removes the ink, leaving only paper and background brightness.
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15))
    paper = cv2.GaussianBlur(cv2.morphologyEx(small, cv2.MORPH_CLOSE, kernel), (5, 5), 0)
    _, mask = cv2.threshold(paper, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    ring = np.ones((3, 3), np.uint8)
    boundary = (cv2.dilate(mask, ring) > 0) & (cv2.erode(mask, ring) == 0)
    if not boundary.any():
        return None

    # Brightness change across a few pixels, measured along the split line.
    step = cv2.morphologyEx(paper, cv2.MORPH_GRADIENT, np.ones((7, 7), np.uint8))
    if float(np.median(step[boundary])) < 30:
        return None

    # Staff lines that carry on into the "background" mean it is shaded page,
    # not desk (a phone or hand casting a hard-edged shadow).
    ink = cv2.adaptiveThreshold(
        small, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15
    )
    lines = cv2.morphologyEx(
        ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (25, 1))
    )
    inside = cv2.dilate(mask, np.ones((25, 25), np.uint8))
    total = int(np.count_nonzero(lines))
    if total and np.count_nonzero(lines[inside == 0]) > 0.03 * total:
        return None

    return cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST)


def perspective_dewarp_if_detected(img: np.ndarray) -> np.ndarray:
    """
    Detects if the sheet music was photographed on a darker background at a
    perspective angle. If a clear quadrilateral page boundary is found, applies
    a 4-point perspective transform to flatten the sheet.
    """
    h, w = img.shape[:2]
    mask = find_paper_mask(img)
    if mask is None:
        return img

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img

    largest = max(contours, key=cv2.contourArea)
    area_ratio = cv2.contourArea(largest) / float(h * w)

    # Only dewarp if the page clearly sits inside the frame (25% to 92% of image area)
    if not (0.25 <= area_ratio <= 0.92):
        return img

    peri = cv2.arcLength(largest, True)
    approx = cv2.approxPolyDP(largest, 0.02 * peri, True)
    if len(approx) != 4:
        return img

    rect = _order_quad_points(approx.reshape(4, 2).astype("float32"))
    (tl, tr, br, bl) = rect
    max_w = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    max_h = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    if max_w <= 500 or max_h <= 500:
        return img

    logger.info("    Detected angled paper boundary; applying 4-point perspective correction...")
    dst = np.array(
        [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
        dtype="float32",
    )
    M = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(
        img, M, (max_w, max_h), flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT, borderValue=255,
    )


def estimate_skew_angle(img: np.ndarray, limit: float = 15.0) -> float:
    """
    Returns the rotation (degrees) that levels the staff lines.

    Level staff lines give sharp peaks in the row-by-row ink totals, so the
    best angle is the one with the highest variance. A coarse pass covers the
    whole range, then a fine pass refines it. Ink is found with a local
    threshold so shadows do not count as ink.
    """
    h, w = img.shape[:2]
    scale = min(1.0, 1200.0 / float(w))
    proxy = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ink = cv2.adaptiveThreshold(
        proxy, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15
    )
    ph, pw = ink.shape
    center = (pw / 2.0, ph / 2.0)

    def score(angle: float) -> float:
        M = cv2.getRotationMatrix2D(center, angle, 1.0)
        rotated = cv2.warpAffine(ink, M, (pw, ph), flags=cv2.INTER_LINEAR, borderValue=0)
        return float(np.var(np.sum(rotated, axis=1, dtype=np.float64)))

    coarse = max(np.arange(-limit, limit + 0.25, 0.5), key=score)
    return float(max(np.arange(coarse - 0.5, coarse + 0.525, 0.05), key=score))


def precision_deskew(img: np.ndarray) -> np.ndarray:
    """Flattens the page perspective, then rotates it so staff lines are level."""
    img = perspective_dewarp_if_detected(img)
    angle = estimate_skew_angle(img)
    if abs(angle) < 0.08:
        return img

    logger.info(f"    Deskewing by {angle:+.2f} degrees...")
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
    # Grow the canvas so rotation never cuts off notes near the corners.
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    new_w, new_h = int(np.ceil(h * sin + w * cos)), int(np.ceil(h * cos + w * sin))
    M[0, 2] += (new_w - w) / 2.0
    M[1, 2] += (new_h - h) / 2.0
    # Repeating the edge pixels avoids a false "paper edge" around the page.
    return cv2.warpAffine(
        img, M, (new_w, new_h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )


def mask_torn_paper_edges(img: np.ndarray) -> np.ndarray:
    """
    Detects jagged torn paper borders and external dark background areas,
    masking them cleanly to pure white (255) so OMR engines do not hallucinate
    notes, clefs, or barlines from ripped paper shadows.
    """
    h, w = img.shape[:2]
    mask = find_paper_mask(img)
    if mask is None:
        return img

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img
    kept = [c for c in contours if cv2.contourArea(c) >= 0.10 * h * w]
    if not kept:
        kept = [max(contours, key=cv2.contourArea)]

    clean_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.drawContours(clean_mask, kept, -1, 255, thickness=cv2.FILLED)
    # Erode inward slightly to strip dark shadow lines along torn paper fibers
    clean_mask = cv2.erode(
        clean_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
    )

    result = img.copy()
    result[clean_mask == 0] = 255
    logger.info("    Masked jagged torn borders and external background shadows.")
    return result


def flatten_staves(img: np.ndarray, strips: int = 48) -> np.ndarray:
    """
    Evens out shadows, then levels staves that slope or bend because the paper curls.

    The page is cut into upright strips. How far each strip must move to line its
    staff lines up with the next one gives the lines' path across the page, and
    every column is then shifted so that this path is level.
    """
    h, w = img.shape[:2]
    step = w / strips
    size = max(3, w // 60) | 1
    paper = cv2.morphologyEx(cv2.GaussianBlur(img, (0, 0), 1), cv2.MORPH_CLOSE, np.ones((size, size), np.uint8))
    paper = np.maximum(cv2.GaussianBlur(paper, (0, 0), size / 4).astype(np.float32), 1)
    even = np.minimum(img / paper, 1).astype(np.float32)

    profile = cv2.resize(np.minimum(1 - even, 0.5), (strips, h), interpolation=cv2.INTER_AREA)
    profile -= cv2.GaussianBlur(profile, (1, 0), sigmaX=1, sigmaY=h / 250)
    reach = int(step * 0.18) + 1  # follows slopes of up to about 10 degrees
    match = []
    for move in range(-reach, reach + 1):
        both = profile[:, :-1] * np.roll(profile[:, 1:], -move, axis=0)
        # The page-wide blur decides where a strip has no staff of its own.
        match.append(cv2.GaussianBlur(both, (0, 0), sigmaX=2, sigmaY=h / 45)
                     + 0.1 * cv2.GaussianBlur(both, (0, 0), sigmaX=2, sigmaY=h / 6))
    match = np.stack(match)
    best = np.clip(match.argmax(0), 1, len(match) - 2)
    rows, columns = np.indices(best.shape)
    left, top, right = (match[best + i, rows, columns] for i in (-1, 0, 1))
    curve = np.minimum(left - 2 * top + right, -1e-12)
    slope = best - reach + np.clip(0.5 * (left - right) / curve, -0.5, 0.5)
    slope = cv2.GaussianBlur(slope.astype(np.float32), (1, 0), sigmaX=1, sigmaY=h / 60)

    line = np.arange(h, dtype=np.float32)
    path = np.empty((h, strips), np.float32)
    middle = strips // 2
    path[:, middle] = line
    for i in range(middle, strips - 1):
        path[:, i + 1] = path[:, i] + np.interp(path[:, i], line, slope[:, i])
    for i in range(middle, 0, -1):
        path[:, i - 1] = path[:, i] - np.interp(path[:, i], line, slope[:, i - 1])

    x = np.arange(w, dtype=np.float32)
    down = np.repeat(line[:, None], w, axis=1)
    path = cv2.remap(path, np.tile((x + 0.5) / step - 0.5, (h, 1)), down, cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)
    return cv2.remap((even * 255).astype(np.uint8), np.tile(x, (h, 1)), path, cv2.INTER_CUBIC,
                     borderMode=cv2.BORDER_REPLICATE)


def restore_blur_and_lighting(img: np.ndarray) -> np.ndarray:
    """
    Multi-stage restoration for blurry, low-contrast, or unevenly lit scans:
      1. Non-Local Means denoising (removes grain without smearing thin staff lines).
      2. Morphological background illumination division (eliminates page shadows/creases).
      3. Unsharp masking (sharpens soft noteheads, stems, beams, and accidentals).
      4. Gentle contrast normalization keeping anti-aliased grayscale edges for OMR.
    """
    logger.info("    Running Non-Local Means denoising (high-quality mode)...")
    denoised = cv2.fastNlMeansDenoising(
        img, None, h=9, templateWindowSize=7, searchWindowSize=21
    )

    logger.info("    Normalizing uneven lighting & page crease shadows...")
    # Estimate background illumination using a large morphological closing + blur
    bg_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (55, 55))
    bg = cv2.morphologyEx(denoised, cv2.MORPH_CLOSE, bg_kernel)
    bg = cv2.GaussianBlur(bg, (55, 55), 0)
    bg = np.maximum(bg, 1)  # Avoid division by zero

    normalized = np.clip((denoised.astype(np.float32) / bg.astype(np.float32)) * 255.0, 0, 255).astype(np.uint8)

    logger.info("    Applying unsharp mask to crisp up blurry notation...")
    gaussian_soft = cv2.GaussianBlur(normalized, (0, 0), sigmaX=2.0)
    sharpened = cv2.addWeighted(normalized, 1.65, gaussian_soft, -0.65, 0)

    # Mild CLAHE for local ink contrast, then push near-white paper to pure white
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(16, 16))
    enhanced = clahe.apply(sharpened)
    enhanced[enhanced > 232] = 255

    return enhanced


def preprocess_page(
    raw_img_path: Path,
    work_dir: Path,
    page_idx: int,
    do_deskew: bool,
    do_torn: bool,
    do_blurry: bool,
    debug_dir: Optional[Path] = None,
) -> Path:
    """Runs the selected high-quality restoration steps on a single page."""
    logger.info(f"Restoring page {page_idx + 1}...")
    img = cv2.imread(str(raw_img_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise RuntimeError(f"Page {page_idx + 1} could not be opened after it was prepared.")

    if do_deskew:
        img = precision_deskew(img)
        if debug_dir:
            cv2.imwrite(str(debug_dir / f"step1_deskew_page_{page_idx + 1:03d}.png"), img)

    if do_torn:
        img = mask_torn_paper_edges(img)
        if debug_dir:
            cv2.imwrite(str(debug_dir / f"step2_torn_masked_page_{page_idx + 1:03d}.png"), img)

    if do_blurry:
        img = restore_blur_and_lighting(img)
        if debug_dir:
            cv2.imwrite(str(debug_dir / f"step3_enhanced_page_{page_idx + 1:03d}.png"), img)

    final_clean_path = work_dir / f"restored_page_{page_idx + 1:03d}.png"
    cv2.imwrite(str(final_clean_path), img)
    return final_clean_path


# ---------------------------------------------------------------------------
# 3. OPTICAL MUSIC RECOGNITION (OMR) BACKENDS
# ---------------------------------------------------------------------------

def find_oemer_executable() -> Optional[str]:
    """Returns the oemer command path, or None when it is not on PATH or beside Python."""
    found = shutil.which("oemer")
    if found:
        return found
    # pip puts the console command in Scripts (Windows) or bin (Linux/macOS), not next to
    # python.exe. Check those folders too, because PATH often lacks them for `py -3.14`.
    python_dir = Path(sys.executable).parent
    names = ["oemer.exe", "oemer"] if os.name == "nt" else ["oemer"]
    for folder in (python_dir, python_dir / "Scripts", python_dir / "bin"):
        for name in names:
            candidate = folder / name
            if candidate.exists():
                return str(candidate)
    return None


def oemer_installed() -> bool:
    """True when oemer can be started: its console command or its module exists."""
    return find_oemer_executable() is not None or importlib.util.find_spec("oemer") is not None


def _oemer_python_hint() -> str:
    """Returns a clear fix when oemer cannot be installed on this Python version."""
    version = ".".join(str(part) for part in sys.version_info[:3])
    return (
        f"oemer is not installed and cannot be installed on Python {version} "
        "because its engine (onnxruntime) has no package for Python 3.15 yet "
        "(it supports 3.11 to 3.14).\n"
        "Use one of these fixes:\n"
        "  1. Start the app with Python 3.12 or 3.14 instead: `py -3.14 app.py` or `py -3.12 app.py`, "
        "and install oemer there: `py -3.14 -m pip install oemer` "
        "(install Python 3.14 first with `winget install Python.Python.3.14` if needed).\n"
        "  2. Install Audiveris, set its path in the sidebar under Advanced / tool paths, "
        "and pick the audiveris OMR engine."
    )


def ensure_oemer_installed() -> List[str]:
    """Makes sure oemer is usable and returns the command prefix to run it."""
    found = find_oemer_executable()
    if found:
        return [found]
    if not oemer_installed():
        try:
            install_missing_packages([("oemer", "oemer")])
        except SystemExit as exc:
            if sys.version_info[:2] >= (3, 15):
                raise EnvironmentError(_oemer_python_hint()) from exc
            raise
    found = find_oemer_executable()
    if found:
        return [found]
    if oemer_installed():
        # oemer is installed, but its console command is not on PATH or in the Python
        # folder. Start the oemer entry point through the current Python instead.
        return [sys.executable, "-c", "from oemer.ete import main; main()"]
    raise EnvironmentError(
        "oemer was installed with pip, but it could not be started. "
        "Restart the terminal and run the app again."
    )


def copista_python() -> Optional[str]:
    """Returns the Python that can run copista, or None when it is not set up (see COPISTA.md)."""
    if importlib.util.find_spec("copisteria") is not None:
        return sys.executable
    home = Path(os.environ.get("COPISTA_VENV") or Path(__file__).with_name("copista-venv"))
    for name in ("Scripts/python.exe", "bin/python"):
        if (home / name).is_file():
            return str(home / name)
    return None


def resolve_omr_engine(requested: str, audiveris_bin: str) -> str:
    """Determines which note reader to use."""
    if requested in ("copista", "oemer", "audiveris"):
        return requested

    # Auto mode: the most accurate reader that is set up.
    if copista_python():
        logger.info("Auto-selected copista OMR engine.")
        return "copista"
    if shutil.which(audiveris_bin) or Path(audiveris_bin).exists():
        logger.info("Auto-selected Audiveris OMR engine.")
        return "audiveris"
    if oemer_installed():
        logger.info("Auto-selected oemer deep-learning OMR engine.")
        return "oemer"

    # oemer is missing: install it, then use it.
    try:
        ensure_oemer_installed()
        logger.info("Auto-selected oemer deep-learning OMR engine (just installed).")
        return "oemer"
    except (EnvironmentError, SystemExit) as exc:
        if isinstance(exc, EnvironmentError) and (
            "onnxruntime" in str(exc) or "could not be started" in str(exc)
        ):
            raise EnvironmentError(str(exc)) from exc
        version = ".".join(str(part) for part in sys.version_info[:3])
        raise EnvironmentError(
            f"No OMR engine found! oemer is not installed for this Python {version}, "
            "and Audiveris was not found.\n"
            "Install oemer in this Python with `python -m pip install oemer` "
            "(use Python 3.11 to 3.14), or install Audiveris and set its path in the "
            "sidebar under Advanced / tool paths."
        ) from exc


def _python_beside(command: str) -> Optional[str]:
    """Returns the Python that owns a pip console command, or None when it is not found."""
    scripts = Path(command).resolve().parent
    for folder in (scripts, scripts.parent):
        for name in ("python.exe", "python3", "python"):
            if (folder / name).is_file():
                return str(folder / name)
    return None


def run_reader(command: List[str]) -> None:
    """Runs a page reader, which ends early when this process is killed."""
    subprocess.run(command, check=True, env={**os.environ, stop_with_parent.PARENT: str(os.getpid())})


def run_oemer(img_path: Path, page_out: Path) -> List[Path]:
    """
    Reads one image with oemer twice: with and without its own page flattening.
    The second pass reuses the first pass's model output, so it takes seconds.
    """
    command = ensure_oemer_installed()
    if importlib.util.find_spec("oemer") is not None:
        python: Optional[str] = sys.executable
    else:
        python = _python_beside(command[0])
    if python:
        # The launcher applies the model-loading and recognition fixes.
        command = [python, str(Path(__file__).with_name("_oemer_runner.py"))]

    readings: List[Path] = []
    for name, flags in (("flattened", []), ("as_is", ["--without-deskew"])):
        out_dir = page_out / name
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [*command, str(img_path), "-o", str(out_dir), "--save-cache", *flags]
        try:
            run_reader(cmd)
        except subprocess.CalledProcessError as exc:
            logger.warning(f"  One oemer pass failed (exit code {exc.returncode}); see the terminal.")
            continue
        readings.extend(sorted(out_dir.glob("*.musicxml"))[:1])
    return readings


def run_omr_on_page(
    img_path: Path,
    omr_out_dir: Path,
    engine: str,
    audiveris_bin: str,
) -> List[Path]:
    """Runs the chosen OMR engine on one image and returns its MusicXML readings."""
    page_out = omr_out_dir / img_path.stem
    page_out.mkdir(parents=True, exist_ok=True)

    if engine == "copista":
        python = copista_python()
        if python is None:
            raise RuntimeError("The copista reader is not set up on this computer.")
        reading = page_out / "copista.musicxml"
        runner = Path(__file__).with_name("_copista_runner.py")
        try:
            run_reader([python, "-X", "utf8", str(runner), str(img_path), str(reading)])
        except subprocess.CalledProcessError as exc:
            raise RuntimeError("copista could not read this page. The terminal shows its error.") from exc
        return [reading]

    elif engine == "oemer":
        logger.info(f"Running oemer on {img_path.name} (this can take a few minutes per page)...")
        readings = run_oemer(img_path, page_out)
        if not readings:
            raise CannotRead(UNREADABLE_PAGE)
        return readings

    elif engine == "audiveris":
        logger.info(f"Running Audiveris OMR on {img_path.name}...")
        cmd = [
            audiveris_bin,
            "-batch",
            "-export",
            "-output",
            str(page_out),
            str(img_path),
        ]
        try:
            subprocess.run(cmd, check=True)
        except subprocess.CalledProcessError as exc:
            raise CannotRead(UNREADABLE_PAGE) from exc

        candidates = list(page_out.rglob("*.mxl")) + list(page_out.rglob("*.musicxml"))
        if not candidates:
            raise CannotRead(UNREADABLE_PAGE)
        return [candidates[0]]

    else:
        raise ValueError(f"Unknown OMR engine: {engine}")


def read_page_with_omr(
    raw_img_path: Path,
    clean_page: Path,
    work_dir: Path,
    page_idx: int,
    do_deskew: bool,
    do_torn: bool,
    do_blurry: bool,
    engine: str,
    audiveris_bin: str,
    thorough: bool,
) -> List[Path]:
    """
    Returns every OMR reading of a page; score_builder votes on them bar by bar.

    Thorough mode also reads a gently cleaned copy, because sharpening and
    contrast changes help some scans and hurt others.
    """
    omr_dir = work_dir / "omr_output"
    if engine == "copista":
        # It was trained on real scans, so it gets a level page without the sharpening.
        level_dir = work_dir / "level"
        level_dir.mkdir(exist_ok=True)
        try:
            level = preprocess_page(raw_img_path, level_dir, page_idx, do_deskew, do_torn, False)
            cv2.imwrite(str(level), flatten_staves(cv2.imread(str(level), cv2.IMREAD_GRAYSCALE)))
            readings = run_omr_on_page(level, omr_dir, "copista", audiveris_bin)
            if any(note.find("pitch") is not None for note in load_musicxml(readings[0]).iter("note")):
                return readings
            logger.warning("  copista found no notes on this page; trying oemer.")
        except (RuntimeError, OSError, ValueError, MemoryError, ET.ParseError, cv2.error) as exc:
            logger.warning(f"  {exc} Trying oemer.")
        if not oemer_installed():  # do not install it in the middle of a scan
            raise CannotRead(UNREADABLE_PAGE)
        engine = "oemer"

    images = [clean_page]
    if thorough and do_blurry:
        gentle_dir = work_dir / "gentle"
        gentle_dir.mkdir(exist_ok=True)
        gentle = preprocess_page(raw_img_path, gentle_dir, page_idx, do_deskew, do_torn, False)
        # A distinct name keeps the engine's output folders separate.
        images.append(gentle.rename(gentle.with_name(f"gentle_{gentle.name}")))

    readings: List[Path] = []
    failure: Optional[Exception] = None
    for image in images:
        try:
            readings.extend(run_omr_on_page(image, omr_dir, engine, audiveris_bin))
        except (CannotRead, RuntimeError, FileNotFoundError, subprocess.CalledProcessError) as exc:
            failure = exc
    if not readings:
        raise failure
    return readings


# ---------------------------------------------------------------------------
# 4. MUSESCORE VECTOR PDF ENGRAVING
# ---------------------------------------------------------------------------

def find_musescore_executable(user_supplied: Optional[str]) -> str:
    """Finds the MuseScore CLI binary across Linux, macOS, and Windows."""
    if user_supplied:
        if shutil.which(user_supplied) or Path(user_supplied).exists():
            return user_supplied
        raise FileNotFoundError("The MuseScore path in the settings does not lead to a program.")

    candidates = [
        "mscore",
        "mscore4",
        "musescore",
        "MuseScore4",
        "/Applications/MuseScore 4.app/Contents/MacOS/mscore",
        "/Applications/MuseScore 3.app/Contents/MacOS/mscore",
        r"C:\Program Files\MuseScore 4\bin\MuseScore4.exe",
        r"C:\Program Files\MuseScore Studio 4\bin\MuseScore4.exe",
        r"C:\Program Files\MuseScore 3\bin\MuseScore3.exe",
        r"C:\Program Files (x86)\MuseScore 3\bin\MuseScore3.exe",
    ]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(
            str(
                Path(local_app_data)
                / "Programs"
                / "MuseScore 4"
                / "bin"
                / "MuseScore4.exe"
            )
        )
    for cand in candidates:
        if shutil.which(cand) or Path(cand).exists():
            return cand

    raise FileNotFoundError(
        "MuseScore executable could not be found automatically. Please install "
        "MuseScore 4 and pass its path with `--musescore /path/to/mscore`."
    )


def with_arranger(xml: bytes) -> bytes:
    """Puts the arranger on a line under the composer, because MuseScore leaves an arranger out."""
    score = ET.fromstring(xml)
    creators = {kind: score.find(f"identification/creator[@type='{kind}']") for kind in ("composer", "arranger")}
    if creators["arranger"] is None:
        return xml
    if creators["composer"] is None:
        creators["arranger"].set("type", "composer")
    else:
        creators["composer"].text += "\n" + creators["arranger"].text
    return ET.tostring(score, encoding="UTF-8", xml_declaration=True)


def engrave_pdf(xml_path: Path, pdf_output: Path, musescore_bin: str) -> Path:
    """Uses MuseScore CLI to engrave a publication-grade, printable PDF."""
    logger.info(f"Engraving final printable PDF with MuseScore ({musescore_bin})...")
    pdf_output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="print_") as folder:
        source = Path(folder) / xml_path.name
        source.write_bytes(with_arranger(xml_path.read_bytes()))
        subprocess.run([musescore_bin, str(source), "-o", str(pdf_output)], check=True, timeout=120)
    if not pdf_output.exists():
        raise RuntimeError("MuseScore finished without making a PDF.")
    return pdf_output


def main() -> int:
    """Starts the Streamlit UI when this pipeline module is run directly."""
    app_path = Path(__file__).with_name("app.py")
    if not app_path.is_file():
        raise FileNotFoundError(f"Streamlit app not found: {app_path}")

    print("Starting Sheet Music Restorer in your browser...", flush=True)
    return subprocess.call([sys.executable, str(app_path)])


if __name__ == "__main__":
    raise SystemExit(main())