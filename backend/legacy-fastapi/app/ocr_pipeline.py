import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)

_OCR_READER = None
_OCR_LOAD_ERROR: Optional[str] = None


def get_ocr_reader():
    """Lazily initialize EasyOCR reader for English and Hindi."""
    global _OCR_READER, _OCR_LOAD_ERROR
    if _OCR_READER is not None:
        return _OCR_READER
    if _OCR_LOAD_ERROR is not None:
        return None
    try:
        import easyocr

        _OCR_READER = easyocr.Reader(["en", "hi"], gpu=False, verbose=False)
        return _OCR_READER
    except Exception as exc:
        _OCR_LOAD_ERROR = str(exc)
        logger.warning("EasyOCR initialization failed: %s", exc)
        return None


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angle in degrees using foreground edge bounding rect."""
    try:
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 200:
            return 0.0
        # Subsample for speed
        if len(coords) > 25000:
            idx = np.linspace(0, len(coords) - 1, 25000, dtype=int)
            coords = coords[idx]
        rect = cv2.minAreaRect(coords[:, ::-1].astype(np.float32))
        angle = rect[-1]
        if angle < -45:
            angle = 90 + angle
        elif angle > 45:
            angle = angle - 90
        if 0.5 < abs(angle) <= 12.0:
            return float(angle)
        return 0.0
    except Exception:
        return 0.0


def _rotate_image(image: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 0.5:
        return image
    h, w = image.shape[:2]
    center = (w // 2, h // 2)
    mat = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(image, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def preprocess_image(image_path: Path, output_dir: Path) -> Dict[str, Any]:
    """
    OpenCV preprocessing pipeline:
    1. Load image and capture original dimensions
    2. Compute contrast score (std dev of grayscale intensity)
    3. Grayscale conversion
    4. Denoise (fastNlMeansDenoising)
    5. Deskew (bounded small-angle correction)
    6. Contrast enhancement (CLAHE)
    """
    img = cv2.imread(str(image_path))
    if img is None:
        raise ValueError(f"Unable to read image file: {image_path}")

    orig_h, orig_w = img.shape[:2]

    # Resize large images for predictable OCR speed while keeping scale factor for bbox mapping
    max_dim = 1800
    scale = 1.0
    work_img = img
    if max(orig_h, orig_w) > max_dim:
        scale = max_dim / float(max(orig_h, orig_w))
        work_img = cv2.resize(
            img,
            (int(orig_w * scale), int(orig_h * scale)),
            interpolation=cv2.INTER_AREA,
        )

    gray = cv2.cvtColor(work_img, cv2.COLOR_BGR2GRAY)
    contrast_score = round(float(np.std(gray)), 2)

    denoised = cv2.fastNlMeansDenoising(gray, None, h=8, templateWindowSize=7, searchWindowSize=21)
    skew_angle = _estimate_skew_angle(denoised)
    deskewed = _rotate_image(denoised, skew_angle)

    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    enhanced = clahe.apply(deskewed)

    preprocessed_filename = f"{image_path.stem}_preprocessed.png"
    preprocessed_path = output_dir / preprocessed_filename
    cv2.imwrite(str(preprocessed_path), enhanced)

    return {
        "orig_w": orig_w,
        "orig_h": orig_h,
        "scale": scale,
        "skew_angle": round(skew_angle, 2),
        "contrast_score": contrast_score,
        "preprocessed_image": enhanced,
        "work_color_image": work_img,
        "preprocessed_path": str(preprocessed_path),
    }


def _polygon_to_bbox(polygon: List[List[float]], inv_scale: float) -> Dict[str, Any]:
    xs = [p[0] * inv_scale for p in polygon]
    ys = [p[1] * inv_scale for p in polygon]
    x_min = max(0, int(round(min(xs))))
    y_min = max(0, int(round(min(ys))))
    x_max = int(round(max(xs)))
    y_max = int(round(max(ys)))
    return {
        "x": x_min,
        "y": y_min,
        "w": max(1, x_max - x_min),
        "h": max(1, y_max - y_min),
    }


def _split_into_words(text: str, bbox: Dict[str, int], conf: float) -> List[Dict[str, Any]]:
    """Split a multi-word OCR line detection into word tokens with proportional horizontal bounds."""
    parts = [p for p in text.strip().split() if p]
    if not parts:
        return []
    if len(parts) == 1:
        return [{"text": parts[0], "confidence": round(float(conf), 4), "bbox": bbox}]

    total_chars = sum(len(p) for p in parts) + (len(parts) - 1)
    if total_chars <= 0:
        return [{"text": text.strip(), "confidence": round(float(conf), 4), "bbox": bbox}]

    words: List[Dict[str, Any]] = []
    cursor_chars = 0
    for part in parts:
        start_ratio = cursor_chars / total_chars
        end_ratio = (cursor_chars + len(part)) / total_chars
        wx = int(round(bbox["x"] + bbox["w"] * start_ratio))
        ww = max(4, int(round(bbox["w"] * (end_ratio - start_ratio))))
        words.append(
            {
                "text": part,
                "confidence": round(float(conf), 4),
                "bbox": {"x": wx, "y": bbox["y"], "w": ww, "h": bbox["h"]},
            }
        )
        cursor_chars += len(part) + 1
    return words


def group_words_into_lines_and_blocks(words: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Group word-level OCR tokens into horizontal lines and vertical paragraph blocks."""
    if not words:
        return [], []

    sorted_words = sorted(words, key=lambda w: (w["bbox"]["y"] + w["bbox"]["h"] / 2.0, w["bbox"]["x"]))
    heights = [w["bbox"]["h"] for w in sorted_words]
    median_h = float(np.median(heights)) if heights else 20.0
    y_tol = max(10.0, median_h * 0.6)

    raw_lines: List[List[Dict[str, Any]]] = []
    for word in sorted_words:
        cy = word["bbox"]["y"] + word["bbox"]["h"] / 2.0
        placed = False
        for line_words in raw_lines:
            line_cy = float(np.mean([lw["bbox"]["y"] + lw["bbox"]["h"] / 2.0 for lw in line_words]))
            if abs(cy - line_cy) <= y_tol:
                line_words.append(word)
                placed = True
                break
        if not placed:
            raw_lines.append([word])

    lines: List[Dict[str, Any]] = []
    for idx, lw in enumerate(raw_lines):
        lw.sort(key=lambda w: w["bbox"]["x"])
        x1 = min(w["bbox"]["x"] for w in lw)
        y1 = min(w["bbox"]["y"] for w in lw)
        x2 = max(w["bbox"]["x"] + w["bbox"]["w"] for w in lw)
        y2 = max(w["bbox"]["y"] + w["bbox"]["h"] for w in lw)
        avg_conf = float(np.mean([w["confidence"] for w in lw]))
        lines.append(
            {
                "line_index": idx,
                "text": " ".join(w["text"] for w in lw),
                "confidence": round(avg_conf, 4),
                "bbox": {"x": x1, "y": y1, "w": max(1, x2 - x1), "h": max(1, y2 - y1)},
                "words": lw,
            }
        )

    lines.sort(key=lambda l: (l["bbox"]["y"], l["bbox"]["x"]))

    # Group lines into blocks based on vertical proximity
    blocks: List[Dict[str, Any]] = []
    current_block_lines: List[Dict[str, Any]] = []
    for line in lines:
        if not current_block_lines:
            current_block_lines.append(line)
            continue
        prev = current_block_lines[-1]
        v_gap = line["bbox"]["y"] - (prev["bbox"]["y"] + prev["bbox"]["h"])
        ref_h = max(prev["bbox"]["h"], line["bbox"]["h"], 12)
        if v_gap <= ref_h * 1.6:
            current_block_lines.append(line)
        else:
            blocks.append(_finalize_block(len(blocks), current_block_lines))
            current_block_lines = [line]

    if current_block_lines:
        blocks.append(_finalize_block(len(blocks), current_block_lines))

    return lines, blocks


