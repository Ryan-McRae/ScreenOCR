"""Tests for text recognition, using drawn images and the screenshots in fixtures/."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from screen_ocr import ocr
from screen_ocr.ocr import Box, OCRError

FIXTURES = Path(__file__).parent / "fixtures"
LINES = ["Your changes were saved at 14:32.", "Connection refused (error 111)"]


def draw(lines: list[str], size: int, text: str, background: str, margin: int) -> Image.Image:
    font = ImageFont.load_default(size)  # Comes with Pillow, so it is the same everywhere.
    width = int(max(font.getlength(line) for line in lines)) + 2 * margin
    image = Image.new("RGB", (width, int(size * 1.6) * len(lines) + 2 * margin), background)
    for number, line in enumerate(lines):
        position = (margin, margin + number * int(size * 1.6))
        ImageDraw.Draw(image).text(position, line, font=font, fill=text)
    return image


@pytest.mark.parametrize(
    ("lines", "size", "text", "background", "margin"),
    [
        pytest.param(LINES, 18, "#222222", "#ffffff", 16, id="light"),
        pytest.param(LINES, 18, "#dddddd", "#1e1e1e", 16, id="dark"),
        pytest.param(LINES, 12, "#222222", "#ffffff", 16, id="small"),
        pytest.param(LINES[:1], 16, "#222222", "#ffffff", 0, id="tight"),
        pytest.param(LINES[:1], 16, "#dddddd", "#1e1e1e", 0, id="tight-dark"),
    ],
)
def test_reads_text(lines, size, text, background, margin):
    image = draw(lines, size, text, background, margin)

    result = ocr.read_text(image)

    assert result.text == "\n".join(lines)
    assert 0.8 < result.confidence <= 1.0
    for box in result.boxes:
        assert 0 <= box.x < box.x + box.width <= image.width
        assert 0 <= box.y < box.y + box.height <= image.height


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Screenshot From 2026-12-30 14-55-21.png", "pip-\nmetadata-9rd4\n9930"),
        ("Screenshot From 2026-12-30 14-55-35.png", "gdk-pixbuf-\nglycin-\ntmp.1Y7H13"),
        ("Screenshot From 2026-12-30 14-55-47.png", "Optical"),
    ],
)
def test_reads_fixture_screenshots(name, expected):
    with Image.open(FIXTURES / name) as image:
        assert ocr.read_text(image).text == expected


def test_finds_isolated_text_on_a_full_desktop():
    # The long line crosses several tiles. The short one is easily missed in a large image.
    long_line = "The quick brown fox jumps over the lazy dog while engineers review the logs"
    image = Image.new("RGB", (4320, 1350), "#1e1e1e")
    image.paste(draw([long_line], 24, "#dddddd", "#1e1e1e", 0), (300, 400))
    image.paste(draw(["Cancel"], 12, "#dddddd", "#1e1e1e", 0), (3500, 1200))

    result = ocr.read_text(image)

    assert result.text == f"{long_line}\nCancel"
    assert abs(result.boxes[0].x - 300) < 10
    assert abs(result.boxes[1].x - 3500) < 10


@pytest.mark.parametrize("length", [1, 639, 640, 641, 1350, 4320])
def test_tiles_cover_the_image_and_overlap(length):
    spans = ocr._tile_spans(length)
    assert spans[0][0] == 0
    assert spans[-1][1] == length
    assert all(0 < end - start <= ocr._TILE_SIZE for start, end in spans)
    for (_, end), (start, _) in zip(spans, spans[1:], strict=False):
        assert end - start >= ocr._TILE_OVERLAP


@pytest.mark.parametrize("size", [(200, 100), (1, 1)])
def test_image_without_text_gives_empty_result(size):
    result = ocr.read_text(Image.new("RGB", size, "white"))
    assert (result.text, result.confidence, result.boxes) == ("", 0.0, ())


def test_empty_image_is_an_error():
    with pytest.raises(OCRError, match="empty"):
        ocr.read_text(Image.new("RGB", (0, 10)))


def test_pieces_are_joined_in_reading_order(monkeypatch):
    # The two halves of the first row differ slightly in height, as they do in practice.
    boxes = [
        Box("below", 0.5, x=0, y=30, width=50, height=20),
        Box("right", 1.0, x=100, y=0, width=50, height=20),
        Box("left", 1.0, x=0, y=3, width=50, height=18),
    ]
    monkeypatch.setattr(ocr, "_find_boxes", lambda image: boxes)
    result = ocr.read_text(Image.new("RGB", (200, 60)))
    assert result.text == "left right\nbelow"
    assert [box.text for box in result.boxes] == ["left", "right", "below"]
    # Weighted by length: (4 * 1.0 + 5 * 1.0 + 5 * 0.5) / 14
    assert result.confidence == pytest.approx(11.5 / 14)


def test_engine_gets_bgr_pixels():
    pixels = ocr._prepare(Image.new("RGB", (4, 2), (255, 128, 0)))
    assert pixels.shape == (2 + 2 * ocr._PADDING, 4 + 2 * ocr._PADDING, 3)
    assert np.array_equal(pixels[0, 0], [0, 128, 255])


def test_engine_failure_is_an_ocr_error(monkeypatch):
    def broken_engine(pixels, **options):
        raise ValueError("bad model")

    monkeypatch.setattr(ocr, "_load_engine", lambda: broken_engine)
    with pytest.raises(OCRError, match="bad model"):
        ocr.read_text(Image.new("RGB", (10, 10)))
