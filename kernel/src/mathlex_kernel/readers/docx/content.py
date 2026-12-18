"""Walking WordprocessingML into the document model (``readers/docx.md`` sections 2 to 6)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import cast
from xml.etree import ElementTree as ET

from mathlex_kernel.core.canonical import content_address
from mathlex_kernel.core.model import (
    OBJECT_MARK,
    Anchor,
    Block,
    Cell,
    Change,
    Document,
    Looks,
    Paragraph,
    Part,
    Path,
    ReaderError,
    Row,
    Run,
    Section,
    Table,
    locate,
)
from mathlex_kernel.core.opc import Package, R, split
from mathlex_kernel.readers.docx.numbering import Numbering
from mathlex_kernel.readers.docx.styles import Styles, looks_of

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
V = "{urn:schemas-microsoft-com:vml}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"

NAME = "docx"

TRACKED = frozenset(
    {
        "ins",
        "del",
        "moveFrom",
        "moveTo",
        "moveFromRangeStart",
        "moveFromRangeEnd",
        "moveToRangeStart",
        "moveToRangeEnd",
        "delText",
        "delInstrText",
        "cellIns",
        "cellDel",
        "cellMerge",
    }
)
#: Tracked changes the two views cannot reconcile paragraph by paragraph: refused.
STRUCTURAL = frozenset({"cellIns", "cellDel", "cellMerge"})
MOVE_MARKS = frozenset(
    {"moveFromRangeStart", "moveFromRangeEnd", "moveToRangeStart", "moveToRangeEnd"}
)
#: Set on a paragraph a tracked change touches, while its part is read (§8).
CHANGED = "{urn:mathlex:docx}changed"
VIEWS = ("accepted", "original")
COMMENT_MARKS = frozenset({"commentRangeStart", "commentRangeEnd", "commentReference"})
#: Elements that may appear among blocks, rows or cells and carry nothing the model keeps.
BLOCK_IGNORE = frozenset(
    {
        "sectPr",
        "bookmarkStart",
        "bookmarkEnd",
        "proofErr",
        "tcPr",
        "trPr",
        "tblPr",
        "tblGrid",
        "tblPrEx",
        "sdtPr",
        "sdtEndPr",
        "smartTagPr",
        "pPr",
    }
    | COMMENT_MARKS
)
#: Transparent containers: their children are read as if they were the parent's.
TRANSPARENT = frozenset(
    {"customXml", "smartTag", "hyperlink", "fldSimple", "dir", "bdo"}
)
#: Run children that leave no trace in canonical text.
RUN_SILENT = frozenset(
    {
        "rPr",
        "instrText",
        "footnoteReference",
        "endnoteReference",
        "footnoteRef",
        "endnoteRef",
        "separator",
        "continuationSeparator",
        "lastRenderedPageBreak",
        "annotationRef",
        "pgNum",
    }
    | COMMENT_MARKS
)
RUN_TEXT = {
    "tab": "\t",
    "ptab": "\t",
    "br": "\n",
    "cr": "\n",
    "noBreakHyphen": "\u2011",
    "softHyphen": "\u00ad",
}
#: graphicData URIs that are shapes with nothing checkable when they hold no text or picture.
HARMLESS_GRAPHICS = (
    "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup",
    "http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas",
    "http://schemas.openxmlformats.org/drawingml/2006/picture",
)
NOTE_SKIP = frozenset({"separator", "continuationSeparator", "continuationNotice"})


#: A run's direct looks and its resolved looks.
Piece = tuple[Looks, Looks | None]


@dataclass
class _ParagraphState:
    pieces: list[tuple[str, Piece]] = field(default_factory=list)
    objects: list[str] = field(default_factory=list)
    fields: list[str] = field(default_factory=list)
    spans: list[tuple[int, int]] = field(default_factory=list)
    result_start: int | None = None
    style: str | None = None
    indent: str | None = None
    label: str | None = None
    table_style: str | None = None

    def close_span(self, start: int | None) -> None:
        """Record an outermost field result's span, when it produced text."""
        if start is not None and self.length() > start:
            self.spans.append((start, self.length()))

    def length(self) -> int:
        return sum(len(text) for text, _ in self.pieces)

    def add(self, text: str, looks: Piece) -> None:
        if text and all(state == "result" for state in self.fields):
            self.pieces.append((text, looks))


