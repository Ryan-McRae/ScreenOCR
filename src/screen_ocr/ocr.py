"""Text recognition with RapidOCR.

Large images are searched for text in tiles, then each line is read from the full image.
Everything specific to RapidOCR is in _load_engine(), _detect() and _recognize(). To use
another model, replace those three.
"""

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np
from PIL import Image

# The detector misses small areas of text in large images, so it is given tiles of at most
# this many pixels per side. In tests, 640 found every isolated 12 px word, while 960 missed
# most of them. The overlap must be taller than a line of text, so that every line is at its
# full height in at least one tile.
_TILE_SIZE = 640
_TILE_OVERLAP = 64

# Short words are easily missed in small captures, so images up to this many pixels on their
# longest side are doubled in size first. Doubling a full screen would be far too slow.
_ENLARGE_UP_TO = 1000

# Pieces of text that score below this are usually icons mistaken for letters.
_MIN_PIECE_SCORE = 0.5

# Text touching the edge of a tight crop is easier to find with some space around it.
_PADDING = 10


class OCRError(Exception):
    """The text could not be read because the OCR engine failed."""


@dataclass(frozen=True)
class _Area:
    """A rectangle that contains text, in pixels."""

    left: int
    top: int
    right: int
    bottom: int


@dataclass(frozen=True)
class Box:
    """One piece of text and its position, in image pixels."""

    text: str
    confidence: float
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class OCRResult:
    """The text in an image. Confidence is from 0 to 1, and is 0 if there is no text.

    Boxes are in reading order. Indentation is not kept in the text.
    """

    text: str
    confidence: float
    boxes: tuple[Box, ...]


def read_text(image: Image.Image) -> OCRResult:
    """Read all the text in an image. The first call also loads the model."""
    if image.width == 0 or image.height == 0:
        raise OCRError("The image is empty")

    rows = _group_into_rows(_find_boxes(image))
    boxes = tuple(box for row in rows for box in row)
    text = "\n".join(" ".join(box.text for box in row) for row in rows)
    return OCRResult(text=text, confidence=_average_confidence(boxes), boxes=boxes)


@lru_cache(maxsize=1)
def _load_engine() -> Any:
    """Load RapidOCR once. Its models are installed with it, so nothing is downloaded."""
    try:
        # Imported here because it is slow, and not every command needs it.
        from rapidocr import RapidOCR

        return RapidOCR(
            params={
                "Global.log_level": "error",
                "Global.max_side_len": _TILE_SIZE,
                # This step looks for upside-down text, which screens do not have.
                "Global.use_cls": False,
                # "max" only ever shrinks. The default, "min", enlarges every tile, but
                # _find_boxes() already enlarges the images that need it.
                "Det.limit_type": "max",
                "Det.limit_side_len": _TILE_SIZE,
            }
        )
    except Exception as error:
        raise OCRError(f"Could not load the OCR engine: {error}") from error


def _find_boxes(image: Image.Image) -> list[Box]:
    scale = 2 if max(image.size) <= _ENLARGE_UP_TO else 1
    enlarged = image.convert("RGB").resize(
        (image.width * scale, image.height * scale), Image.Resampling.LANCZOS
    )
    pixels = _prepare(enlarged)
    areas: list[_Area] = []
    for top, bottom in _tile_spans(pixels.shape[0]):
        for left, right in _tile_spans(pixels.shape[1]):
            for found in _detect(pixels[top:bottom, left:right]):
                area = _Area(
                    found.left + left, found.top + top, found.right + left, found.bottom + top
                )
                areas = _add_area(areas, area)

    lines = [pixels[a.top : a.bottom, a.left : a.right] for a in areas]
    boxes = []
    for area, (text, score) in zip(areas, _recognize(lines), strict=True):
        if not text.strip() or score < _MIN_PIECE_SCORE:
            continue
        left, right = (_to_original(x, scale, image.width) for x in (area.left, area.right))
        top, bottom = (_to_original(y, scale, image.height) for y in (area.top, area.bottom))
        boxes.append(Box(text.strip(), score, left, top, right - left, bottom - top))
    return boxes


