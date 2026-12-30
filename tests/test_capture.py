"""Tests for screen capture. The portal is faked, so no desktop is needed."""

from pathlib import Path

import pytest
from PIL import Image

from screen_ocr import capture


@pytest.fixture
def screenshot(tmp_path: Path) -> Path:
    # The space checks that percent-encoded file URIs are decoded.
    path = tmp_path / "Screenshot 1.png"
    Image.new("RGBA", (125, 50), (10, 20, 30, 255)).save(path)
    return path


def fake_portal(monkeypatch: pytest.MonkeyPatch, code: int, uri: str | None = None) -> list[bool]:
    """Make the portal answer with this response. Returns the interactive flags it was sent."""
    calls: list[bool] = []

    def respond(interactive: bool, timeout: float) -> tuple[int, dict]:
        calls.append(interactive)
        return code, {} if uri is None else {"uri": ("s", uri)}

    monkeypatch.setattr(capture, "_request_screenshot", respond)
    return calls


@pytest.mark.parametrize(
    ("function", "interactive"),
    [(capture.capture_screen, False), (capture.capture_region, True)],
)
def test_capture_returns_rgb_image_and_metadata(monkeypatch, screenshot, function, interactive):
    calls = fake_portal(monkeypatch, 0, screenshot.as_uri())

    result = function()

    assert calls == [interactive]
    assert (result.width, result.height) == result.image.size == (125, 50)
    assert result.image.mode == "RGB"
    assert result.image.getpixel((0, 0)) == (10, 20, 30)
    assert result.scale_factor is None
    assert result.region is None


def test_capture_deletes_only_its_own_file(monkeypatch, screenshot):
    other = screenshot.with_name("Screenshot 2.png")
    other.write_bytes(b"keep me")
    fake_portal(monkeypatch, 0, screenshot.as_uri())

    capture.capture_screen()

    assert not screenshot.exists()
    assert other.read_bytes() == b"keep me"


def test_cancel_is_distinct_from_error(monkeypatch):
    fake_portal(monkeypatch, 1)
    with pytest.raises(capture.CaptureCancelled) as caught:
        capture.capture_region()
    assert not isinstance(caught.value, capture.CaptureError)


def test_refused_request_is_an_error(monkeypatch):
    fake_portal(monkeypatch, 2)
    with pytest.raises(capture.CaptureError, match="code 2"):
        capture.capture_screen()


@pytest.mark.parametrize("uri", [None, "https://example.com/shot.png"])
def test_missing_or_remote_uri_is_an_error(monkeypatch, uri):
    fake_portal(monkeypatch, 0, uri)
    with pytest.raises(capture.CaptureError, match="no usable file"):
        capture.capture_screen()


def test_unreadable_image_is_an_error_and_is_kept(monkeypatch, tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"not an image")
    fake_portal(monkeypatch, 0, path.as_uri())
    with pytest.raises(capture.CaptureError, match="Could not read"):
        capture.capture_screen()
    assert path.exists()


def test_missing_file_is_an_error(monkeypatch, tmp_path):
    fake_portal(monkeypatch, 0, (tmp_path / "gone.png").as_uri())
    with pytest.raises(capture.CaptureError, match="Could not read"):
        capture.capture_screen()


def test_zero_area_image_is_an_error(monkeypatch, screenshot):
    monkeypatch.setattr(capture.Image, "open", lambda path: Image.new("RGB", (0, 20)))
    fake_portal(monkeypatch, 0, screenshot.as_uri())
    with pytest.raises(capture.CaptureError, match="empty"):
        capture.capture_region()


def test_missing_session_bus_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", f"unix:path={tmp_path}/no-bus")
    with pytest.raises(capture.CaptureError, match="Could not reach"):
        capture.capture_screen()


def test_timeout_is_an_error(monkeypatch):
    def time_out():
        raise TimeoutError

    monkeypatch.setattr(capture, "open_dbus_connection", time_out)
    with pytest.raises(capture.CaptureError, match="Timed out"):
        capture.capture_screen()
