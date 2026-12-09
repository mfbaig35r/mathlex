"""The text reader: UTF-8 plain text and Markdown (``kernel/spec/readers/text.md``).

Paragraphs are split on blank lines; Markdown headings become their own
paragraphs and anchors. Nothing else in Markdown is interpreted.
"""

from __future__ import annotations

import re

from mathlex_kernel.core.model import (
    OBJECT_MARK,
    Anchor,
    Document,
    Paragraph,
    Part,
    ReaderError,
    Run,
)

NAME = "text"
MAX_BYTES = 16 * 1024 * 1024
HEADING = re.compile(r"^(#{1,6})(?:[ \t]+(.*?))?[ \t]*$")
CLOSING_HASHES = re.compile(r"[ \t]+#+$")


def read(data: bytes) -> Document:
    """Read plain text or Markdown bytes into a document, or raise :class:`ReaderError`."""
    if len(data) > MAX_BYTES:
        raise ReaderError(
            "too_large", f"{len(data)} bytes is over the limit of {MAX_BYTES}"
        )
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ReaderError("encoding", "not valid UTF-8") from error
    text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    for char in text:
        if (char < " " and char not in "\t\n") or char == "\x7f" or char == OBJECT_MARK:
            raise ReaderError("control_character", f"U+{ord(char):04X} is not allowed")

    blocks: list[Paragraph] = []
    anchors: list[Anchor] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            joined = "\n".join(buffer)
            blocks.append(Paragraph(joined, (Run(joined),)))
            buffer.clear()

    for line in text.split("\n"):
        heading = HEADING.match(line)
        if not line.strip(" \t"):
            flush()
        elif heading:
            flush()
            title = CLOSING_HASHES.sub("", heading.group(2) or "")
            if title.strip("#") == "":
                title = ""
            name = f"h:{title}"
            if any(anchor.name == name for anchor in anchors):
                raise ReaderError(
                    "duplicate_anchor", f"heading {title!r} appears twice"
                )
            anchors.append(Anchor(name, ("body", "p", len(blocks))))
            blocks.append(
                Paragraph(title, (Run(title),), style=f"h{len(heading.group(1))}")
            )
        else:
            buffer.append(line)
    flush()
    return Document(NAME, (Part("body", tuple(blocks)),), tuple(anchors))
