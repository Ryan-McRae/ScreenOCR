"""The same as the screen-ocr command: python scripts/check_pipeline.py --help"""

import sys

from screen_ocr.cli import main

if __name__ == "__main__":
    sys.exit(main())
