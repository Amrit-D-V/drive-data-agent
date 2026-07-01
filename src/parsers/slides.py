from __future__ import annotations

from pathlib import Path

from pptx import Presentation

from .chunking import chunk_text


def parse_pptx(path: Path, source: str) -> list[dict]:
    prs = Presentation(path)
    chunks = []
    for slide_num, slide in enumerate(prs.slides, start=1):
        texts = [
            shape.text_frame.text
            for shape in slide.shapes
            if shape.has_text_frame and shape.text_frame.text.strip()
        ]
        if texts:
            chunks.extend(chunk_text("\n".join(texts), source=f"{source} slide {slide_num}"))
    return chunks
