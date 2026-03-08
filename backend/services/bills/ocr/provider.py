from __future__ import annotations

import json
import subprocess
from pathlib import Path

from django.conf import settings


class OCRProviderError(RuntimeError):
    pass


_MOCK_TEXT_EXTENSIONS = {".txt", ".csv", ".md"}


def extract_text(image_path: str | Path) -> str:
    path = Path(image_path)
    provider = settings.OCR_PROVIDER

    if provider == "mock":
        return _extract_text_mock(path)
    if provider == "tesseract_js":
        return _extract_text_tesseract_js(path)

    raise OCRProviderError(f"Unsupported OCR_PROVIDER value: {provider}")


def _extract_text_mock(path: Path) -> str:
    if not path.exists():
        raise OCRProviderError(f"OCR source file does not exist: {path}")
    if path.suffix.lower() not in _MOCK_TEXT_EXTENSIONS:
        raise OCRProviderError(
            "OCR_PROVIDER=mock only supports text fixtures (.txt/.csv/.md). "
            "Set OCR_PROVIDER=tesseract_js for image receipts."
        )

    try:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError as exc:
        raise OCRProviderError(f"Unable to read OCR source file: {path}") from exc


def _extract_text_tesseract_js(path: Path) -> str:
    if not path.exists():
        raise OCRProviderError(f"OCR source file does not exist: {path}")

    runner = Path(__file__).resolve().with_name("tesseract_runner.mjs")
    command = [
        settings.OCR_NODE_BINARY,
        str(runner),
        str(path),
        settings.OCR_TESSERACT_LANG,
    ]

    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=settings.OCR_TIMEOUT_SECONDS,
        )
    except FileNotFoundError as exc:
        raise OCRProviderError(
            f"Node runtime not found: {settings.OCR_NODE_BINARY}. "
            "Install Node.js and npm install in backend/."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise OCRProviderError("tesseract.js OCR timed out.") from exc

    if completed.returncode != 0:
        stderr = (completed.stderr or "").strip()
        raise OCRProviderError(f"tesseract.js OCR failed: {stderr or 'unknown error'}")

    try:
        payload = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise OCRProviderError("tesseract.js runner returned invalid JSON.") from exc

    text = payload.get("text")
    if text is None:
        raise OCRProviderError("tesseract.js runner did not return OCR text.")
    return str(text).strip()
