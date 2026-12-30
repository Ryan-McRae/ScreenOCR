"""The main pipeline: capture the screen, then read its text."""

from screen_ocr.capture import DEFAULT_TIMEOUT, capture_region, capture_screen
from screen_ocr.ocr import OCRResult, read_text


def extract_text(region: bool = True, timeout: float = DEFAULT_TIMEOUT) -> OCRResult:
    """Capture a region the user selects, or every monitor, and read the text in it.

    Raises CaptureCancelled, CaptureError or OCRError.
    """
    capture = capture_region if region else capture_screen
    return read_text(capture(timeout=timeout).image)
