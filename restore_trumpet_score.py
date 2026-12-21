#!/usr/bin/env python3
"""
High-Quality Broken Sheet Music Restoration & B-flat Trumpet Score Generator
============================================================================
Restores torn, cutoff, skewed, or blurry sheet music images/PDFs into a clean,
print-ready B-flat Trumpet PDF score using multi-stage OpenCV restoration,
Optical Music Recognition (oemer or Audiveris), music21 score reconstruction,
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
    ("music21", "music21"),
])

import cv2
try:
    import pymupdf as fitz  # PyMuPDF 1.24 and newer
except ImportError:  # older PyMuPDF only has the fitz module name
    import fitz
import numpy as np
from music21 import (
    clef,
    converter,
    dynamics,
    expressions,
    instrument,
    key,
    metadata,
    meter,
    note,
    pitch,
    stream,
    tempo,
)

# Configure clear, informative logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(message)s",
)
logger = logging.getLogger("trumpet_restorer")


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
        raise FileNotFoundError(f"Input file not found: {input_path}")

    raw_images: List[np.ndarray] = []
    suffix = input_path.suffix.lower()

    if suffix == ".pdf":
        logger.info(f"Rasterizing PDF at {dpi} DPI for maximum notation clarity...")
        doc = fitz.open(str(input_path))
        if len(doc) == 0:
            raise ValueError("The provided PDF contains zero pages.")
        for page_idx, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                pix.height, pix.width
            )
            raw_images.append(img)
            logger.info(f"  Loaded PDF page {page_idx + 1}/{len(doc)} ({pix.width}x{pix.height} px)")
    else:
        img = cv2.imread(str(input_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise ValueError(f"Unsupported or unreadable image file: {input_path}")
        raw_images.append(img)
        logger.info(f"Loaded image ({img.shape[1]}x{img.shape[0]} px)")

    saved_paths: List[Path] = []
    for idx, img in enumerate(raw_images):
        h, w = img.shape[:2]
        # Upscale low-resolution screenshots/photos so staff lines & flags are crisp
        if w < min_width:
            scale = min_width / float(w)
            new_w = int(round(w * scale))
            new_h = int(round(h * scale))
            logger.info(
                f"  Page {idx + 1}: Upscaling from {w}x{h} to {new_w}x{new_h} (Lanczos4) for OMR precision..."
            )
            img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)

        out_path = work_dir / f"step0_raw_page_{idx + 1:03d}.png"
        cv2.imwrite(str(out_path), img)
        if debug_dir:
            cv2.imwrite(str(debug_dir / out_path.name), img)
        saved_paths.append(out_path)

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


def perspective_dewarp_if_detected(img: np.ndarray) -> np.ndarray:
    """
    Detects if the sheet music was photographed on a darker background at a
    perspective angle. If a clear quadrilateral page boundary is found, applies
    a 4-point perspective transform to flatten the sheet.
    """
    h, w = img.shape[:2]
    img_area = h * w

    blurred = cv2.GaussianBlur(img, (9, 9), 0)
    _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Close small gaps caused by torn notches along the paper edge
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 25))
    closed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img

    largest = max(contours, key=cv2.contourArea)
    area_ratio = cv2.contourArea(largest) / float(img_area)

    # Only dewarp if the page clearly sits inside the frame (25% to 92% of image area)
    if not (0.25 <= area_ratio <= 0.92):
        return img

    peri = cv2.arcLength(largest, True)
    approx = cv2.approxPolyDP(largest, 0.02 * peri, True)

    if len(approx) == 4:
        logger.info("    Detected angled paper boundary; applying 4-point perspective correction...")
        pts = approx.reshape(4, 2).astype("float32")
        rect = _order_quad_points(pts)
        (tl, tr, br, bl) = rect

        width_top = np.linalg.norm(tr - tl)
        width_bot = np.linalg.norm(br - bl)
        max_w = int(max(width_top, width_bot))

        height_right = np.linalg.norm(tr - br)
        height_left = np.linalg.norm(tl - bl)
        max_h = int(max(height_right, height_left))

        if max_w > 500 and max_h > 500:
            dst = np.array(
                [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
                dtype="float32",
            )
            M = cv2.getPerspectiveTransform(rect, dst)
            warped = cv2.warpPerspective(
                img,
                M,
                (max_w, max_h),
                flags=cv2.INTER_CUBIC,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=255,
            )
            return warped

    return img


def precision_deskew(img: np.ndarray) -> np.ndarray:
    """
    Two-stage sub-degree deskewing:
      1. Coarse angle estimation via Probabilistic Hough Line Transform on staff lines.
      2. Fine angle search (0.1-degree steps) maximizing horizontal projection
         profile variance so staff lines are razor-horizontal.
    """
    img_dewarped = perspective_dewarp_if_detected(img)
    h, w = img_dewarped.shape[:2]

    # Stage 1: Coarse Hough estimate
    edges = cv2.Canny(img_dewarped, 50, 150, apertureSize=3)
    min_line_len = max(150, w // 6)
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180,
        threshold=150,
        minLineLength=min_line_len,
        maxLineGap=25,
    )

    coarse_angle = 0.0
    if lines is not None:
        angles = []
        # OpenCV 4 returns shape (N, 1, 4); OpenCV 5 returns (N, 4). Flatten both.
        for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
            angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
            if -20.0 <= angle <= 20.0:
                angles.append(angle)
        if angles:
            coarse_angle = float(np.median(angles))

    # Stage 2: Fine projection-profile optimization on a downscaled binary proxy
    proxy_scale = min(1.0, 1200.0 / float(w))
    proxy_w = int(w * proxy_scale)
    proxy_h = int(h * proxy_scale)
    proxy = cv2.resize(img_dewarped, (proxy_w, proxy_h), interpolation=cv2.INTER_AREA)
    _, proxy_bin = cv2.threshold(proxy, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    best_angle = coarse_angle
    best_score = -1.0
    candidate_angles = np.arange(coarse_angle - 1.5, coarse_angle + 1.55, 0.1)

    center_proxy = (proxy_w // 2, proxy_h // 2)
    for ang in candidate_angles:
        M = cv2.getRotationMatrix2D(center_proxy, float(ang), 1.0)
        rotated = cv2.warpAffine(
            proxy_bin, M, (proxy_w, proxy_h), flags=cv2.INTER_NEAREST, borderValue=0
        )
        # Horizontal projection profile: variance peaks sharply when staff lines are level
        row_sums = np.sum(rotated, axis=1, dtype=np.float64)
        score = float(np.var(row_sums))
        if score > best_score:
            best_score = score
            best_angle = float(ang)

    logger.info(f"    Deskewing by {best_angle:+.2f} degrees...")
    if abs(best_angle) < 0.05:
        return img_dewarped

    center = (w // 2, h // 2)
    M_full = cv2.getRotationMatrix2D(center, best_angle, 1.0)
    deskewed = cv2.warpAffine(
        img_dewarped,
        M_full,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=255,
    )
    return deskewed


def mask_torn_paper_edges(img: np.ndarray) -> np.ndarray:
    """
    Detects jagged torn paper borders and external dark background areas,
    masking them cleanly to pure white (255) so OMR engines do not hallucinate
    notes, clefs, or barlines from ripped paper shadows.
    """
    h, w = img.shape[:2]

    # Identify bright paper region vs dark external background
    blurred = cv2.GaussianBlur(img, (15, 15), 0)
    _, paper_mask = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Close internal ink gaps so the physical sheet forms one solid mask
    close_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (35, 35))
    paper_solid = cv2.morphologyEx(paper_mask, cv2.MORPH_CLOSE, close_kernel)

    contours, _ = cv2.findContours(
        paper_solid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    clean_mask = np.zeros((h, w), dtype=np.uint8)
    if contours:
        # Keep the primary paper sheet contour (and any major detached piece > 10% area)
        min_piece_area = 0.10 * (h * w)
        kept = [c for c in contours if cv2.contourArea(c) >= min_piece_area]
        if not kept:
            kept = [max(contours, key=cv2.contourArea)]

        cv2.drawContours(clean_mask, kept, -1, 255, thickness=cv2.FILLED)

        # Erode inward slightly (12 px) to strip dark shadow lines along torn paper fibers
        erode_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
        clean_mask = cv2.erode(clean_mask, erode_kernel, iterations=1)

    result = img.copy()
    result[clean_mask == 0] = 255

    # Also remove extreme border noise strips (within 8 px of image frame edges)
    result[:8, :] = 255
    result[-8:, :] = 255
    result[:, :8] = 255
    result[:, -8:] = 255

    logger.info("    Masked jagged torn borders and external background shadows.")
    return result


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
        raise RuntimeError(f"Failed to read intermediate page image: {raw_img_path}")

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
        f"(running: {sys.executable}): its engine (onnxruntime) has no package for Python 3.15 yet "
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


def resolve_omr_engine(requested: str, audiveris_bin: str) -> str:
    """Determines whether to use Audiveris or oemer."""
    if requested in ("oemer", "audiveris"):
        return requested

    # Auto mode: prefer Audiveris if installed on PATH/custom path, else oemer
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
            f"No OMR engine found! oemer is not installed for this Python {version} "
            f"({sys.executable}), and Audiveris was not found.\n"
            "Install oemer in this Python with `python -m pip install oemer` "
            "(use Python 3.11 to 3.14), or install Audiveris and set its path in the "
            "sidebar under Advanced / tool paths."
        ) from exc


def run_omr_on_page(
    img_path: Path,
    omr_out_dir: Path,
    engine: str,
    audiveris_bin: str,
) -> Path:
    """Runs the chosen OMR engine on a single restored page and returns MusicXML path."""
    page_out = omr_out_dir / img_path.stem
    page_out.mkdir(parents=True, exist_ok=True)

    if engine == "oemer":
        logger.info(f"Running oemer deep-learning OMR on {img_path.name} (this may take 30-90s per page)...")
        cmd = [*ensure_oemer_installed(), str(img_path), "-o", str(page_out)]
        try:
            subprocess.run(cmd, check=True)
        except subprocess.CalledProcessError as exc:
            if (
                importlib.util.find_spec("tensorflow") is None
                or importlib.util.find_spec("tf_keras") is None
            ):
                raise RuntimeError(
                    "oemer's ONNX Runtime backend failed. To retry with oemer's "
                    "TensorFlow backend, install TensorFlow and its Keras 2 "
                    "compatibility package in this Python with "
                    '`python -m pip install "oemer[tf]" tf-keras` and run the scan again. '
                    "Alternatively, install Audiveris and select it as the OMR engine."
                ) from exc

            logger.info(
                "oemer's ONNX Runtime backend failed; retrying with its TensorFlow "
                "backend, Keras 2 compatibility mode, and OpenCV line-shape compatibility."
            )
            tf_env = os.environ.copy()
            tf_env["TF_USE_LEGACY_KERAS"] = "1"
            runner = Path(__file__).with_name("_oemer_runner.py")
            tf_cmd = [
                sys.executable,
                str(runner),
                str(img_path),
                "-o",
                str(page_out),
                "--use-tf",
            ]
            subprocess.run(tf_cmd, check=True, env=tf_env)

        candidates = list(page_out.glob("*.musicxml")) + list(page_out.glob("*.xml"))
        if not candidates:
            raise FileNotFoundError(f"oemer produced no MusicXML output in {page_out}")
        return candidates[0]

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
        subprocess.run(cmd, check=True)

        candidates = list(page_out.rglob("*.mxl")) + list(page_out.rglob("*.musicxml"))
        if not candidates:
            raise FileNotFoundError(f"Audiveris produced no MusicXML/MXL output in {page_out}")
        return candidates[0]

    else:
        raise ValueError(f"Unknown OMR engine: {engine}")


# ---------------------------------------------------------------------------
# 4. B-FLAT TRUMPET SCORE RECONSTRUCTION & MEASURE HEALING
# ---------------------------------------------------------------------------

def parse_key_signature(key_str: str) -> key.KeySignature:
    """Converts user key string (e.g., 'Bb', 'F#', 'Am', 'C') to music21 KeySignature."""
    cleaned = key_str.strip()
    is_minor = cleaned.endswith("m") and len(cleaned) > 1
    tonic = cleaned[:-1] if is_minor else cleaned
    # music21 uses '-' for flat and '#' for sharp
    tonic_m21 = tonic.replace("b", "-")
    k = key.Key(tonic_m21, "minor" if is_minor else "major")
    return key.KeySignature(k.sharps)


def reconstruct_trumpet_score(
    xml_paths: List[Path],
    output_xml_path: Path,
    title: str,
    composer: Optional[str] = None,
    override_key: Optional[str] = None,
    override_time: Optional[str] = None,
    transpose_semitones: int = 0,
    mark_cutoffs: bool = False,
) -> Path:
    """
    Merges OMR-recognized pages into a single clean B-flat Trumpet part,
    repairs cutoff/torn measures so barlines align cleanly, restores missing
    left-edge key/time signatures, and validates trumpet playable range.
    """
    logger.info("Reconstructing and validating B-flat Trumpet score...")

    score = stream.Score()
    md = metadata.Metadata()
    md.title = title
    if composer:
        md.composer = composer
    score.insert(0, md)

    trumpet_part = stream.Part()
    tpt_inst = instrument.Trumpet()
    tpt_inst.partName = "B♭ Trumpet"
    tpt_inst.partAbbreviation = "B♭ Tpt."
    trumpet_part.insert(0, tpt_inst)
    trumpet_part.insert(0, clef.TrebleClef())

    # Determine initial Key Signature and Time Signature
    active_key: Optional[key.KeySignature] = (
        parse_key_signature(override_key) if override_key else None
    )
    active_ts: Optional[meter.TimeSignature] = (
        meter.TimeSignature(override_time) if override_time else None
    )

    # First pass: inspect parsed pages to discover detected key/time if not overridden
    parsed_pages = []
    for p_idx, xml_file in enumerate(xml_paths):
        parsed = converter.parse(str(xml_file))
        parsed_pages.append(parsed)

        if active_key is None:
            found_keys = list(parsed.recurse().getElementsByClass(key.KeySignature))
            if found_keys:
                active_key = key.KeySignature(found_keys[0].sharps)
                logger.info(f"  Detected Key Signature on page {p_idx + 1}: {active_key.asKey().name}")

        if active_ts is None:
            found_ts = list(parsed.recurse().getElementsByClass(meter.TimeSignature))
            if found_ts:
                active_ts = meter.TimeSignature(found_ts[0].ratioString)
                logger.info(f"  Detected Time Signature on page {p_idx + 1}: {active_ts.ratioString}")

    if active_key is None:
        logger.warning("  No Key Signature detected (possibly torn off). Defaulting to C major / 0 sharps.")
        active_key = key.KeySignature(0)
    if active_ts is None:
        logger.warning("  No Time Signature detected (possibly torn off). Defaulting to 4/4.")
        active_ts = meter.TimeSignature("4/4")

    trumpet_part.insert(0, active_key)
    trumpet_part.insert(0, active_ts)

    # Extract musical events across all pages in sequential order
    flat_stream = stream.Stream()
    flat_stream.insert(0, active_key)
    flat_stream.insert(0, active_ts)

    page_offset = 0.0
    for p_idx, parsed in enumerate(parsed_pages):
        # Take the primary part if OMR split staff lines accidentally
        src_part = parsed.parts[0] if len(parsed.parts) > 0 else parsed

        for el in src_part.recurse():
            el_offset = page_offset + el.getOffsetInHierarchy(src_part)
            if isinstance(el, (note.Note, note.Rest)):
                el_copy = el
                if transpose_semitones != 0 and isinstance(el_copy, note.Note):
                    el_copy = el_copy.transpose(transpose_semitones)
                flat_stream.insert(el_offset, el_copy)
            elif isinstance(el, dynamics.Dynamic):
                flat_stream.insert(el_offset, el)
            elif isinstance(el, tempo.MetronomeMark):
                flat_stream.insert(el_offset, el)
            elif isinstance(el, meter.TimeSignature) and override_time is None:
                # Honor mid-piece time signature changes if detected
                if el.ratioString != active_ts.ratioString:
                    active_ts = meter.TimeSignature(el.ratioString)
                    flat_stream.insert(el_offset, active_ts)
            elif isinstance(el, key.KeySignature) and override_key is None:
                if el.sharps != active_key.sharps:
                    active_key = key.KeySignature(el.sharps)
                    flat_stream.insert(el_offset, active_key)

        page_offset += src_part.duration.quarterLength

    # Build clean measures
    measured_stream = flat_stream.makeMeasures()

    # Second pass: heal torn/cutoff measures & validate B-flat Trumpet range
    # Standard written B-flat Trumpet range: F#3 (MIDI 54) to G6 (MIDI 91)
    MIN_TPT_MIDI = 54  # F#3
    MAX_TPT_MIDI = 91  # G6
    current_bar_len = active_ts.barDuration.quarterLength
    healed_count = 0

    for m in measured_stream.getElementsByClass(stream.Measure):
        if m.timeSignature is not None:
            current_bar_len = m.timeSignature.barDuration.quarterLength

        m_dur = m.duration.quarterLength
        diff = current_bar_len - m_dur

        # Heal short/cutoff measures by padding with clean rests
        if diff > 1e-4:
            pad_rest = note.Rest(quarterLength=round(diff, 4))
            m.append(pad_rest)
            if mark_cutoffs:
                te = expressions.TextExpression("[cutoff]")
                te.style.fontSize = 8
                m.insert(m_dur, te)
            healed_count += 1

        # Range sanity check for OMR smudge hallucinations
        for n in m.notes:
            if isinstance(n, note.Note):
                if n.pitch.midi < MIN_TPT_MIDI or n.pitch.midi > MAX_TPT_MIDI:
                    logger.warning(
                        f"  Range check (Measure {m.number}): written {n.nameWithOctave} "
                        f"is outside standard trumpet range (F#3-G6) — check for torn-edge smudge."
                    )

        trumpet_part.append(m)

    if healed_count > 0:
        logger.info(f"  Healed {healed_count} incomplete/cutoff measure(s) with rest padding.")

    # Auto-beam notes cleanly according to the time signature
    try:
        trumpet_part.makeBeams(inPlace=True)
    except Exception as exc:
        logger.debug(f"  Skipping auto-beaming due to irregular tuplets: {exc}")

    score.insert(0, trumpet_part)
    score.write("musicxml", fp=str(output_xml_path))
    logger.info(f"Saved clean MusicXML score to: {output_xml_path}")
    return output_xml_path


# ---------------------------------------------------------------------------
# 5. MUSESCORE VECTOR PDF ENGRAVING
# ---------------------------------------------------------------------------

def find_musescore_executable(user_supplied: Optional[str]) -> str:
    """Finds the MuseScore CLI binary across Linux, macOS, and Windows."""
    if user_supplied:
        if shutil.which(user_supplied) or Path(user_supplied).exists():
            return user_supplied
        raise FileNotFoundError(f"Specified MuseScore executable not found: {user_supplied}")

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


def engrave_pdf(xml_path: Path, pdf_output: Path, musescore_bin: str) -> Path:
    """Uses MuseScore CLI to engrave a publication-grade, printable PDF."""
    logger.info(f"Engraving final printable PDF with MuseScore ({musescore_bin})...")
    pdf_output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [musescore_bin, str(xml_path), "-o", str(pdf_output)]
    subprocess.run(cmd, check=True)
    if not pdf_output.exists():
        raise RuntimeError(f"MuseScore finished without creating output PDF: {pdf_output}")
    return pdf_output


def main() -> int:
    """Starts the Streamlit UI when this pipeline module is run directly."""
    app_path = Path(__file__).with_name("app.py")
    if not app_path.is_file():
        raise FileNotFoundError(f"Streamlit app not found: {app_path}")

    print("Starting the Trumpet Sheet Music Restorer in your browser...", flush=True)
    return subprocess.call([sys.executable, str(app_path)])


if __name__ == "__main__":
    raise SystemExit(main())
