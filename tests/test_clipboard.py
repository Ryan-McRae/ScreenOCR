"""Tests for the clipboard. Fake wl-copy and wl-paste commands stand in for the real one."""

from pathlib import Path

import pytest

from screen_ocr import clipboard
from screen_ocr.clipboard import ClipboardContent, ClipboardError

TEXT_TYPE = "text/plain;charset=utf-8"

# Each fake keeps one file per format in $FAKE_CLIPBOARD, with "/" in the name as "_".
# Like the real wl-copy, the fake leaves a background process holding stderr open.
FAKE_WL_COPY = """#!/bin/sh
rm -f "$FAKE_CLIPBOARD"/*
[ "$1" = "--clear" ] && exit 0
cat > "$FAKE_CLIPBOARD/$(echo "$2" | tr / _)"
sleep 2 &
"""
FAKE_WL_PASTE = """#!/bin/sh
if [ -z "$(ls "$FAKE_CLIPBOARD")" ]; then echo "Nothing is copied" >&2; exit 1; fi
if [ "$1" = "--list-types" ]; then ls "$FAKE_CLIPBOARD" | tr _ /; exit 0; fi
cat "$FAKE_CLIPBOARD/$(echo "$3" | tr / _)"
"""


def install(directory: Path, name: str, script: str) -> None:
    path = directory / name
    path.write_text(script)
    path.chmod(0o755)


@pytest.fixture
def commands(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The directory holding the fake commands, which come first on PATH."""
    directory = tmp_path / "bin"
    directory.mkdir()
    install(directory, "wl-copy", FAKE_WL_COPY)
    install(directory, "wl-paste", FAKE_WL_PASTE)
    monkeypatch.setenv("PATH", f"{directory}:/usr/bin:/bin")
    return directory


@pytest.fixture
def board(commands: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The fake clipboard's storage. It starts out holding some text."""
    directory = tmp_path / "board"
    directory.mkdir()
    monkeypatch.setenv("FAKE_CLIPBOARD", str(directory))
    offer(directory, TEXT_TYPE, b"original")
    return directory


def offer(board: Path, mime_type: str, data: bytes) -> None:
    (board / mime_type.replace("/", "_")).write_bytes(data)


def test_copy_text_keeps_text_exactly(board, monkeypatch):
    # Well under the fake's 2s background process, so waiting for it would fail here.
    monkeypatch.setattr(clipboard, "_TIMEOUT", 1.0)
    text = "  first line\nsecond: café ✓\n"
    assert clipboard.copy_text(text, confidence=0.9, min_confidence=0.5) is True
    assert clipboard.save_clipboard() == ClipboardContent(TEXT_TYPE, text.encode())


@pytest.mark.parametrize("text", ["", "   ", "\n\t\n"])
def test_blank_text_leaves_clipboard_alone(board, text):
    assert clipboard.copy_text(text, confidence=1.0) is False
    assert clipboard.save_clipboard() == ClipboardContent(TEXT_TYPE, b"original")


@pytest.mark.parametrize("confidence", [0.0, 0.49, float("nan")])
def test_low_confidence_leaves_clipboard_alone(board, confidence):
    assert clipboard.copy_text("new", confidence, min_confidence=0.5) is False
    assert clipboard.save_clipboard() == ClipboardContent(TEXT_TYPE, b"original")


def test_confidence_equal_to_minimum_is_copied(board):
    assert clipboard.copy_text("new", confidence=0.5, min_confidence=0.5) is True


def test_restore_brings_back_saved_content(board):
    saved = clipboard.save_clipboard()
    clipboard.restore_clipboard(ClipboardContent("image/png", b"\x89PNG\x00\xff"))
    assert clipboard.save_clipboard() == ClipboardContent("image/png", b"\x89PNG\x00\xff")
    clipboard.restore_clipboard(saved)
    assert clipboard.save_clipboard() == saved


def test_empty_clipboard_round_trips(board):
    clipboard.restore_clipboard(None)
    assert clipboard.save_clipboard() is None


@pytest.mark.parametrize(
    ("offered", "expected"),
    [
        (["text/html", TEXT_TYPE], TEXT_TYPE),
        (["text/html", "image/png"], "image/png"),
        ([TEXT_TYPE, "x-special/gnome-copied-files"], "x-special/gnome-copied-files"),
        (["application/custom"], "application/custom"),
    ],
)
def test_save_picks_the_most_useful_format(board, offered, expected):
    (board / TEXT_TYPE.replace("/", "_")).unlink()
    for mime_type in offered:
        offer(board, mime_type, b"data")
    assert clipboard.save_clipboard() == ClipboardContent(expected, b"data")


def test_missing_commands_are_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ClipboardError, match="wl-clipboard"):
        clipboard.copy_text("new", confidence=1.0)
    with pytest.raises(ClipboardError, match="wl-clipboard"):
        clipboard.save_clipboard()


def test_failing_commands_are_an_error(board, commands):
    for name in ("wl-copy", "wl-paste"):
        install(commands, name, "#!/bin/sh\necho 'no Wayland server' >&2\nexit 1\n")
    with pytest.raises(ClipboardError, match="no Wayland server"):
        clipboard.copy_text("new", confidence=1.0)
    with pytest.raises(ClipboardError, match="no Wayland server"):
        clipboard.save_clipboard()


def test_unresponsive_commands_are_an_error(board, commands, monkeypatch):
    monkeypatch.setattr(clipboard, "_TIMEOUT", 0.1)
    for name in ("wl-copy", "wl-paste"):
        install(commands, name, "#!/bin/sh\nexec sleep 5\n")
    with pytest.raises(ClipboardError, match="timed out"):
        clipboard.copy_text("new", confidence=1.0)
    with pytest.raises(ClipboardError, match="timed out"):
        clipboard.save_clipboard()
