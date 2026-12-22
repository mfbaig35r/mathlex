"""The html reader: HTML documents (``kernel/spec/readers/html.md``).

What a person sees as text, in blocks: paragraphs, tables as tables, block
elements with an ``id`` as sections and inline ``id``s as span anchors. Hidden
content, scripts and styles are not read; frames, objects, forms and the like are
refused. Standard library only: ``html.parser``.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser

from mathlex_kernel.core.model import (
    OBJECT_MARK,
    Anchor,
    Block,
    Cell,
    Document,
    Paragraph,
    Part,
    Path,
    ReaderError,
    Row,
    Run,
    Section,
    Table,
)

NAME = "html"
MAX_BYTES = 16 * 1024 * 1024
NBSP = chr(0xA0)
BOM = chr(0xFEFF)
#: Removed from text, written or referenced (section 4): they show nothing and mean nothing.
ZERO_WIDTH = {0x200B: None, 0xFEFF: None}
HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
BLOCKS = HEADINGS | {
    "p", "div", "li", "dt", "dd", "pre", "blockquote", "address", "center",
    "section", "article", "aside", "header", "footer", "main", "nav", "figure",
    "figcaption", "details", "summary", "ul", "ol", "dl", "hr", "caption",
}  # fmt: skip
TRANSPARENT = frozenset({"html", "body", "thead", "tbody", "tfoot"})
SKIPPED = frozenset({"head", "script", "style", "template", "noscript"})
REFUSED = frozenset({
    "iframe", "frame", "frameset", "object", "embed", "applet", "svg", "math",
    "canvas", "video", "audio", "form", "input", "select", "textarea", "button",
})  # fmt: skip
VOID = frozenset({
    "br", "img", "hr", "wbr", "col", "area", "base", "link", "meta", "param",
    "source", "track",
})  # fmt: skip
CELLS = frozenset({"td", "th"})
#: Opening one of these closes an open one of its group, up to its container, as
#: HTML does when an end tag is left out.
IMPLIED: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "p": (frozenset({"p"}), (BLOCKS - {"p"}) | CELLS | {"table", "tr"}),
    "li": (frozenset({"li"}), frozenset({"ul", "ol"})),
    "dt": (frozenset({"dt", "dd"}), frozenset({"dl"})),
    "dd": (frozenset({"dt", "dd"}), frozenset({"dl"})),
    "tr": (frozenset({"tr"}) | CELLS, frozenset({"table"})),
    "td": (CELLS, frozenset({"tr", "table"})),
    "th": (CELLS, frozenset({"tr", "table"})),
}
SPACES = re.compile(r"[ \t\n\f]+")
#: What shows no text: spaces of every kind, and no-break spaces.
BLANK = " \t\n\f" + NBSP
HIDDEN = re.compile(r"display\s*:\s*none", re.IGNORECASE)
WHITE = frozenset({"white", "#fff", "#ffffff", "rgb(255,255,255)"})
SIZE = re.compile(r"(\d*\.?\d+)\s*(pt|px)?")


@dataclass
class _Node:
    tag: str
    attrs: dict[str, str | None]
    children: list[_Node | str] = field(default_factory=list)


class _Tree(HTMLParser):
    """Parses into a tree of elements and text, closing what HTML closes implicitly."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("#root", {})
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in IMPLIED:
            closes, bounds = IMPLIED[tag]
            outermost = None
            for depth in range(len(self.stack) - 1, 0, -1):
                if self.stack[depth].tag in bounds:
                    break
                if self.stack[depth].tag in closes:
                    outermost = depth
            if outermost is not None:
                del self.stack[outermost:]
        if (tag in BLOCKS or tag == "table") and self.stack[-1].tag == "p":
            self.stack.pop()
        node = _Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        for depth in range(len(self.stack) - 1, 0, -1):
            if self.stack[depth].tag == tag:
                del self.stack[depth:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data.translate(ZERO_WIDTH))