def _to_original(position: int, scale: int, limit: int) -> int:
    """Undo the padding and enlarging of a position, and keep it inside the image."""
    return min(max(round((position - _PADDING) / scale), 0), limit)


def _tile_spans(length: int) -> list[tuple[int, int]]:
    """Split a length into equal, overlapping (start, end) spans of at most _TILE_SIZE."""
    count = max(1, math.ceil((length - _TILE_OVERLAP) / (_TILE_SIZE - _TILE_OVERLAP)))
    size = math.ceil((length + (count - 1) * _TILE_OVERLAP) / count)
    starts = [i * (size - _TILE_OVERLAP) for i in range(count)]
    return [(start, min(start + size, length)) for start in starts]


def _add_area(areas: list[_Area], new: _Area) -> list[_Area]:
    """Add an area, joining it with any that hold part of the same line from another tile."""
    separate = []
    for area in areas:
        if _same_line_part(area, new):
            new = _Area(
                min(area.left, new.left),
                min(area.top, new.top),
                max(area.right, new.right),
                max(area.bottom, new.bottom),
            )
        else:
            separate.append(area)
    return [*separate, new]


def _same_line_part(a: _Area, b: _Area) -> bool:
    """Whether two areas overlap sideways, and by over half of the shorter one's height."""
    shared_width = min(a.right, b.right) - max(a.left, b.left)
    shared_height = min(a.bottom, b.bottom) - max(a.top, b.top)
    shorter = min(a.bottom - a.top, b.bottom - b.top)
    return shared_width > 0 and shared_height > shorter / 2


def _detect(pixels: np.ndarray) -> list[_Area]:
    """Find where the text is in one tile."""
    engine = _load_engine()
    try:
        output = engine(pixels, use_det=True, use_rec=False)
    except Exception as error:  # RapidOCR has no common base class for its errors.
        raise OCRError(f"The OCR engine failed: {error}") from error
    if output.boxes is None:
        return []

    areas = []
    height, width = pixels.shape[:2]
    for corners in output.boxes:  # Each box is four (x, y) corners.
        left, top = np.floor(corners.min(axis=0)).astype(int).tolist()
        right, bottom = np.ceil(corners.max(axis=0)).astype(int).tolist()
        area = _Area(max(left, 0), max(top, 0), min(right, width), min(bottom, height))
        if area.left < area.right and area.top < area.bottom:
            areas.append(area)
    return areas


def _recognize(lines: list[np.ndarray]) -> list[tuple[str, float]]:
    """Read images of single lines. Returns the text and score of each."""
    if not lines:
        return []
    engine = _load_engine()
    try:
        output = engine.recognize_txt(lines)
    except Exception as error:
        raise OCRError(f"The OCR engine failed: {error}") from error
    return [(text, float(score)) for text, score in zip(output.txts, output.scores, strict=True)]


def _prepare(image: Image.Image) -> np.ndarray:
    """Add a border that continues the edge colours, and convert to RapidOCR's BGR order."""
    pixels = np.asarray(image.convert("RGB"))
    border = ((_PADDING, _PADDING), (_PADDING, _PADDING), (0, 0))
    return np.pad(pixels, border, mode="edge")[:, :, ::-1]


def _group_into_rows(boxes: list[Box]) -> list[list[Box]]:
    """Sort boxes into rows from top to bottom, each from left to right."""
    rows: list[list[Box]] = []
    for box in sorted(boxes, key=_middle):
        # A box joins the row above if their middles are within half a line of each other.
        if rows:
            first = rows[-1][0]
            if _middle(box) - _middle(first) < min(box.height, first.height) / 2:
                rows[-1].append(box)
                continue
        rows.append([box])
    return [sorted(row, key=lambda box: box.x) for row in rows]


def _middle(box: Box) -> float:
    return box.y + box.height / 2


def _average_confidence(boxes: tuple[Box, ...]) -> float:
    """Average the confidence per character, so long lines count for more than short ones."""
    characters = sum(len(box.text) for box in boxes)
    if characters == 0:
        return 0.0
    return sum(box.confidence * len(box.text) for box in boxes) / characters
