"""Clipboard access through wl-clipboard (the wl-copy and wl-paste commands)."""

import subprocess
import tempfile
from dataclasses import dataclass

_TIMEOUT = 5.0
_TEXT_TYPE = "text/plain;charset=utf-8"

# The clipboard often offers the same content in several formats, but wl-copy can only
# offer one. When saving, take the first of these that is available. Copied files come
# first because their plain-text version is only a list of paths.
_PREFERRED_TYPES = ("x-special/gnome-copied-files", _TEXT_TYPE, "text/plain", "image/png")


class ClipboardError(Exception):
    """The clipboard could not be read or written."""


@dataclass(frozen=True)
class ClipboardContent:
    """Clipboard data in a single format."""

    mime_type: str
    data: bytes


def copy_text(text: str, confidence: float, min_confidence: float = 0.0) -> bool:
    """Copy text, unless it is blank or its confidence is below the minimum.

    Returns True if the text was copied, or False if the clipboard was left alone.
    """
    if not text.strip():
        return False
    # Written this way round so that a NaN confidence is rejected too.
    if not confidence >= min_confidence:
        return False
    _write(["--type", _TEXT_TYPE], text.encode())
    return True


def save_clipboard() -> ClipboardContent | None:
    """Return the current clipboard, or None if it is empty.

    Only one format is kept, so restoring rich text brings it back as plain text.
    """
    listing = _read(["--list-types"])
    if listing is None:
        return None
    offered = listing.decode().splitlines()
    if not offered:
        return None
    mime_type = next((t for t in _PREFERRED_TYPES if t in offered), offered[0])
    data = _read(["--no-newline", "--type", mime_type])
    return None if data is None else ClipboardContent(mime_type, data)


def restore_clipboard(content: ClipboardContent | None) -> None:
    """Put back what save_clipboard() returned. None clears the clipboard."""
    if content is None:
        _write(["--clear"], b"")
    else:
        _write(["--type", content.mime_type], content.data)


def _read(options: list[str]) -> bytes | None:
    """Run wl-paste and return its output, or None if the clipboard is empty."""
    try:
        done = subprocess.run(["wl-paste", *options], capture_output=True, timeout=_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise _command_failed("wl-paste", error) from error
    if done.returncode == 0:
        return done.stdout
    message = done.stderr.decode(errors="replace").strip()
    if "Nothing is copied" in message:
        return None
    raise ClipboardError(f"wl-paste failed: {message}")


def _write(options: list[str], data: bytes) -> None:
    # wl-copy leaves a background process running to serve the clipboard. It would hold
    # a stderr pipe open and make us wait for it, so errors go to a temporary file.
    with tempfile.TemporaryFile() as errors:
        try:
            done = subprocess.run(
                ["wl-copy", *options],
                input=data,
                stdout=subprocess.DEVNULL,
                stderr=errors,
                timeout=_TIMEOUT,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise _command_failed("wl-copy", error) from error
        if done.returncode != 0:
            errors.seek(0)
            message = errors.read().decode(errors="replace").strip()
            raise ClipboardError(f"wl-copy failed: {message}")


def _command_failed(command: str, error: Exception) -> ClipboardError:
    if isinstance(error, FileNotFoundError):
        return ClipboardError(f"{command} was not found. Install the wl-clipboard package.")
    return ClipboardError(f"Could not run {command}: {error}")
