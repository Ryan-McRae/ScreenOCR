"""The main pipeline: capture the screen, read its text, and copy it to the clipboard."""

from screen_ocr.capture import DEFAULT_TIMEOUT, capture_region, capture_screen
from screen_ocr.clipboard import copy_text, restore_clipboard, save_clipboard
from screen_ocr.ocr import OCRResult, read_text

DEFAULT_MIN_CONFIDENCE = 0.5


def extract_text(region: bool = True, timeout: float = DEFAULT_TIMEOUT) -> OCRResult:
    """Capture a region the user selects, or every monitor, and read the text in it.

    Raises CaptureCancelled, CaptureError or OCRError.
    """
    capture = capture_region if region else capture_screen
    return read_text(capture(timeout=timeout).image)


def copy_text_from_screen(
    region: bool = True,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[OCRResult, bool]:
    """Capture the screen, read its text and copy it.

    Returns the result, and whether it was copied. Blank or low-confidence text is not
    copied, and the clipboard keeps what it held before.

    Raises CaptureCancelled, CaptureError, OCRError or ClipboardError.
    """
    if not region:
        result = extract_text(region=False, timeout=timeout)
        return result, copy_text(result.text, result.confidence, min_confidence)

    # GNOME's region selector puts the captured image on the clipboard, so remember what
    # was there. A cancelled or failed capture copies nothing, so needs no restoring.
    previous = save_clipboard()
    image = capture_region(timeout=timeout).image
    copied = False
    try:
        result = read_text(image)
        copied = copy_text(result.text, result.confidence, min_confidence)
    finally:
        if not copied:
            restore_clipboard(previous)
    return result, copied
