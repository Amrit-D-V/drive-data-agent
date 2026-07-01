from __future__ import annotations

from pathlib import Path

import pytesseract
from PIL import Image

from .chunking import chunk_text


def parse_image(path: Path, source: str) -> list[dict]:
    text = pytesseract.image_to_string(Image.open(path))
    return chunk_text(text, source=source, chunk_words=1000)
