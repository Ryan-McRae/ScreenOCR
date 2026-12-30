"""Add or remove a GNOME keyboard shortcut that runs screen-ocr."""

import ast
import re
import shlex
import subprocess
import sys
from pathlib import Path

DEFAULT_KEYS = "<Super><Shift>t"

# GNOME keeps a list of paths, one per custom shortcut, and the settings of each at its path.
_LIST_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
_LIST_KEY = "custom-keybindings"
_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/screen-ocr/"
_SHORTCUT = f"{_LIST_SCHEMA}.custom-keybinding:{_PATH}"


class ShortcutError(Exception):
    """The keyboard shortcut could not be changed."""


def install_shortcut(keys: str = DEFAULT_KEYS) -> None:
    """Run screen-ocr when the keys are pressed. Replaces our earlier shortcut, if any."""
    # Without a modifier, the shortcut would take over an ordinary typing key.
    if not re.fullmatch(r"(<\w+>)+\w+", keys):
        raise ShortcutError(f"{keys!r} is not a shortcut. Write it like {DEFAULT_KEYS!r}.")

    # Shortcuts do not use the terminal's PATH, so they need the full path of the command.
    command = Path(sys.executable).with_name("screen-ocr")
    if not command.exists():
        raise ShortcutError(f"{command} does not exist. Install the package first.")

    paths = _read_paths()
    _gsettings("set", _SHORTCUT, "name", "Copy text from screen")
    _gsettings("set", _SHORTCUT, "command", shlex.quote(str(command)))
    _gsettings("set", _SHORTCUT, "binding", keys)
    if _PATH not in paths:
        _write_paths([*paths, _PATH])


def remove_shortcut() -> None:
    """Remove our shortcut, and leave any others alone."""
    _write_paths([path for path in _read_paths() if path != _PATH])
    _gsettings("reset-recursively", _SHORTCUT)


def _read_paths() -> list[str]:
    # An empty list is printed with its type in front: "@as []".
    return ast.literal_eval(_gsettings("get", _LIST_SCHEMA, _LIST_KEY).removeprefix("@as "))


def _write_paths(paths: list[str]) -> None:
    _gsettings("set", _LIST_SCHEMA, _LIST_KEY, str(paths))


def _gsettings(*arguments: str) -> str:
    try:
        done = subprocess.run(
            ["gsettings", *arguments], capture_output=True, text=True, check=True, timeout=5
        )
    except FileNotFoundError as error:
        raise ShortcutError("gsettings was not found. Shortcuts need the GNOME desktop.") from error
    except subprocess.CalledProcessError as error:
        raise ShortcutError(f"gsettings failed: {error.stderr.strip()}") from error
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ShortcutError(f"Could not run gsettings: {error}") from error
    return done.stdout.strip()
