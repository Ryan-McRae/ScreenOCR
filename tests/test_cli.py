"""Tests for the pipeline. The capture is faked, so no desktop is needed."""

from pathlib import Path

import pytest
from PIL import Image

from screen_ocr import cli, clipboard
from screen_ocr.capture import CaptureCancelled, CaptureError, CaptureResult
from screen_ocr.feedback import FeedbackError
from screen_ocr.ocr import OCRError, OCRResult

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


class FakeDesktop:
    """Stands in for the screen, the OCR engine and the clipboard."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.clipboard: object = "original"
        self.result = OCRResult("new text", 0.9, ())
        monkeypatch.setattr(cli, "capture_region", self.capture_region)
        monkeypatch.setattr(cli, "capture_screen", self.capture_screen)
        monkeypatch.setattr(cli, "read_text", lambda image: self.result)
        monkeypatch.setattr(cli, "save_clipboard", lambda: self.clipboard)
        monkeypatch.setattr(cli, "restore_clipboard", self.write)
        # The real copy_text() decides what to copy. Only its final write is faked.
        monkeypatch.setattr(clipboard, "_write", lambda options, data: self.write(data.decode()))

    def write(self, content: object) -> None:
        self.clipboard = content

    def capture_region(self, timeout: float) -> CaptureResult:
        self.clipboard = "image"  # As GNOME's selector does.
        return self.capture_screen(timeout)

    def capture_screen(self, timeout: float) -> CaptureResult:
        return CaptureResult(Image.new("RGB", (10, 10)), 10, 10)


@pytest.fixture
def desktop(monkeypatch: pytest.MonkeyPatch) -> FakeDesktop:
    return FakeDesktop(monkeypatch)


@pytest.mark.parametrize("region", [True, False])
def test_text_is_copied(desktop, region):
    assert cli.copy_text_from_screen(region=region) == (desktop.result, True)
    assert desktop.clipboard == "new text"


@pytest.mark.parametrize("region", [True, False])
@pytest.mark.parametrize(("text", "confidence"), [("", 0.0), ("unsure", 0.79)])
def test_unusable_text_leaves_the_original_clipboard(desktop, region, text, confidence):
    desktop.result = OCRResult(text, confidence, ())
    result, copied = cli.copy_text_from_screen(region=region, min_confidence=0.8)
    assert (result.text, copied) == (text, False)
    assert desktop.clipboard == "original"


def test_empty_clipboard_is_emptied_again(desktop):
    desktop.clipboard = None
    desktop.result = OCRResult("", 0.0, ())
    cli.copy_text_from_screen()
    assert desktop.clipboard is None


def test_ocr_failure_restores_the_clipboard(desktop, monkeypatch):
    def fail(image: Image.Image) -> OCRResult:
        raise OCRError("broken")

    monkeypatch.setattr(cli, "read_text", fail)
    with pytest.raises(OCRError, match="broken"):
        cli.copy_text_from_screen()
    assert desktop.clipboard == "original"


def test_dry_run_leaves_the_original_clipboard(desktop):
    for region in (True, False):
        assert cli.copy_text_from_screen(region=region, dry_run=True) == (desktop.result, False)
        assert desktop.clipboard == "original"


def test_cancelling_does_not_touch_the_clipboard(desktop, monkeypatch):
    def cancel(timeout: float) -> CaptureResult:
        raise CaptureCancelled

    monkeypatch.setattr(cli, "capture_region", cancel)
    monkeypatch.setattr(cli, "restore_clipboard", lambda content: pytest.fail("was restored"))
    with pytest.raises(CaptureCancelled):
        cli.copy_text_from_screen()
    assert desktop.clipboard == "original"


@pytest.fixture
def shown(desktop, monkeypatch) -> list:
    """What the result window was asked to show."""
    calls: list = []
    monkeypatch.setattr(cli, "flash", lambda *details: calls.append(details))
    monkeypatch.setattr(cli, "flash_error", lambda *details: calls.append(details))
    return calls


def test_command_prints_only_the_text_to_stdout(desktop, shown, capsys):
    assert cli.main([]) == 0
    output = capsys.readouterr()
    assert output.out == "new text\n"
    assert output.err == "confidence 90%, copied\n"
    assert shown == [(0.9, True)]


def test_command_options_reach_the_pipeline(desktop, shown):
    assert cli.main(["--screen", "--min-confidence", "0.95", "--no-flash"]) == 0
    assert desktop.clipboard == "original"
    assert shown == []


@pytest.mark.parametrize(
    ("raised", "code", "windows"),
    [(CaptureCancelled("cancelled"), 130, []), (CaptureError("no portal"), 1, [("no portal",)])],
)
def test_command_exit_codes(desktop, shown, monkeypatch, raised, code, windows):
    def fail(timeout: float) -> CaptureResult:
        raise raised

    monkeypatch.setattr(cli, "capture_region", fail)
    assert cli.main([]) == code
    assert shown == windows


def test_window_failure_does_not_fail_the_command(desktop, monkeypatch, capsys):
    def fail(*details: object) -> None:
        raise FeedbackError("no display")

    monkeypatch.setattr(cli, "flash", fail)
    assert cli.main([]) == 0
    assert desktop.clipboard == "new text"
    assert "warning: no display" in capsys.readouterr().err


@pytest.mark.parametrize("options", [["--min-confidence", "2"], ["--region", "--screen"]])
def test_invalid_options_are_rejected(options):
    with pytest.raises(SystemExit) as caught:
        cli.main(options)
    assert caught.value.code == 2
