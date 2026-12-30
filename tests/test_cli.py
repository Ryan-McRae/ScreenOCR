"""Tests for the pipeline. The capture is faked, so no desktop is needed."""

from pathlib import Path

import pytest
from PIL import Image

from screen_ocr import cli
from screen_ocr.capture import CaptureCancelled, CaptureResult

SCREENSHOT = Path(__file__).parent / "fixtures" / "Screenshot From 2026-12-30 14-55-21.png"


@pytest.mark.parametrize(
    ("region", "used", "unused"),
    [(True, "capture_region", "capture_screen"), (False, "capture_screen", "capture_region")],
)
def test_reads_text_from_the_requested_capture(monkeypatch, region, used, unused):
    def fake_capture(timeout: float) -> CaptureResult:
        assert timeout == 5
        with Image.open(SCREENSHOT) as source:
            image = source.convert("RGB")
        return CaptureResult(image, image.width, image.height)

    monkeypatch.setattr(cli, used, fake_capture)
    monkeypatch.setattr(cli, unused, lambda timeout: pytest.fail("wrong kind of capture"))

    result = cli.extract_text(region=region, timeout=5)

    assert result.text == "pip-\nmetadata-9rd4\n9930"
    assert result.confidence > 0.9


def test_cancelled_capture_is_not_read(monkeypatch):
    def cancel(timeout: float) -> CaptureResult:
        raise CaptureCancelled

    monkeypatch.setattr(cli, "capture_region", cancel)
    monkeypatch.setattr(cli, "read_text", lambda image: pytest.fail("nothing to read"))
    with pytest.raises(CaptureCancelled):
        cli.extract_text()
