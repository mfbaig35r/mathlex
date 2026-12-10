"""The kernel's entry point: ``check(bundle directory)`` with every reader wired in.

This is the only module that knows both the core and the readers (ADR 0001:
the core never imports a reader). A bundle's trusted base is the core plus
the readers its media types select, and the verdict names them.
"""

from __future__ import annotations

from pathlib import Path

from mathlex_kernel.core import verdict
from mathlex_kernel.readers import docx, text, xlsx

OOXML = "application/vnd.openxmlformats-officedocument."
READERS: verdict.Readers = {
    "text/plain": ("text", text.read),
    "text/markdown": ("text", text.read),
    OOXML + "wordprocessingml.document": ("docx", docx.read),
    OOXML + "spreadsheetml.sheet": ("xlsx", xlsx.read),
}


def check(root: Path) -> verdict.Result:
    """Verify, read and check the bundle at ``root``. Never raises."""
    return verdict.check(root, READERS)
