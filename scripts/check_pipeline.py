"""Take a screenshot and copy the text in it: python scripts/check_pipeline.py

Select an area when the screenshot tool opens, then paste the text anywhere.
Add --screen to read every monitor instead.
"""

import argparse
import sys

from screen_ocr.capture import CaptureCancelled, CaptureError
from screen_ocr.cli import DEFAULT_MIN_CONFIDENCE, copy_text_from_screen
from screen_ocr.clipboard import ClipboardError
from screen_ocr.feedback import FeedbackError, flash
from screen_ocr.ocr import OCRError


def main() -> int:
    parser = argparse.ArgumentParser(description="Take a screenshot and copy the text in it.")
    parser.add_argument("--screen", action="store_true", help="read every monitor")
    parser.add_argument(
        "--min-confidence",
        type=float,
        default=DEFAULT_MIN_CONFIDENCE,
        help="only copy text with at least this confidence, from 0 to 1 (default: %(default)s)",
    )
    args = parser.parse_args()

    try:
        result, copied = copy_text_from_screen(
            region=not args.screen, min_confidence=args.min_confidence
        )
    except CaptureCancelled as cancelled:
        print(cancelled)
        return 130
    except (CaptureError, OCRError, ClipboardError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(result.text or "(no text found)")
    print(f"\nconfidence: {result.confidence:.0%}")
    print("copied to the clipboard" if copied else "not copied, so your clipboard is unchanged")
    try:
        flash(result.confidence, copied)
    except FeedbackError as error:  # The text is already copied, so this is only a warning.
        print(f"warning: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
