"""Take a screenshot and print the text in it: python scripts/check_pipeline.py

Select an area when the screenshot tool opens. Add --screen to read every monitor instead.
"""

import argparse
import sys

from screen_ocr.capture import CaptureCancelled, CaptureError
from screen_ocr.cli import extract_text
from screen_ocr.ocr import OCRError


def main() -> int:
    parser = argparse.ArgumentParser(description="Take a screenshot and print the text in it.")
    parser.add_argument("--screen", action="store_true", help="read every monitor")
    args = parser.parse_args()

    try:
        result = extract_text(region=not args.screen)
    except CaptureCancelled as cancelled:
        print(cancelled)
        return 130
    except (CaptureError, OCRError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(result.text or "(no text found)")
    print(f"\nconfidence: {result.confidence:.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
