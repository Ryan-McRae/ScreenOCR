"""The screen-ocr command: capture the screen, read its text, and copy it to the clipboard."""

import argparse
import sys
from importlib.metadata import version

from screen_ocr.capture import (
    DEFAULT_TIMEOUT,
    CaptureCancelled,
    CaptureError,
    capture_region,
    capture_screen,
)
from screen_ocr.clipboard import ClipboardError, copy_text, restore_clipboard, save_clipboard
from screen_ocr.feedback import FeedbackError, flash, flash_error
from screen_ocr.ocr import OCRError, OCRResult, read_text
from screen_ocr.shortcut import DEFAULT_KEYS, ShortcutError, install_shortcut, remove_shortcut

EXIT_ERROR = 1
EXIT_CANCELLED = 130  # What shells report when a command is interrupted.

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
    dry_run: bool = False,
) -> tuple[OCRResult, bool]:
    """Capture the screen, read its text and copy it.

    Returns the result, and whether it was copied. Blank or low-confidence text is not
    copied, and the clipboard keeps what it held before. A dry run never copies.

    Raises CaptureCancelled, CaptureError, OCRError or ClipboardError.
    """
    if not region:
        result = extract_text(region=False, timeout=timeout)
        if dry_run:
            return result, False
        return result, copy_text(result.text, result.confidence, min_confidence)

    # GNOME's region selector puts the captured image on the clipboard, so remember what
    # was there. A cancelled or failed capture copies nothing, so needs no restoring.
    previous = save_clipboard()
    image = capture_region(timeout=timeout).image
    copied = False
    try:
        result = read_text(image)
        if not dry_run:
            copied = copy_text(result.text, result.confidence, min_confidence)
    finally:
        if not copied:
            restore_clipboard(previous)
    return result, copied


def main(arguments: list[str] | None = None) -> int:
    """Run the command and return its exit code."""
    options = _parse(arguments)
    if options.install_shortcut or options.remove_shortcut:
        return _change_shortcut(options.install_shortcut)

    try:
        result, copied = copy_text_from_screen(
            region=not options.screen,
            min_confidence=options.min_confidence,
            dry_run=options.dry_run,
        )
    except CaptureCancelled as cancelled:
        print(cancelled, file=sys.stderr)
        return EXIT_CANCELLED
    except (CaptureError, OCRError, ClipboardError) as error:
        print(f"error: {error}", file=sys.stderr)
        if not options.no_flash:
            _try_to_show(flash_error, str(error))
        return EXIT_ERROR

    # Only the text goes to standard output, so that it can be piped to other commands.
    if result.text:
        print(result.text, flush=True)
    outcome = "copied" if copied else "not copied, so your clipboard is unchanged"
    print(f"confidence {result.confidence:.0%}, {outcome}", file=sys.stderr)
    if not options.no_flash:
        _try_to_show(flash, result.confidence, copied)
    return 0


def _parse(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="screen-ocr", description="Copy the text in part of the screen to the clipboard."
    )
    area = parser.add_mutually_exclusive_group()
    area.add_argument("--region", action="store_true", help="select an area (the default)")
    area.add_argument("--screen", action="store_true", help="read every monitor")
    parser.add_argument("--dry-run", action="store_true", help="print the text without copying it")
    parser.add_argument(
        "--min-confidence",
        type=_fraction,
        default=DEFAULT_MIN_CONFIDENCE,
        metavar="NUMBER",
        help="only copy text with at least this confidence, from 0 to 1 (default: %(default)s)",
    )
    parser.add_argument("--no-flash", action="store_true", help="do not show the result window")
    shortcut = parser.add_mutually_exclusive_group()
    shortcut.add_argument(
        "--install-shortcut",
        nargs="?",
        const=DEFAULT_KEYS,
        metavar="KEYS",
        help=f"add a GNOME keyboard shortcut, then exit (default: {DEFAULT_KEYS})",
    )
    shortcut.add_argument(
        "--remove-shortcut", action="store_true", help="remove the keyboard shortcut, then exit"
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('screen-ocr-clipboard')}"
    )
    return parser.parse_args(arguments)


def _fraction(text: str) -> float:
    number = float(text)
    if not 0 <= number <= 1:
        raise argparse.ArgumentTypeError("must be from 0 to 1")
    return number


def _change_shortcut(keys: str | None) -> int:
    try:
        if keys:
            install_shortcut(keys)
            print(f"Press {keys} to copy text from the screen.")
        else:
            remove_shortcut()
            print("Shortcut removed.")
    except ShortcutError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR
    return 0


def _try_to_show(show, *details) -> None:
    """Show a window. Failing to is only a warning, because the real work is done."""
    try:
        show(*details)
    except FeedbackError as error:
        print(f"warning: {error}", file=sys.stderr)