@dataclass
class _Container:
    """Where blocks go: the body, a section or a cell, by its path."""

    path: Path
    blocks: list[Block] = field(default_factory=list)

    def next_path(self, kind: str) -> Path:
        count = sum(1 for b in self.blocks if _kind(b) == kind)
        return (*self.path, kind, count)


def _kind(block: Block) -> str:
    if isinstance(block, Paragraph):
        return "p"
    return "table" if isinstance(block, Table) else "section"


def _read(node: _Node) -> bool:
    """Whether the node is read at all (§2): not skipped and not hidden."""
    if node.tag in SKIPPED or "hidden" in node.attrs:
        return False
    return not HIDDEN.search(node.attrs.get("style") or "")


def _holds_block(node: _Node) -> bool:
    return any(
        isinstance(c, _Node)
        and _read(c)
        and (
            c.tag in BLOCKS
            or c.tag in TRANSPARENT
            or c.tag == "table"
            or _holds_block(c)
        )
        for c in node.children
    )


def _shows_text(node: _Node) -> bool:
    """Whether a node would show any text."""
    return _read(node) and any(
        _shows_text(c) if isinstance(c, _Node) else bool(c.strip(BLANK))
        for c in node.children
    )


def _invisible(node: _Node) -> bool:
    """Whether the node's style makes its text white or smaller than 2 points (§2)."""
    for declaration in (node.attrs.get("style") or "").split(";"):
        name, _, value = declaration.partition(":")
        name, value = name.strip().lower(), value.strip().lower()
        if name == "color" and value.replace(" ", "") in WHITE:
            return True
        size = SIZE.fullmatch(value)
        if name == "font-size" and size and float(size.group(1)) < 2:
            return True
    return False


def _trimmed(text: str, start: int, end: int) -> tuple[int, int]:
    """A span within the paragraph, without spaces or line breaks at either end."""
    end = min(end, len(text))
    start = min(start, end)
    while start < end and text[start] in " \n":
        start += 1
    while end > start and text[end - 1] in " \n":
        end -= 1
    return start, end


def _allowed(text: str) -> None:
    for char in text:
        if (char < " " and char not in "\t\n\f") or char in ("\x7f", OBJECT_MARK):
            raise ReaderError("control_character", f"U+{ord(char):04X} is not allowed")


