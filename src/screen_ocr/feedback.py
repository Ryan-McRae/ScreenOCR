"""A small window that flashes green, yellow or red to show how confident the OCR was."""

from dataclasses import dataclass

GREEN_FROM = 0.9
YELLOW_FROM = 0.7

_BLINK_MS = 200  # Slow enough to stay under three flashes a second.
_BLINKS = 2
_SHOW_MS = 1500


class FeedbackError(Exception):
    """The window could not be shown."""


@dataclass(frozen=True)
class Style:
    """The colours of the window."""

    background: str
    text: str


GREEN = Style("#2e7d32", "white")
YELLOW = Style("#fbc02d", "black")
RED = Style("#c62828", "white")


def style_for(confidence: float) -> Style:
    if confidence >= GREEN_FROM:
        return GREEN
    if confidence >= YELLOW_FROM:
        return YELLOW
    return RED


def message_for(confidence: float, copied: bool) -> str:
    """Say the same as the colour in words, for anyone who cannot tell the colours apart."""
    if confidence == 0:
        return "No text found"
    # Rounded down, so that 89.9% is not shown as 90% on a yellow background.
    percent = int(confidence * 100)
    return f"{percent}% confident · {'Copied' if copied else 'Not copied'}"


def flash(confidence: float, copied: bool) -> None:
    """Flash the result on the current monitor, and return once it has closed."""
    _open(style_for(confidence), message_for(confidence, copied))


def flash_error(message: str) -> None:
    """Flash an error, which is the only sign of it when there is no terminal."""
    _open(RED, message)


def _open(style: Style, message: str) -> None:
    try:
        import tkinter
    except ImportError as error:
        raise FeedbackError("tkinter was not found. Install the python3-tk package.") from error
    try:
        _show(tkinter, style, message)
    except tkinter.TclError as error:
        raise FeedbackError(f"Could not show the result: {error}") from error


def _show(tkinter, style: Style, message: str) -> None:
    # Named after the "Xft.dpi" desktop setting, because Tk only lets a program look up
    # settings that start with its own name.
    root = tkinter.Tk(className="Xft")
    try:
        root.withdraw()
        scale = float(root.option_get("dpi", "Dpi") or 96) / 96
        # The desktop centres a splash window on the current monitor and gives it no frame.
        root.attributes("-type", "splash")
        root.attributes("-topmost", True)
        root.focusmodel("passive")  # Leaves the keyboard with the window in use.

        label = tkinter.Label(
            root,
            text=message,
            font=("sans-serif", -18, "bold"),  # Fonts are scaled already, unlike padding.
            padx=round(24 * scale),
            pady=round(14 * scale),
            wraplength=round(500 * scale),
        )
        label.pack()

        def paint(step: int = 0) -> None:
            # Swap the two colours back and forth, ending on the coloured background.
            swapped = step % 2 == 1
            label.configure(
                background=style.text if swapped else style.background,
                foreground=style.background if swapped else style.text,
            )
            if step < 2 * _BLINKS:
                root.after(_BLINK_MS, paint, step + 1)

        paint()
        root.after(_SHOW_MS, root.quit)
        root.deiconify()
        root.mainloop()
    finally:
        root.destroy()
