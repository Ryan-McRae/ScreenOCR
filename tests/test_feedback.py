"""Tests for the confidence window. They never open it, so no desktop is needed."""

import sys

import pytest

from screen_ocr import feedback
from screen_ocr.feedback import GREEN, RED, YELLOW, FeedbackError


@pytest.mark.parametrize(
    ("confidence", "style"),
    [(1.0, GREEN), (0.9, GREEN), (0.899, YELLOW), (0.7, YELLOW), (0.699, RED), (0.0, RED)],
)
def test_colour_follows_confidence(confidence, style):
    assert feedback.style_for(confidence) == style


@pytest.mark.parametrize(
    ("confidence", "copied", "message"),
    [
        (0.97, True, "97% confident · Copied"),
        (0.899, False, "89% confident · Not copied"),
        (0.0, False, "No text found"),
    ],
)
def test_message_says_what_happened(confidence, copied, message):
    assert feedback.message_for(confidence, copied) == message


def test_missing_display_is_an_error(monkeypatch):
    pytest.importorskip("tkinter")
    monkeypatch.delenv("DISPLAY", raising=False)
    with pytest.raises(FeedbackError, match="Could not show"):
        feedback.flash(0.9, copied=True)


def test_missing_tkinter_is_an_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "tkinter", None)
    with pytest.raises(FeedbackError, match="python3-tk"):
        feedback.flash(0.9, copied=True)
