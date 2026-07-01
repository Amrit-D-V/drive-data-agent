from __future__ import annotations

from pathlib import Path

import pdfplumber
from docx import Document

from .chunking import chunk_text


def parse_pdf(path: Path, source: str) -> list[dict]:
    chunks = []
    with pdfplumber.open(path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            chunks.extend(chunk_text(text, source=f"{source} p.{page_num}"))
    return chunks


def parse_docx(path: Path, source: str) -> list[dict]:
    doc = Document(path)
    text = "\n".join(p.text for p in doc.paragraphs)
    return chunk_text(text, source=source)


def parse_txt(path: Path, source: str) -> list[dict]:
    text = Path(path).read_text(encoding="utf-8", errors="ignore")
    return chunk_text(text, source=source)
