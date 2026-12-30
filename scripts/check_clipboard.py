"""Check the real clipboard on this desktop: python scripts/check_clipboard.py

Your clipboard is put back at the end, but rich text comes back as plain text.
"""

import io
import sys

from PIL import Image

from screen_ocr.clipboard import (
    ClipboardContent,
    ClipboardError,
    copy_text,
    restore_clipboard,
    save_clipboard,
)

TEXT = "ScreenOCR check\nsecond line: café ✓\n"


def report(name: str, passed: bool) -> bool:
    print(f"{'ok  ' if passed else 'FAIL'}  {name}")
    return passed


def run_checks() -> bool:
    results = [report("text is copied", copy_text(TEXT, confidence=0.9, min_confidence=0.5))]
    copied = save_clipboard()
    results.append(report("text reads back exactly", copied and copied.data == TEXT.encode()))
    return all(results)


def main() -> int:
    try:
        original = save_clipboard()
        try:
            passed = run_checks()
        finally:
            restore_clipboard(original)
            # pass
    except ClipboardError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
