# AGENTS.md

Guidelines for coding agents working on **ScreenOCR Clipboard**.

## Project Principles

- **Hands-on learning first:** Favor clear, readable Python over clever abstractions. Keep diffs small and focused on one module at a time.
- **No Docker assumptions:** This is a host-native Python package configured via `pyproject.toml` (`src/` layout). Do not reintroduce Dockerfiles or container orchestration.
- **Strict module boundaries:** Keep display capture, OCR inference, clipboard writes, and CLI orchestration decoupled.

## Architecture & Contracts

Define and preserve explicit dataclasses and typed exceptions before adding backends:

- **Capture (`screen_ocr.capture`):**
  - Exceptions: `CaptureCancelled`, `CaptureError`
  - Output: `CaptureResult(image, width, height, scale_factor, region)`
- **OCR (`screen_ocr.ocr`):**
  - Exceptions: `OCRError`
  - Output: `OCRResult(text, confidence, boxes)`
  - Cache model weights under `~/.cache/screen-ocr/` (or configurable env var); do not download silently inside per-request loops if avoidable.
- **Clipboard (`screen_ocr.clipboard`):**
  - Exceptions: `ClipboardError`
  - Guard against overwriting existing clipboard data when text is empty or below `--min-confidence`.
- **CLI (`screen_ocr.cli`):**
  - Support `--dry-run`, `--region`, and `--min-confidence`.
  - Return non-zero exit codes on errors and a clean, distinct code on user-cancelled selection.

## Workflow & Verification

1. **Plan before editing:** State which files will change and why before writing code.
2. **Test without a live desktop:** `tests/test_ocr.py` must run deterministically against static images in `tests/fixtures/` (dark mode, small UI fonts, multi-line crops).
3. **Respect scaling & ROI edge cases:** Account for zero-area drags, fractional DPI scaling, and optional padding borders around tight crops.
4. **Check formatting & types:** Keep type annotations current and run `ruff` / `pytest` when dev dependencies are installed.
5. **Document trade-offs:** Briefly explain any preprocessing choices (upscaling, grayscale, padding) or backend swaps in your summary.