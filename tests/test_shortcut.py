"""Tests for the keyboard shortcut. GNOME's settings are faked, so yours are not changed."""

import pytest

from screen_ocr import shortcut
from screen_ocr.shortcut import ShortcutError

OTHER = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/"


@pytest.fixture
def settings(monkeypatch, tmp_path) -> dict[str, str]:
    """The fake settings, by key. "custom-keybindings" is the list of shortcuts."""
    stored = {"custom-keybindings": "@as []"}

    def gsettings(action: str, schema: str, key: str = "", value: str = "") -> str:
        if action == "set":
            stored[key] = value
        elif action == "reset-recursively":
            for name in ("name", "command", "binding"):
                stored.pop(name, None)
        return stored.get(key, "")

    (tmp_path / "my env").mkdir()
    (tmp_path / "my env" / "screen-ocr").touch()
    monkeypatch.setattr(shortcut.sys, "executable", str(tmp_path / "my env" / "python"))
    monkeypatch.setattr(shortcut, "_gsettings", gsettings)
    return stored


def test_install_adds_one_shortcut_and_keeps_others(settings, tmp_path):
    settings["custom-keybindings"] = str([OTHER])
    shortcut.install_shortcut()
    shortcut.install_shortcut("<Control><Alt>o")
    assert settings["custom-keybindings"] == str([OTHER, shortcut._PATH])
    assert settings["binding"] == "<Control><Alt>o"
    assert settings["command"] == f"'{tmp_path}/my env/screen-ocr'"  # Quoted for the space.


def test_remove_keeps_others(settings):
    settings["custom-keybindings"] = str([OTHER])
    shortcut.install_shortcut()
    shortcut.remove_shortcut()
    assert settings == {"custom-keybindings": str([OTHER])}


@pytest.mark.parametrize("keys", ["t", "", "<Super>", "Super+Shift+T"])
def test_keys_need_a_modifier_and_a_key(settings, keys):
    with pytest.raises(ShortcutError, match="is not a shortcut"):
        shortcut.install_shortcut(keys)
    assert settings == {"custom-keybindings": "@as []"}


def test_missing_command_is_an_error(settings, monkeypatch, tmp_path):
    monkeypatch.setattr(shortcut.sys, "executable", str(tmp_path / "python"))
    with pytest.raises(ShortcutError, match="Install the package"):
        shortcut.install_shortcut()


def test_missing_gsettings_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ShortcutError, match="GNOME"):
        shortcut.remove_shortcut()
