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
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import ir

PDF_SUFFIXES = {".pdf"}
TEXT_SUFFIXES = {".md", ".markdown", ".txt"}
HTML_SUFFIXES = {".html", ".htm"}


class SourceError(RuntimeError):
    """The source could not be read at all."""


#: A page whose text layer holds fewer characters than this is treated as an image
#: page and read with OCR when the on-device reader is present. Measured on a
#: scanned setting book: pages its text layer left completely empty came back as
#: clean prose under OCR, while a genuinely decorative page came back as the same
#: noise either way. The comparison in `read_pdf` decides which is which; this
#: threshold only decides which pages are worth the render.
OCR_MIN_CHARS = 200


@dataclass(frozen=True)
class OcrRepair:
    """What the OCR pass did over an image-heavy PDF, or why it could not run.

    An absent field would read as "no image pages here", which is a claim nobody
    made, so `available` is recorded separately from the counts.
    """

    available: bool
    tried: int
    repaired: tuple[int, ...]

    def to_dict(self) -> dict:
        return {
            "available": self.available,
            "tried": self.tried,
            "repaired": list(self.repaired),
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "OcrRepair | None":
        if not data:
            return None
        return cls(
            available=bool(data.get("available")),
            tried=int(data.get("tried") or 0),
            repaired=tuple(data.get("repaired") or ()),
        )

    def summary(self) -> str:
        if not self.available:
            return (
                "ocr: no reader on this machine, so pages the text layer left empty "
                "stay empty (build vision-ocr from ~/.local/share/ocr/vision-ocr.swift)"
            )
        if not self.tried:
            return "ocr: every page had text of its own; nothing to read from an image"
        return f"ocr: read text from {len(self.repaired)} of {self.tried} image page(s)"


def ocr_reader() -> str | None:
    """The on-device OCR binary, when this machine has it.

    Apple's Vision framework, compiled once to `vision-ocr`: the same engine the
    `pdf-ocr` tool uses, called a page at a time so that only the pages that need it
    are rendered. Nothing leaves the machine and there is no per-page cost.
    """
    found = shutil.which("vision-ocr")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / "vision-ocr"
    return str(local) if local.exists() else None


def _ocr_page(page, reader: str, dpi: int, timeout: int = 300) -> str | None:
    """One page's text, read from a rendering of it. None when the reader fails.

    A failure here is not fatal: the page keeps whatever its text layer had, and
    the caller records that it was tried.
    """
    handle, tmp = tempfile.mkstemp(suffix=".png")
    os.close(handle)
    try:
        page.get_pixmap(dpi=dpi).save(tmp)
        proc = subprocess.run([reader, tmp], capture_output=True, text=True, timeout=timeout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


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
    #: What the OCR pass over an image-heavy PDF did, or why it could not run.
    #: Absent for sources that are not PDFs, where the question does not arise.
    ocr: OcrRepair | None = None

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


def read_pdf(
    path: Path,
    *,
    ocr_images: bool = True,
    ocr_dpi: int = 300,
    ocr_min_chars: int = OCR_MIN_CHARS,
    progress=None,
) -> tuple[list[Page], str | None, OcrRepair]:
    """Per-page text with PyMuPDF, plus OCR for the pages that are pictures.

    A page with no extractable text (a scanned page, a full-page image, a map) comes
    back empty and is kept as an empty page rather than dropped, so page numbers
    stay true to the printed book.

    Where a page carries too little text for the layer to be trusted, the page is
    rendered and read with the on-device OCR reader, and its reading is kept only
    when it found more than the layer did. That is what makes a scanned book usable
    instead of a wall of gaps, and the page number still comes from the document
    rather than from wherever the text was found.
    """
    try:
        import pymupdf  # type: ignore
    except ImportError as err:  # pragma: no cover - depends on the host
        raise SourceError(
            "reading a PDF needs PyMuPDF: python3 -m pip install --user pymupdf"
        ) from err

    reader = ocr_reader() if ocr_images else None
    pages: list[Page] = []
    title: str | None = None
    tried = 0
    repaired: list[int] = []
    try:
        document = pymupdf.open(path)
    except Exception as err:  # pymupdf raises its own error types
        raise SourceError(f"could not open {path}: {err}") from err
    try:
        meta_title = (document.metadata or {}).get("title") or ""
        if meta_title.strip():
            title = meta_title.strip()
        for index, page in enumerate(document, start=1):
            text = page.get_text("text").strip()
            if reader is not None and len(text) < ocr_min_chars:
                tried += 1
                read_back = _ocr_page(page, reader, ocr_dpi)
                # Keep the reading only when it found more than the text layer did.
                # A map, an illustration or a decorative page comes back from OCR as
                # roughly the noise the layer already had, and keeping that would put
                # junk where the honest answer is "this page is a picture".
                if read_back and len(read_back) > max(2 * len(text), ocr_min_chars):
                    text = read_back
                    repaired.append(index)
                    if progress:
                        progress(
                            f"  page {index}: {len(read_back)} characters read from an image"
                        )
            pages.append(Page(number=index, text=text))
    finally:
        document.close()
    return (
        pages,
        title,
        OcrRepair(available=reader is not None, tried=tried, repaired=tuple(repaired)),
    )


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
    ocr: OcrRepair | None = None
    if suffix in PDF_SUFFIXES:
        pages, title, ocr = read_pdf(path)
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
        # Two different situations that used to share one message. A machine with no
        # OCR reader never read these pages, and one that has the reader and got
        # nothing has read them and found nothing. Saying "run OCR first" to the
        # first reader is advice they cannot take, because the tool is missing.
        if ocr is not None and not ocr.available:
            remedy = (
                "there is no OCR reader on this machine, so the pages were never read. "
                "Build vision-ocr from ~/.local/share/ocr/vision-ocr.swift, or run "
                "`pdf-ocr` over the file and ingest the text it writes"
            )
        else:
            remedy = "every page is a picture and OCR found no text on them either"
        raise SourceError(f"{path} produced no text: {remedy}")

    if not (title or "").strip():
        # A source whose metadata and headings leave no title is named after the file
        # it came from. "Untitled adventure" told a reader nothing about which book a
        # build had read, and the file name is the one title every source has.
        title = path.stem

    return Source(
        path=path,
        kind=kind,
        sha256=sha256_file(path),
        pages=tuple(pages),
        markdown=markdown,
        title=title,
        ocr=ocr,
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
                "ocr": source.ocr.to_dict() if source.ocr else None,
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
