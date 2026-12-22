"""The kernel's entry point: ``check(bundle directory)`` with every reader wired in.

This is the only module that knows both the core and the readers (ADR 0001:
the core never imports a reader). A bundle's trusted base is the core plus
the readers its media types select, and the verdict names them.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

from mathlex_kernel.core import verdict
from mathlex_kernel.readers import docx, html, text, xlsx

OOXML = "application/vnd.openxmlformats-officedocument."
READERS: verdict.Readers = {
    "text/plain": ("text", text.read),
    "text/markdown": ("text", text.read),
    "text/html": ("html", html.read),
    OOXML + "wordprocessingml.document": ("docx", docx.read),
    OOXML + "spreadsheetml.sheet": ("xlsx", xlsx.read),
    # A document entry with `view: original` reads its draft before tracked changes
    # (docx.md §8, D5); the core asks for "<media type>#<view>".
    OOXML + "wordprocessingml.document#accepted": ("docx", docx.read),
    OOXML + "wordprocessingml.document#original": (
        "docx",
        partial(docx.read, view="original"),
    ),
}


def check(root: Path) -> verdict.Result:
    """Verify, read and check the bundle at ``root``. Never raises."""
    return verdict.check(root, READERS)
