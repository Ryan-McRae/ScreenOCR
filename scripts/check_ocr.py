"""Print the text found in every fixture image: python scripts/check_ocr.py"""

import sys
from pathlib import Path

from PIL import Image

from screen_ocr.ocr import OCRError, read_text

FIXTURES = Path(__file__).parent.parent / "tests" / "fixtures"
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def main() -> int:
    paths = sorted(p for p in FIXTURES.iterdir() if p.suffix.lower() in IMAGE_TYPES)
    if not paths:
        print(f"error: no images found in {FIXTURES}", file=sys.stderr)
        return 1

    failed = False
    for path in paths:
        print(f"=== {path.name} ===")
        try:
            with Image.open(path) as image:
                result = read_text(image)
        except (OSError, OCRError) as error:
            print(f"error: {error}", file=sys.stderr)
            failed = True
        else:
            print(result.text or "(no text found)")
        print()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