class Reader:
    """Reads one package into a document. One instance per document."""

    def __init__(self, package: Package, view: str = "accepted") -> None:
        if view not in VIEWS:
            raise ReaderError("view", f"no view {view!r}: accepted or original")
        self.package = package
        self.view = view
        self.changed: list[Path] = []
        self.anchors: list[Anchor] = []
        self.textboxes: list[Part] = []
        self.numbering = Numbering.read(package, package.main_part())
        self.styles = Styles.read(package, package.main_part())

    def read(self) -> Document:
        main = self.package.main_part()
        root = self._part(main)
        body = root.find(W + "body")
        if body is None:
            raise ReaderError("xml", "the main document part has no body")
        parts = [Part("body", self._container(body, ("body",), main))]
        parts.extend(self._headers_and_footers(root, main))
        for kind in ("footnotes", "endnotes"):
            for target in self.package.related(main, kind)[:1]:
                parts.append(Part(kind, self._notes(self._part(target), kind, target)))
        parts.extend(self.textboxes)
        document = Document(NAME, tuple(parts), tuple(self.anchors))
        if self.view != "accepted" or not self.changed:
            return document
        original = Reader(self.package, "original").read()
        changes = tuple(
            Change(path, _text(original, path), _text(document, path))
            for path in self.changed
        )
        return Document(NAME, document.parts, document.anchors, changes=changes)

    # -- parts ---------------------------------------------------------------

    def _part(self, name: str) -> ET.Element:
        root = self.package.xml(name)
        _refuse_structural(root, name)
        for paragraph in root.iter(W + "p"):
            if any(_is_change(e) for e in paragraph.iter() if e is not paragraph):
                paragraph.set(CHANGED, "1")
        _apply_view(root, self.view)
        for element in root.iter():
            namespace, local = split(element.tag)
            if namespace == W and local == "altChunk":
                raise ReaderError("alt_chunk", f"{name!r} embeds an altChunk")
            if namespace == M:
                raise ReaderError("unsupported_element", f"{name!r} contains math")
        for control in root.iter(W + "sdt"):
            for element in control.iter():
                if split(element.tag)[1] in COMMENT_MARKS:
                    raise ReaderError(
                        "comment_in_control",
                        f"{name!r} has a comment inside a content control",
                    )
        return root

    def _headers_and_footers(self, root: ET.Element, main: str) -> list[Part]:
        parts: list[Part] = []
        seen: set[str] = set()
        counts = {"header": 0, "footer": 0}
        for element in root.iter():
            local = split(element.tag)[1]
            if local not in ("headerReference", "footerReference"):
                continue
            kind = local.removesuffix("Reference")
            target = self.package.target(main, element.get(R + "id", ""))
            if target in seen:
                continue
            seen.add(target)
            counts[kind] += 1
            name = f"{kind}:{counts[kind]}"
            parts.append(
                Part(name, self._container(self._part(target), (name,), target))
            )
        return parts

    def _notes(self, root: ET.Element, kind: str, part: str) -> tuple[Block, ...]:
        blocks: list[Block] = []
        for note in root:
            if note.get(W + "type") in NOTE_SKIP:
                continue
            name = f"{kind[:-1]}:{note.get(W + 'id', '')}"
            path: Path = (kind, "section", len(blocks))
            self._anchor(name, path)
            blocks.append(Section(name, self._container(note, path, part)))
        return tuple(blocks)

    def _anchor(
        self, name: str, path: Path, start: int | None = None, end: int | None = None
    ) -> None:
        if any(anchor.name == name for anchor in self.anchors):
            raise ReaderError("duplicate_anchor", f"anchor {name!r} appears twice")
        self.anchors.append(Anchor(name, path, start, end))

    # -- blocks --------------------------------------------------------------

    def _container(
        self,
        element: ET.Element,
        prefix: Path,
        part: str,
        table_style: str | None = None,
    ) -> tuple[Block, ...]:
        return self._container_of(list(element), prefix, part, table_style)

    def _blocks(
        self,
        children: list[ET.Element],
        prefix: Path,
        part: str,
        out: list[Block],
        counts: dict[str, int],
        table_style: str | None,
    ) -> None:
        for child in children:
            namespace, local = split(child.tag)
            if local == "p" and namespace == W:
                path = (*prefix, "p", counts["p"])
                counts["p"] += 1
                out.append(self._paragraph(child, path, part, table_style))
            elif local == "tbl" and namespace == W:
                path = (*prefix, "table", counts["table"])
                counts["table"] += 1
                out.append(self._table(child, path, part))
            elif local == "sdt" and namespace == W:
                tag = _tag(child)
                content = _content(child)
                if tag is None:
                    self._blocks(content, prefix, part, out, counts, table_style)
                else:
                    path = (*prefix, "section", counts["section"])
                    counts["section"] += 1
                    self._anchor(tag, path)
                    out.append(
                        Section(
                            tag, self._container_of(content, path, part, table_style)
                        )
                    )
            elif local in TRANSPARENT and namespace == W:
                self._blocks(list(child), prefix, part, out, counts, table_style)
            elif local in BLOCK_IGNORE and namespace == W:
                continue
            else:
                raise ReaderError(
                    "unsupported_element", f"{child.tag} is not supported among blocks"
                )

    def _container_of(
        self,
        children: list[ET.Element],
        prefix: Path,
        part: str,
        table_style: str | None = None,
    ) -> tuple[Block, ...]:
        out: list[Block] = []
        counts = {"p": 0, "table": 0, "section": 0}
        self._blocks(children, prefix, part, out, counts, table_style)
        return tuple(out)

    def _table(self, element: ET.Element, path: Path, part: str) -> Table:
        rows: list[Row] = []
        style = element.find(f"{W}tblPr/{W}tblStyle")
        table_style = (
            self.styles.default_ids.get("table", "")
            if style is None
            else style.get(W + "val", "")
        )
        self._rows(list(element), path, part, rows, table_style)
        return Table(tuple(rows))

    def _rows(
        self,
        children: list[ET.Element],
        path: Path,
        part: str,
        rows: list[Row],
        table_style: str,
    ) -> None:
        for child in children:
            namespace, local = split(child.tag)
            if local == "tr" and namespace == W:
                cells: list[Cell] = []
                self._cells(
                    list(child), (*path, "row", len(rows)), part, cells, table_style
                )
                rows.append(Row(tuple(cells)))
            elif local == "sdt" and namespace == W:
                tag = _tag(child)
                if tag is not None:
                    self._anchor(tag, (*path, "row", len(rows)))
                self._rows(_content(child), path, part, rows, table_style)
            elif local == "customXml" and namespace == W:
                self._rows(list(child), path, part, rows, table_style)
            elif local in BLOCK_IGNORE and namespace == W:
                continue
            else:
                raise ReaderError(
                    "unsupported_element", f"{child.tag} is not supported in a table"
                )

    def _cells(
        self,
        children: list[ET.Element],
        path: Path,
        part: str,
        cells: list[Cell],
        table_style: str,
    ) -> None:
        for child in children:
            namespace, local = split(child.tag)
            if local == "tc" and namespace == W:
                cell_path = (*path, "cell", len(cells))
                cells.append(Cell(self._container(child, cell_path, part, table_style)))
            elif local == "sdt" and namespace == W:
                tag = _tag(child)
                if tag is not None:
                    self._anchor(tag, (*path, "cell", len(cells)))
                self._cells(_content(child), path, part, cells, table_style)
            elif local == "customXml" and namespace == W:
                self._cells(list(child), path, part, cells, table_style)
            elif local in BLOCK_IGNORE and namespace == W:
                continue
            else:
                raise ReaderError(
                    "unsupported_element", f"{child.tag} is not supported in a row"
                )

    # -- paragraphs ----------------------------------------------------------

    def _paragraph(
        self, element: ET.Element, path: Path, part: str, table_style: str | None
    ) -> Paragraph:
        state = _ParagraphState(table_style=table_style)
        if element.get(CHANGED):
            self.changed.append(path)
        properties = element.find(W + "pPr")
        numbering = None
        if properties is not None:
            style = properties.find(W + "pStyle")
            indent = properties.find(W + "ind")
            state.style = None if style is None else style.get(W + "val")
            if indent is not None:
                state.indent = indent.get(W + "left", indent.get(W + "start"))
            numbering = properties.find(W + "numPr")
        if numbering is not None:
            listed: tuple[str, int] | None = (
                _numbering_value(numbering, "numId", ""),
                int(_numbering_value(numbering, "ilvl", "0")),
            )
        else:
            listed = self.styles.paragraph_numbering(state.style)
        if listed is not None and listed[0] != "0":
            state.label = self.numbering.label(*listed)
        self._inline(list(element), state, path, part)
        return Paragraph(
            text="".join(text for text, _ in state.pieces),
            runs=tuple(_merge(state.pieces)),
            style=state.style,
            label=state.label,
            indent=state.indent,
            objects=tuple(state.objects),
            fields=tuple(state.spans),
        )

    def _inline(
        self, children: list[ET.Element], state: _ParagraphState, path: Path, part: str
    ) -> None:
        for child in children:
            namespace, local = split(child.tag)
            if local == "r" and namespace == W:
                self._run(child, state, part)
            elif local == "sdt" and namespace == W:
                tag = _tag(child)
                start = state.length()
                self._inline(_content(child), state, path, part)
                if tag is not None:
                    self._anchor(tag, path, start, state.length())
            elif local in TRANSPARENT and namespace == W:
                simple = state.length() if local == "fldSimple" else None
                self._inline(list(child), state, path, part)
                state.close_span(simple)
            elif local == "AlternateContent" and namespace == MC:
                self._inline(_fallback(child), state, path, part)
            elif local in BLOCK_IGNORE and namespace == W:
                continue
            else:
                raise ReaderError(
                    "unsupported_element",
                    f"{child.tag} is not supported in a paragraph",
                )

    def _run(self, element: ET.Element, state: _ParagraphState, part: str) -> None:
        properties = element.find(W + "rPr")
        direct = looks_of(properties, self.styles.theme)
        run_style = None if properties is None else properties.find(W + "rStyle")
        resolved: Looks | None = self.styles.resolve(
            state.style,
            None if run_style is None else run_style.get(W + "val"),
            state.table_style,
            direct,
        )
        if resolved == Looks():
            resolved = None  # nothing known: absent, as the JSON form has it
        self._run_children(list(element), state, (direct, resolved), part)

    def _run_children(
        self,
        children: list[ET.Element],
        state: _ParagraphState,
        looks: Piece,
        part: str,
    ) -> None:
        for child in children:
            namespace, local = split(child.tag)
            if namespace == W and local == "t":
                state.add(child.text or "", looks)
            elif namespace == W and local in RUN_TEXT:
                state.add(RUN_TEXT[local], looks)
            elif namespace == W and local == "sym":
                state.add(chr(int(child.get(W + "char", "0"), 16)), looks)
            elif namespace == W and local == "fldChar":
                _field(child.get(W + "fldCharType", ""), state)
            elif namespace == W and local == "drawing":
                self._drawing(child, state, looks, part)
            elif namespace == W and local == "pict":
                self._pict(child, state, looks, part)
            elif namespace == MC and local == "AlternateContent":
                self._run_children(_fallback(child), state, looks, part)
            elif namespace == W and local in RUN_SILENT:
                continue
            else:
                raise ReaderError(
                    "unsupported_element", f"{child.tag} is not supported in a run"
                )

    # -- drawings ------------------------------------------------------------

    def _drawing(
        self, element: ET.Element, state: _ParagraphState, looks: Piece, part: str
    ) -> None:
        textbox = element.find(f".//{W}txbxContent")
        if textbox is not None:
            self._textbox(textbox, part)
            return
        blip = element.find(f".//{A}blip")
        if blip is not None:
            self._object(blip.get(R + "embed", ""), state, looks, part)
            return
        for data in element.iter(A + "graphicData"):
            if data.get("uri") not in HARMLESS_GRAPHICS:
                raise ReaderError(
                    "unsupported_drawing", f"drawing of kind {data.get('uri')!r}"
                )

    def _pict(
        self, element: ET.Element, state: _ParagraphState, looks: Piece, part: str
    ) -> None:
        textbox = element.find(f".//{W}txbxContent")
        if textbox is not None:
            self._textbox(textbox, part)
            return
        image = element.find(f".//{V}imagedata")
        if image is not None:
            self._object(image.get(R + "id", ""), state, looks, part)

    def _textbox(self, content: ET.Element, part: str) -> None:
        name = f"textbox:{len(self.textboxes) + 1}"
        self.textboxes.append(Part(name, ()))
        index = len(self.textboxes) - 1
        self.textboxes[index] = Part(name, self._container(content, (name,), part))

    def _object(
        self, rid: str, state: _ParagraphState, looks: Piece, part: str
    ) -> None:
        data = self.package.read(self.package.target(part, rid))
        state.add(OBJECT_MARK, looks)
        state.objects.append(content_address(data))


