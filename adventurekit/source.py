"""adventurekit.source — stage 1a: any source file to page-addressed text.

A PDF is read page by page, and every later stage inherits those page numbers.
That is the whole reason this stage exists separately: provenance ("which
printed page did this fact come from") is cheap when the text arrives already
divided, and impossible to reconstruct afterwards from one long string.

Markdown, text and HTML sources have no pages. They get one page whose number is
absent, and every fact extracted from them carries a heading instead. The IR
records absence as absence, so a provenance with no pages is honest about it.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import ir

PDF_SUFFIXES = {".pdf"}
TEXT_SUFFIXES = {".md", ".markdown", ".txt"}
HTML_SUFFIXES = {".html", ".htm"}


class SourceError(RuntimeError):
    """The source could not be read at all."""


@dataclass(frozen=True)
class Page:
    """One page of the source. `number` is absent for a pageless source."""

    number: int | None
    text: str

    def to_dict(self) -> dict:
        out = {"text": self.text}
        if self.number is not None:
            out["number"] = self.number
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "Page":
        return cls(number=data.get("number"), text=data.get("text", ""))


@dataclass(frozen=True)
class Source:
    """The normalised source: pages, a markdown rendering, and a fingerprint."""

    path: Path
    kind: str
    sha256: str
    pages: tuple[Page, ...]
    markdown: str
    title: str | None = None

    @property
    def char_count(self) -> int:
        return sum(len(p.text) for p in self.pages)

    def info(self) -> ir.SourceInfo:
        return ir.SourceInfo(
            path=str(self.path),
            sha256=self.sha256,
            pages=len(self.pages),
            kind=self.kind,
        )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_pdf(path: Path) -> tuple[list[Page], str | None]:
    """Per-page text with PyMuPDF, which is the only PDF reader installed here.

    A page with no extractable text (a scanned page, or a full-page image) comes
    back empty and is kept as an empty page rather than dropped, so page numbers
    stay true to the printed book.
    """
    try:
        import pymupdf  # type: ignore
    except ImportError as err:  # pragma: no cover - depends on the host
        raise SourceError(
            "reading a PDF needs PyMuPDF: python3 -m pip install --user pymupdf"
        ) from err

    pages: list[Page] = []
    title: str | None = None
    try:
        document = pymupdf.open(path)
    except Exception as err:  # pymupdf raises its own error types
        raise SourceError(f"could not open {path}: {err}") from err
    try:
        meta_title = (document.metadata or {}).get("title") or ""
        if meta_title.strip():
            title = meta_title.strip()
        for index, page in enumerate(document, start=1):
            pages.append(Page(number=index, text=page.get_text("text").strip()))
    finally:
        document.close()
    return pages, title


def markitdown_text(path: Path) -> str | None:
    """The MarkItDown rendering, when the CLI is on this machine.

    MarkItDown recovers structure (headings, lists, tables) better than a plain
    text dump for non-PDF sources. It is optional: when it is missing, the
    reader below still produces usable text and the caller is told which path
    was taken.
    """
    exe = shutil.which("markitdown") or str(Path.home() / ".local/bin/markitdown")
    if not Path(exe).exists():
        return None
    proc = subprocess.run([exe, str(path)], capture_output=True, text=True, timeout=900)
    if proc.returncode != 0:
        return None
    return proc.stdout


def read_pageless(path: Path, text: str) -> list[Page]:
    """Split a pageless source on form feeds or blank-line runs, keeping order."""
    chunks = [c.strip() for c in re.split(r"\n\s*\n\s*\n", text) if c.strip()]
    if not chunks:
        chunks = [text]
    return [Page(number=None, text=chunk) for chunk in chunks]


def read(path: Path) -> Source:
    """Read any supported source into pages plus a markdown rendering."""
    path = Path(path).expanduser().resolve()
    if not path.exists():
        raise SourceError(f"no such file: {path}")

    suffix = path.suffix.lower()
    if suffix in PDF_SUFFIXES:
        pages, title = read_pdf(path)
        markdown = "\n\n".join(
            (f"<!-- page {p.number} -->\n\n{p.text}" if p.number else p.text) for p in pages
        )
        kind = "pdf"
    elif suffix in TEXT_SUFFIXES:
        raw = path.read_text(encoding="utf-8", errors="replace")
        pages = read_pageless(path, raw)
        markdown = raw
        kind = "markdown" if suffix in {".md", ".markdown"} else "text"
        title = _first_heading(raw)
    elif suffix in HTML_SUFFIXES:
        raw = path.read_text(encoding="utf-8", errors="replace")
        rendered = markitdown_text(path)
        text = rendered if rendered else html.unescape(re.sub(r"<[^>]+>", " ", raw))
        pages = read_pageless(path, text)
        markdown = text
        kind = "html"
        title = _first_heading(text)
    else:
        rendered = markitdown_text(path)
        if not rendered:
            raise SourceError(
                f"cannot read {suffix or 'a file with no suffix'}: "
                "supported are .pdf, .md, .txt, .html, or anything MarkItDown handles"
            )
        pages = read_pageless(path, rendered)
        markdown = rendered
        kind = suffix.lstrip(".") or "unknown"
        title = _first_heading(rendered)

    if not pages or all(not p.text for p in pages):
        raise SourceError(
            f"{path} produced no text: it is a scan or an image-only PDF, which this "
            "pipeline does not read. Run OCR over it first, then ingest the result."
        )

    return Source(
        path=path,
        kind=kind,
        sha256=sha256_file(path),
        pages=tuple(pages),
        markdown=markdown,
        title=title,
    )


def _first_heading(text: str) -> str | None:
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            return line.lstrip("#").strip() or None
        if line:
            return line[:120]
    return None


def write(source: Source, out_dir: Path) -> dict[str, str]:
    """Write the stage artifacts. Returns the paths written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    pages_path = out_dir / "pages.json"
    md_path = out_dir / "source.md"
    meta_path = out_dir / "source.json"

    pages_path.write_text(
        json.dumps([p.to_dict() for p in source.pages], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(source.markdown, encoding="utf-8")
    meta_path.write_text(
        json.dumps(
            {
                "path": str(source.path),
                "kind": source.kind,
                "sha256": source.sha256,
                "pages": len(source.pages),
                "chars": source.char_count,
                "title": source.title,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return {"pages": str(pages_path), "markdown": str(md_path), "meta": str(meta_path)}


def load_pages(path: Path) -> list[Page]:
    return [Page.from_dict(d) for d in json.loads(path.read_text(encoding="utf-8"))]
