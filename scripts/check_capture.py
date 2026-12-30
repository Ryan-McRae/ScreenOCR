"""Try a real capture on this desktop: python scripts/check_capture.py screen|region OUTPUT.png"""

import argparse
import sys
from pathlib import Path

from screen_ocr.capture import CaptureCancelled, CaptureError, capture_region, capture_screen


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture the screen and print its metadata.")
    parser.add_argument("mode", choices=["screen", "region"])
    parser.add_argument("output", type=Path, help="where to save the PNG (must not exist yet)")
    parser.add_argument("--timeout", type=float, default=60.0, help="seconds to wait")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"{args.output} already exists")

    capture = capture_screen if args.mode == "screen" else capture_region
    try:
        result = capture(timeout=args.timeout)
    except CaptureCancelled as cancelled:
        print(cancelled)
        return 130
    except CaptureError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    result.image.save(args.output, format="PNG")
    print(f"saved:  {args.output}")
    print(f"size:   {result.width}x{result.height} pixels")
    print(f"scale:  {result.scale_factor}")
    print(f"region: {result.region}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