# -- helpers -------------------------------------------------------------------


def _is_change(element: ET.Element) -> bool:
    namespace, local = split(element.tag)
    return namespace == W and (local in TRACKED or local.endswith("Change"))


def _refuse_structural(root: ET.Element, name: str) -> None:
    """A tracked change to a paragraph mark, a table row or a cell has no paragraph
    for paragraph match between the views (§8)."""
    for element in root.iter():
        namespace, local = split(element.tag)
        if namespace == W and local in STRUCTURAL:
            raise ReaderError(
                "tracked_structure", f"{name!r} tracks a change to a table cell"
            )
    marks = [
        properties
        for tag, inner in ((W + "p", W + "pPr"), (W + "tr", W + "trPr"))
        for holder in root.iter(tag)
        for properties in [holder.find(inner)]
        if properties is not None
    ]
    for properties in marks:
        candidates = [properties, *properties.findall(W + "rPr")]
        if any(
            c.find(W + "ins") is not None or c.find(W + "del") is not None
            for c in candidates
        ):
            raise ReaderError(
                "tracked_structure",
                f"{name!r} tracks an inserted or deleted paragraph mark or table row",
            )


def _apply_view(root: ET.Element, view: str) -> None:
    """Make the part what the view shows: the accepted view keeps insertions and
    drops deletions, the original the reverse; formatting changes and move marks go."""
    dropped, unwrapped = (
        ({"del", "moveFrom"}, {"ins", "moveTo"})
        if view == "accepted"
        else ({"ins", "moveTo"}, {"del", "moveFrom"})
    )
    changed = True
    while changed:
        changed = False
        for parent in list(root.iter()):
            children: list[ET.Element] = []
            for child in parent:
                namespace, local = split(child.tag)
                if namespace == W and (
                    local in dropped or local in MOVE_MARKS or local.endswith("Change")
                ):
                    changed = True
                elif namespace == W and local in unwrapped:
                    children.extend(child)
                    changed = True
                else:
                    children.append(child)
            parent[:] = children
    if view == "original":
        for element in root.iter():
            if element.tag == W + "delText":
                element.tag = W + "t"
            elif element.tag == W + "delInstrText":
                element.tag = W + "instrText"


