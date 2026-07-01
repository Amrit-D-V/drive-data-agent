from __future__ import annotations

from pathlib import Path
from typing import Any

from . import images, slides, tabular, text_docs

_TABLE_EXT = {".csv": tabular.parse_csv, ".xlsx": tabular.parse_excel, ".xls": tabular.parse_excel,
              ".json": tabular.parse_json}
_TEXT_EXT = {".pdf": text_docs.parse_pdf, ".docx": text_docs.parse_docx, ".txt": text_docs.parse_txt,
             ".pptx": slides.parse_pptx, ".png": images.parse_image, ".jpg": images.parse_image,
             ".jpeg": images.parse_image}


def parse(path: Path, name: str) -> tuple[str, Any]:
    ext = path.suffix.lower()
    if ext in _TABLE_EXT:
        return "table", _TABLE_EXT[ext](path)
    if ext in _TEXT_EXT:
        return "text", _TEXT_EXT[ext](path, name)
    raise ValueError(f"Unsupported file type: {ext} ({name})")
