"""The docx reader: Word documents and sources (``kernel/spec/readers/docx.md``).

Body, headers, footers, footnotes, endnotes and text boxes as parts; content
controls as anchors; tables; field results; pictures by hash. Tracked
changes read in the accepted view (each one listed) or the original view;
tracked changes to paragraph marks, rows and cells, comments inside controls,
altChunk, DTDs and oversize packages are refused. Standard library only: ``zipfile`` and ``xml.etree``.
"""

from __future__ import annotations

from mathlex_kernel.core.model import Document
from mathlex_kernel.core.opc import Package
from mathlex_kernel.readers.docx.content import NAME, Reader

__all__ = ["NAME", "read"]


def read(data: bytes, view: str = "accepted") -> Document:
    """Read a .docx into a document, or raise :class:`~mathlex_kernel.core.model.ReaderError`.

    A draft with tracked changes reads in its ``accepted`` view (the changes applied,
    each one listed in ``Document.changes``) or its ``original`` view (as it was before
    them), docx.md §8."""
    return Reader(Package(data), view).read()
