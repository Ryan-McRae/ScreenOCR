"""Screen capture through the XDG desktop portal.

Wayland does not let ordinary programs read the screen directly. Instead we ask the
desktop portal over D-Bus, the desktop takes the screenshot, and we get back a file.
"""

import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from jeepney import DBusAddress, DBusErrorResponse, MatchRule, message_bus, new_method_call
from jeepney.io.blocking import DBusConnection, Proxy, open_dbus_connection
from jeepney.wrappers import unwrap_msg
from PIL import Image

DEFAULT_TIMEOUT = 60.0
_CALL_TIMEOUT = 10.0  # For D-Bus calls that do not wait on the user.

_PORTAL_BUS = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_REQUEST_INTERFACE = "org.freedesktop.portal.Request"
_SCREENSHOT = DBusAddress(_PORTAL_PATH, _PORTAL_BUS, "org.freedesktop.portal.Screenshot")

# Response codes defined by the portal's Request interface.
_RESPONSE_SUCCESS = 0
_RESPONSE_CANCELLED = 1


class CaptureError(Exception):
    """The screen could not be captured."""


class CaptureCancelled(Exception):
    """The user dismissed the capture. This is not a failure."""


@dataclass(frozen=True)
class Region:
    """A rectangle in image pixels."""

    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class CaptureResult:
    """A captured RGB image. Width and height are in image pixels.

    ``scale_factor`` and ``region`` are None when the backend does not report them.
    The portal reports neither, so they are always None for now.
    """

    image: Image.Image
    width: int
    height: int
    scale_factor: float | None = None
    region: Region | None = None


def capture_screen(timeout: float = DEFAULT_TIMEOUT) -> CaptureResult:
    """Capture every monitor as one image."""
    return _capture(interactive=False, timeout=timeout)


def capture_region(timeout: float = DEFAULT_TIMEOUT) -> CaptureResult:
    """Open the desktop's own screenshot UI and capture what the user selects.

    On GNOME this UI also copies the image to the clipboard, replacing what was there.
    """
    return _capture(interactive=True, timeout=timeout)


def _capture(interactive: bool, timeout: float) -> CaptureResult:
    code, results = _request_screenshot(interactive, timeout)
    if code == _RESPONSE_CANCELLED:
        raise CaptureCancelled("Screen capture was cancelled")
    if code != _RESPONSE_SUCCESS:
        raise CaptureError(
            f"The desktop refused the screenshot (code {code}). "
            "Check the screenshot permission in your system settings."
        )

    path = _path_from_results(results)
    image = _load_image(path)
    _delete_screenshot(path)
    return CaptureResult(image=image, width=image.width, height=image.height)


def _request_screenshot(interactive: bool, timeout: float) -> tuple[int, dict[str, Any]]:
    """Ask the portal for a screenshot and return its response code and results."""
    try:
        with open_dbus_connection() as connection:
            return _exchange(connection, interactive, timeout)
    except TimeoutError as error:
        raise CaptureError("Timed out waiting for the screenshot") from error
    except DBusErrorResponse as error:
        raise CaptureError(f"The desktop portal rejected the request: {error}") from error
    except (OSError, KeyError, RuntimeError) as error:
        raise CaptureError(f"Could not reach the desktop portal: {error}") from error


def _exchange(
    connection: DBusConnection, interactive: bool, timeout: float
) -> tuple[int, dict[str, Any]]:
    # The answer arrives later, as a signal on a path we can work out in advance.
    # Subscribing before we make the call means a fast answer cannot be missed.
    token = f"screen_ocr_{secrets.token_hex(8)}"
    sender = connection.unique_name.removeprefix(":").replace(".", "_")
    request_path = f"{_PORTAL_PATH}/request/{sender}/{token}"
    rule = MatchRule(
        type="signal", interface=_REQUEST_INTERFACE, member="Response", path=request_path
    )
    Proxy(message_bus, connection, timeout=_CALL_TIMEOUT).AddMatch(rule)

    options = {"handle_token": ("s", token), "interactive": ("b", interactive)}
    call = new_method_call(_SCREENSHOT, "Screenshot", "sa{sv}", ("", options))
    with connection.filter(rule) as responses:
        unwrap_msg(connection.send_and_get_reply(call, timeout=_CALL_TIMEOUT))
        try:
            response = connection.recv_until_filtered(responses, timeout=timeout)
        except TimeoutError:
            # Dismiss the dialog so that it does not stay open after we give up.
            request = DBusAddress(request_path, _PORTAL_BUS, _REQUEST_INTERFACE)
            connection.send_message(new_method_call(request, "Close"))
            raise
    code, results = response.body
    return code, results


def _path_from_results(results: dict[str, Any]) -> Path:
    # D-Bus variants arrive as (type signature, value) pairs.
    _, uri = results.get("uri", ("s", ""))
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        raise CaptureError(f"The desktop portal returned no usable file: {uri!r}")
    return Path(unquote(parsed.path))


def _load_image(path: Path) -> Image.Image:
    """Read the whole screenshot into memory as RGB, so the file can be deleted."""
    try:
        with Image.open(path) as source:
            image = source.convert("RGB")
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise CaptureError(f"Could not read the screenshot at {path}: {error}") from error
    if image.width == 0 or image.height == 0:
        raise CaptureError("The captured area is empty")
    return image


def _delete_screenshot(path: Path) -> None:
    """Delete the file this capture created, and nothing else."""
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise CaptureError(f"Could not delete the screenshot at {path}: {error}") from error