class _Reader:
    def __init__(self) -> None:
        self.anchors: list[Anchor] = []
        self.names: set[str] = set()
        self.text = ""
        self.spans: list[tuple[str, int, int]] = []
        self.style: str | None = None
        self.pre = False

    # -- paragraphs ------------------------------------------------------------

    def append(self, piece: str, pre: bool) -> None:
        _allowed(piece)
        piece = piece.replace("\f", " ")
        if pre:
            self.pre = True
        else:
            piece = SPACES.sub(" ", piece)
            if piece.startswith(" ") and (not self.text or self.text[-1] in " \n"):
                piece = piece[1:]
        self.text += piece

    def line_break(self) -> None:
        self.text = (self.text if self.pre else self.text.rstrip(" ")) + "\n"

    def flush(self, into: _Container) -> None:
        """End the paragraph: a block when it shows any text (§3), with its span
        anchors; in a paragraph that shows none, they name nothing (§5)."""
        text = self.text if self.pre else self.text.rstrip(" ")
        if text.strip(BLANK):
            path = into.next_path("p")
            for name, start, end in sorted(self.spans, key=lambda s: (s[1], -s[2])):
                self.anchors.append(Anchor(name, path, *_trimmed(text, start, end)))
            into.blocks.append(Paragraph(text, (Run(text),), style=self.style))
        self.text, self.spans, self.style, self.pre = "", [], None, False

    # -- the walk --------------------------------------------------------------

    def read_children(self, node: _Node, into: _Container, pre: bool = False) -> None:
        for child in node.children:
            if isinstance(child, str):
                self.append(child, pre)
            else:
                self.element(child, into, pre)

    def element(self, node: _Node, into: _Container, pre: bool) -> None:
        tag = node.tag
        if tag in REFUSED:
            raise ReaderError("unsupported_element", f"<{tag}> is not read")
        if not _read(node):
            return
        if _invisible(node) and _shows_text(node):
            raise ReaderError("invisible_text", f"<{tag}> styles its text invisible")
        ident = node.attrs.get("id")
        if ident is not None:
            if f"id:{ident}" in self.names:
                raise ReaderError("duplicate_anchor", f"id {ident!r} is used twice")
            self.names.add(f"id:{ident}")
        if tag == "br":
            self.line_break()
        elif tag == "table":
            self.flush(into)
            self.contained(into, ident, lambda box: self.table(node, box))
        elif tag in TRANSPARENT:
            self.block(node, into, None, pre)
        elif tag in BLOCKS or (ident is not None and _holds_block(node)):
            self.block(node, into, ident, pre)
        else:
            start = len(self.text)
            self.read_children(node, into, pre)
            if ident is not None:
                self.spans.append((f"id:{ident}", start, len(self.text)))

    def contained(
        self, into: _Container, ident: str | None, read: Callable[[_Container], None]
    ) -> None:
        """Read into ``into``, or into a section named by ``ident`` within it."""
        if ident is None:
            read(into)
            return
        path = into.next_path("section")
        self.anchors.append(Anchor(f"id:{ident}", path))
        section = _Container(path)
        read(section)
        into.blocks.append(Section(f"id:{ident}", tuple(section.blocks)))

    def block(
        self, node: _Node, into: _Container, ident: str | None, pre: bool
    ) -> None:
        self.flush(into)
        inside = pre or node.tag == "pre"
        if node.tag == "pre" and node.children and isinstance(node.children[0], str):
            node.children[0] = node.children[0].removeprefix("\n")

        def read(box: _Container) -> None:
            self.read_children(node, box, inside)
            if node.tag in HEADINGS:
                self.style = node.tag
            self.flush(box)

        self.contained(into, ident, read)

    def table(self, node: _Node, into: _Container) -> None:
        rows = self.children(node, frozenset({"tr"}), into)
        path = into.next_path("table")
        table: list[Row] = []
        for r, row in enumerate(rows):
            cells: list[Cell] = []
            for c, cell in enumerate(self.children(row, CELLS, into)):
                box = _Container((*path, "row", r, "cell", c))
                self.read_children(cell, box)
                self.flush(box)
                cells.append(Cell(tuple(box.blocks)))
            table.append(Row(tuple(cells)))
        into.blocks.append(Table(tuple(table)))

    def children(
        self, node: _Node, tags: frozenset[str], into: _Container
    ) -> list[_Node]:
        """The rows of a table, or the cells of a row, through the transparent groups.
        A caption is read before the table; anything else that shows text is refused."""
        found: list[_Node] = []
        for child in node.children:
            if isinstance(child, str):
                if child.strip(BLANK):
                    raise ReaderError(
                        "table_text", f"text outside a cell: {child[:30]!r}"
                    )
            elif child.tag in tags:
                if _read(child):
                    found.append(child)
            elif child.tag in TRANSPARENT:
                found.extend(self.children(child, tags, into))
            elif child.tag == "caption":
                self.element(child, into, False)
            elif child.tag in REFUSED:
                raise ReaderError("unsupported_element", f"<{child.tag}> is not read")
            elif child.tag not in {"col", "colgroup"} and _shows_text(child):
                raise ReaderError("table_text", f"<{child.tag}> outside a cell")
        return found


def read(data: bytes) -> Document:
    """Read HTML bytes into a document, or raise :class:`ReaderError`."""
    if len(data) > MAX_BYTES:
        raise ReaderError(
            "too_large", f"{len(data)} bytes is over the limit of {MAX_BYTES}"
        )
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ReaderError("encoding", "not valid UTF-8") from error
    text = text.removeprefix(BOM).replace("\r\n", "\n").replace("\r", "\n")
    _allowed(text)
    tree = _Tree()
    tree.feed(text)
    tree.close()
    reader = _Reader()
    body = _Container(("body",))
    reader.read_children(tree.root, body)
    reader.flush(body)
    return Document(NAME, (Part("body", tuple(body.blocks)),), tuple(reader.anchors))
