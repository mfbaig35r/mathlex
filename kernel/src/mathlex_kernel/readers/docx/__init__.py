"""The docx reader: Word documents and sources (``kernel/spec/readers/docx.md``).

Body, headers, footers, footnotes, endnotes and text boxes as parts; content
controls as anchors; tables; field results; pictures by hash. Tracked
changes, comments inside controls, altChunk, DTDs and oversize packages are
refused. Standard library only: ``zipfile`` and ``xml.etree``.
"""

from __future__ import annotations

from mathlex_kernel.core.model import Document
from mathlex_kernel.readers.docx.content import NAME, Reader
from mathlex_kernel.readers.docx.package import Package

__all__ = ["NAME", "read"]


def read(data: bytes) -> Document:
    """Read a .docx into a document, or raise :class:`~mathlex_kernel.core.model.ReaderError`."""
    return Reader(Package(data)).read()