def _text(document: Document, path: Path) -> str:
    """The text of the paragraph at ``path``: recorded only for paragraphs."""
    return cast(Paragraph, locate(document, path)).text


def _tag(control: ET.Element) -> str | None:
    properties = control.find(W + "sdtPr")
    tag = None if properties is None else properties.find(W + "tag")
    value = None if tag is None else tag.get(W + "val")
    return f"tag:{value}" if value else None


def _content(control: ET.Element) -> list[ET.Element]:
    content = control.find(W + "sdtContent")
    return [] if content is None else list(content)


def _numbering_value(numbering: ET.Element, name: str, default: str) -> str:
    child = numbering.find(W + name)
    return default if child is None else child.get(W + "val", default)


def _fallback(element: ET.Element) -> list[ET.Element]:
    fallback = element.find(MC + "Fallback")
    if fallback is None:
        raise ReaderError("unsupported_element", "AlternateContent without a Fallback")
    return list(fallback)


def _field(kind: str, state: _ParagraphState) -> None:
    if kind == "begin":
        state.fields.append("instr")
    elif kind == "separate" and state.fields:
        state.fields[-1] = "result"
        if len(state.fields) == 1:
            state.result_start = state.length()
    elif kind == "end" and state.fields:
        state.fields.pop()
        if not state.fields:
            state.close_span(state.result_start)
            state.result_start = None


def _merge(pieces: list[tuple[str, Piece]]) -> list[Run]:
    runs: list[Run] = []
    for text, (direct, resolved) in pieces:
        run = Run(
            text,
            direct.font,
            direct.size,
            direct.bold,
            direct.italic,
            direct.caps,
            resolved,
        )
        if runs and _same_looks(runs[-1], run):
            runs[-1] = Run(
                runs[-1].text + text,
                run.font,
                run.size,
                run.bold,
                run.italic,
                run.caps,
                run.resolved,
            )
        else:
            runs.append(run)
    return runs


def _same_looks(left: Run, right: Run) -> bool:
    return (left.font, left.size, left.bold, left.italic, left.caps, left.resolved) == (
        right.font,
        right.size,
        right.bold,
        right.italic,
        right.caps,
        right.resolved,
    )
