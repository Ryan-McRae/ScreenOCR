# ScreenOCR Clipboard

A Python-based screen-capture and OCR utility that extracts text from non-copyable UI regions (full screen or interactive drag-to-select ROI) and copies the result to the system clipboard. Packaged with `pyproject.toml` for hands-on learning and agent-assisted development.

## Goals & Learning Scope

- **Primary workflow:** Capture a screenshot or drag-select a region, run ML-based OCR, and copy the extracted text to the clipboard.
- **Architecture:** Modular `src/` package with explicit boundaries between capture, OCR inference, and clipboard output—no container overhead.
- **Hands-on learning:** Practice `pyproject.toml` packaging, console entrypoints, deterministic fixture evaluation, and small, reviewable agent diffs.

## Architecture

```text
[CLI / Desktop Hotkey]
        │
        ▼
   cli.py (orchestration, exit codes, logging)
    ├──▶ capture.py   ──▶ Host display capture / ROI selector (XDG desktop portal)
    ├──▶ ocr.py       ──▶ Preprocessing + ML OCR engine (RapidOCR)
    ├──▶ clipboard.py ──▶ System clipboard writer (wl-clipboard)
    └──▶ feedback.py  ──▶ Window that flashes green / yellow / red for confidence (tkinter)
```

### Data Flow & Contracts

1. **Capture (`capture.py`):** Produces a normalized image buffer plus metadata (dimensions, scale factor, optional ROI box) or raises a typed `CaptureCancelled` / `CaptureError`. The portal works on Wayland desktops such as GNOME, but does not report the scale factor or ROI position, so both are `None`. On GNOME, selecting a region also copies the image to the clipboard.
2. **OCR (`ocr.py`):** Pads the image, doubles small captures, searches large ones in tiles, and returns an `OCRResult(text, confidence, boxes)`. RapidOCR's weights are installed with its package, so nothing is downloaded at run time.
3. **Clipboard (`clipboard.py`):** Writes non-empty text to the host clipboard via an OS adapter; guards against empty/low-confidence output so you don't overwrite good clipboard contents. Needs the `wl-clipboard` package. It can also save and restore the clipboard, because GNOME's region selector replaces it with the image. Restored rich text comes back as plain text.
4. **CLI (`cli.py`):** Wires the pipeline, handles cancellation cleanly, and exposes flags like `--region`, `--dry-run`, and `--min-confidence`.

## Project Layout

```text
screen-ocr-clipboard/
├── pyproject.toml
├── README.md
├── AGENTS.md                  # Coding-agent guardrails & conventions
├── docs/
│   └── ci-cd.md               # How to set up CI and releases
├── src/
│   └── screen_ocr/
│       ├── __init__.py
│       ├── cli.py             # Console entrypoint (`screen-ocr`)
│       ├── capture.py         # Screenshot & ROI selection adapters
│       ├── ocr.py             # Model loading, preprocessing, inference
│       ├── clipboard.py       # Clipboard adapters
│       ├── feedback.py        # Confidence window
│       └── shortcut.py        # GNOME keyboard shortcut
├── tests/
│   ├── fixtures/              # Sample screenshots (dark mode, dense UI, small ROI)
│   ├── test_capture.py
│   ├── test_cli.py
│   ├── test_clipboard.py
│   ├── test_feedback.py
│   ├── test_ocr.py
│   └── test_shortcut.py
└── scripts/
    ├── check_capture.py       # Manual capture check on a live desktop
    ├── check_clipboard.py     # Manual clipboard check on a live desktop
    ├── check_ocr.py           # Print the text found in each fixture
    ├── check_pipeline.py      # Same as the `screen-ocr` command
    └── benchmark.py           # Latency & character-error-rate checks
```

## Usage

Needs Ubuntu or another Linux desktop with Wayland, plus `wl-clipboard` and `python3-tk`. The keyboard shortcut needs GNOME.

```bash
screen-ocr                     # Select an area and copy its text
screen-ocr --screen            # Read every monitor
screen-ocr --dry-run           # Print the text without copying it
screen-ocr --min-confidence 0.9
screen-ocr --install-shortcut  # Run it with Super+Shift+T from now on
screen-ocr --remove-shortcut
```

To use other keys: `screen-ocr --install-shortcut "<Control><Alt>o"`. The shortcut runs the copy of `screen-ocr` that installed it, so run this again after moving or reinstalling it.

Exit codes: 0 when the screen was read, even if there was no usable text to copy; 1 on errors; 2 for invalid options; 130 when the selection is cancelled.

## Installation & Development

```bash
# Editable dev install (with uv)
uv sync --extra dev

# Or standard venv + pip
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Global CLI shim (isolated)
uv tool install .
# or: pipx install .
```

Try a live capture (`screen` or `region`):

```bash
python scripts/check_capture.py region /tmp/region.png
```

Check the live clipboard (yours is put back afterwards, as plain text if it was rich text):

```bash
python scripts/check_clipboard.py
```

Verify from outside the repo:

```bash
cd ~ && screen-ocr --help
```

To test, package and release with GitHub Actions, see [docs/ci-cd.md](docs/ci-cd.md).

## Coding Agent Guidelines

1. **One module per task:** Request small, reviewable diffs (e.g., `ocr.py` + unit tests) rather than full-repo generation.
2. **Explicit contracts first:** Lock input/output dataclasses and typed exceptions before wiring OS adapters.
3. **Reproducible dependencies:** Pin versions/lockfiles; keep model downloads out of per-request hot paths.
4. **Fixture-driven checks:** Validate dark-mode UI, fractional DPI crops, and multi-line text in `tests/fixtures/`.
5. **Document trade-offs:** Have the agent explain preprocessing choices (padding, upscaling, backend selection).

## Milestones

- [x] **M1 — Capture Verification:** Implement `capture.py` and verify full-screen, ROI/region selection, cancellation handling, and DPI scaling on the host display server.
- [x] **M2 — Clipboard Verification:** Implement `clipboard.py` and verify clipboard writes plus guards against empty or accidental overwrites.
- [x] **M3 — OCR Verification:** Implement `ocr.py` and evaluate latency/accuracy against `tests/fixtures/` (dark mode, small fonts, padded crops).
- [x] **M4 — Capture → OCR:** Connect `capture.py` into `ocr.py` and inspect extracted text + confidence scores before touching the clipboard.
- [x] **M5 — OCR → Clipboard:** Wire OCR outputs into `clipboard.py` with confidence filtering and formatting rules.
- [ ] **M6 — End-to-End Loop & Packaging:** Complete the `capture → ocr → clipboard` CLI flow, verify `pyproject.toml` console script installation from outside the repo, and add a desktop shortcut.