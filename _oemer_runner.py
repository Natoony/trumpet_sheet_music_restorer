"""Compatibility launcher for oemer's OpenCV-dependent image processing."""

import sys
from typing import List, Tuple

import cv2
import numpy as np

import oemer_patches
import stop_with_parent
from onnx_fix import patch_onnxruntime


def find_lines(
    data: np.ndarray,
    min_len: int = 10,
    max_gap: int = 20,
) -> List[Tuple[int, int, int, int]]:
    """Normalizes HoughLinesP output shapes across OpenCV versions."""
    if len(data.shape) != 2:
        raise ValueError(f"Expected a 2D image, got shape {data.shape}")

    lines = cv2.HoughLinesP(
        data.astype(np.uint8),
        1,
        np.pi / 180,
        50,
        None,
        min_len,
        max_gap,
    )
    if lines is None:
        return []

    return [
        (
            min(int(x1), int(x2)),
            min(int(y1), int(y2)),
            max(int(x1), int(x2)),
            max(int(y1), int(y2)),
        )
        for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4)
    ]


def _normalize_contour(contour: np.ndarray) -> np.ndarray:
    contour = np.asarray(contour)
    if contour.dtype == np.uint64:
        return contour.astype(np.int32)
    return contour


def _normalize_contours(contours):
    if isinstance(contours, np.ndarray):
        return _normalize_contour(contours)
    return [_normalize_contour(contour) for contour in contours]


def _patch_opencv_contours() -> None:
    draw_contours = cv2.drawContours
    contour_area = cv2.contourArea
    fill_poly = cv2.fillPoly

    def draw_contours_compat(*args, **kwargs):
        args = list(args)
        if len(args) > 1:
            args[1] = _normalize_contours(args[1])
        elif "contours" in kwargs:
            kwargs["contours"] = _normalize_contours(kwargs["contours"])
        return draw_contours(*args, **kwargs)

    def contour_area_compat(*args, **kwargs):
        args = list(args)
        if args:
            args[0] = _normalize_contour(args[0])
        elif "contour" in kwargs:
            kwargs["contour"] = _normalize_contour(kwargs["contour"])
        return contour_area(*args, **kwargs)

    def fill_poly_compat(*args, **kwargs):
        args = list(args)
        if len(args) > 1:
            args[1] = _normalize_contours(args[1])
        elif "pts" in kwargs:
            kwargs["pts"] = _normalize_contours(kwargs["pts"])
        return fill_poly(*args, **kwargs)

    cv2.drawContours = draw_contours_compat
    cv2.contourArea = contour_area_compat
    cv2.fillPoly = fill_poly_compat


def main() -> None:
    stop_with_parent.watch()
    import oemer.bbox as bbox

    # Patch before importing oemer.ete, which imports find_lines into its modules.
    bbox.find_lines = find_lines
    _patch_opencv_contours()
    if "--use-tf" not in sys.argv:
        patch_onnxruntime()

    oemer_patches.apply()

    sys.argv = ["oemer", *sys.argv[1:]]

    from oemer.ete import main as oemer_main

    oemer_main()


if __name__ == "__main__":
    main()