def _finalize_block(block_idx: int, block_lines: List[Dict[str, Any]]) -> Dict[str, Any]:
    x1 = min(l["bbox"]["x"] for l in block_lines)
    y1 = min(l["bbox"]["y"] for l in block_lines)
    x2 = max(l["bbox"]["x"] + l["bbox"]["w"] for l in block_lines)
    y2 = max(l["bbox"]["y"] + l["bbox"]["h"] for l in block_lines)
    avg_conf = float(np.mean([l["confidence"] for l in block_lines]))
    return {
        "block_index": block_idx,
        "text": "\n".join(l["text"] for l in block_lines),
        "confidence": round(avg_conf, 4),
        "bbox": {"x": x1, "y": y1, "w": max(1, x2 - x1), "h": max(1, y2 - y1)},
        "line_indices": [l["line_index"] for l in block_lines],
    }


def run_ocr_on_image(image_path: Path, output_dir: Path) -> Dict[str, Any]:
    """
    Full image pipeline: OpenCV preprocessing + EasyOCR (en+hi) + line/block grouping.
    Returns word tokens, lines, blocks, contrast score, and metadata.
    """
    prep = preprocess_image(image_path, output_dir)
    reader = get_ocr_reader()

    inv_scale = 1.0 / prep["scale"] if prep["scale"] > 0 else 1.0
    words: List[Dict[str, Any]] = []
    ocr_engine = "easyocr"

    if reader is not None:
        # Run EasyOCR on CLAHE-enhanced image; also fallback to color image if enhanced returns almost nothing
        results = reader.readtext(prep["preprocessed_image"], detail=1, paragraph=False)
        if len(results) < 2:
            alt_results = reader.readtext(prep["work_color_image"], detail=1, paragraph=False)
            if len(alt_results) > len(results):
                results = alt_results

        for bbox_pts, text, conf in results:
            cleaned = (text or "").strip()
            if not cleaned:
                continue
            bbox = _polygon_to_bbox(bbox_pts, inv_scale)
            words.extend(_split_into_words(cleaned, bbox, float(conf)))
    else:
        ocr_engine = f"unavailable ({_OCR_LOAD_ERROR})"

    lines, blocks = group_words_into_lines_and_blocks(words)
    full_text = "\n".join(l["text"] for l in lines)

    return {
        "width_px": prep["orig_w"],
        "height_px": prep["orig_h"],
        "contrast_score": prep["contrast_score"],
        "skew_angle": prep["skew_angle"],
        "preprocessed_path": prep["preprocessed_path"],
        "ocr_engine": ocr_engine,
        "words": words,
        "lines": lines,
        "blocks": blocks,
        "full_text": full_text,
    }
