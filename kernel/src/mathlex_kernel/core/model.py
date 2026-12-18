"""The abstract document model (architecture section 5; ``kernel/spec/model.md``).

Every reader produces this and the core knows nothing else. A document is a
list of parts; a part is a tree of blocks; a paragraph has canonical text and
runs; anchors name places; tabular sources are sheets of raw cells.

The model is plain frozen dataclasses. :func:`to_json` and :func:`from_json`
give it one JSON form, which the vectors use so both kernels can be compared.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import cast

from mathlex_kernel.core.canonical import Json

#: The character that stands for an embedded object in canonical text.
OBJECT_MARK = "\ufffc"

PathElement = str | int
Path = tuple[PathElement, ...]


class ReaderError(ValueError):
    """A reader refused its input. ``code`` names the rule in the reader's specification."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class Looks:
    """One set of presentation properties; a property that is not known is ``None``."""

    font: str | None = None
    size: str | None = None
    bold: bool | None = None
    italic: bool | None = None
    caps: bool | None = None


@dataclass(frozen=True)
class Run:
    """A stretch of a paragraph's text with the properties set on it directly, and, where
    the reader resolves styles, the properties it has once every style is applied."""

    text: str
    font: str | None = None
    size: str | None = None
    bold: bool | None = None
    italic: bool | None = None
    caps: bool | None = None
    resolved: Looks | None = None


@dataclass(frozen=True)
class Paragraph:
    """Canonical text plus the runs that make it up. The runs' texts concatenate to ``text``."""

    text: str
    runs: tuple[Run, ...]
    style: str | None = None
    label: str | None = None
    indent: str | None = None
    objects: tuple[str, ...] = ()
    fields: tuple[tuple[int, int], ...] = ()

    def __post_init__(self) -> None:
        if "".join(run.text for run in self.runs) != self.text:
            raise ValueError("a paragraph's runs must concatenate to its text")
        if self.text.count(OBJECT_MARK) != len(self.objects):
            raise ValueError("a paragraph has one object hash per object mark")
        if any(not 0 <= s <= e <= len(self.text) for s, e in self.fields):
            raise ValueError("a field span must lie within the paragraph's text")


@dataclass(frozen=True)
class Cell:
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Row:
    cells: tuple[Cell, ...]


@dataclass(frozen=True)
class Table:
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class Section:
    """A container with an anchor: a content control around blocks, an HTML element with an id."""

    anchor: str
    blocks: tuple[Block, ...]


Block = Paragraph | Table | Section


@dataclass(frozen=True)
class Part:
    name: str
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Anchor:
    """A named place: a whole block (path only) or a span inside a paragraph (path, start, end)."""

    name: str
    path: Path
    start: int | None = None
    end: int | None = None

    def __post_init__(self) -> None:
        if (self.start is None) != (self.end is None):
            raise ValueError("an anchor has both start and end, or neither")


@dataclass(frozen=True)
class CellValue:
    """A raw cell: text, flag or number as a decimal string; a formula's cached value is marked."""

    value: str | bool | None
    formula: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class Sheet:
    name: str
    cells: dict[str, CellValue]
    epoch: str = "1900"


@dataclass(frozen=True)
class Change:
    """A paragraph a tracked change touched (docx.md §8, D5): its text in the
    original and in the accepted view; equal when only its formatting changed."""

    path: Path
    original: str
    accepted: str


@dataclass(frozen=True)
class Document:
    reader: str
    parts: tuple[Part, ...]
    anchors: tuple[Anchor, ...] = ()
    sheets: tuple[Sheet, ...] = ()
    #: The tracked changes of a draft read in its accepted view, in document order.
    changes: tuple[Change, ...] = ()

    def part(self, name: str) -> Part:
        for part in self.parts:
            if part.name == name:
                return part
        raise LookupError(f"no part {name!r}")

    def anchor(self, name: str) -> Anchor:
        for anchor in self.anchors:
            if anchor.name == name:
                return anchor
        raise LookupError(f"no anchor {name!r}")

    def sheet(self, name: str) -> Sheet:
        for sheet in self.sheets:
            if sheet.name == name:
                return sheet
        raise LookupError(f"no sheet {name!r}")


Node = Part | Block | Row | Cell

KIND: dict[type, str] = {Paragraph: "p", Table: "table", Section: "section"}


def locate(document: Document, path: Path) -> Node | CellValue:
    """The node a path names (model.md section 3), or ``LookupError``."""
    if not path or not isinstance(path[0], str) or len(path) % 2 == 0:
        raise LookupError(f"malformed path {list(path)!r}")
    if path[0] == "sheet":
        if (
            len(path) != 3
            or not isinstance(path[1], str)
            or not isinstance(path[2], str)
        ):
            raise LookupError(f"malformed sheet path {list(path)!r}")
        try:
            return document.sheet(path[1]).cells[path[2]]
        except KeyError as missing:
            raise LookupError(f"{list(path)!r}: no such cell") from missing
    node: Node = document.part(path[0])
    for kind, index in zip(path[1::2], path[2::2], strict=True):
        if not isinstance(kind, str) or not isinstance(index, int):
            raise LookupError(f"malformed path {list(path)!r}")
        candidates: tuple[Node, ...]
        if isinstance(node, Part | Section | Cell):
            candidates = tuple(b for b in node.blocks if KIND[type(b)] == kind)
        elif isinstance(node, Table) and kind == "row":
            candidates = node.rows
        elif isinstance(node, Row) and kind == "cell":
            candidates = node.cells
        else:
            raise LookupError(f"{list(path)!r}: nothing of kind {kind!r} here")
        if not 0 <= index < len(candidates):
            raise LookupError(f"{list(path)!r}: no {kind!r} number {index}")
        node = candidates[index]
    return node


# --------------------------------------------------------------------------
# JSON form
# --------------------------------------------------------------------------


def paragraphs(document: Document) -> Iterator[tuple[Path, Paragraph]]:
    """Every paragraph with its path, in document order, through tables and sections."""
    for part in document.parts:
        yield from _walk(part.blocks, (part.name,))


def _walk(blocks: tuple[Block, ...], prefix: Path) -> Iterator[tuple[Path, Paragraph]]:
    counts = {"p": 0, "table": 0, "section": 0}
    for block in blocks:
        kind = KIND[type(block)]
        path: Path = (*prefix, kind, counts[kind])
        counts[kind] += 1
        if isinstance(block, Paragraph):
            yield path, block
        elif isinstance(block, Section):
            yield from _walk(block.blocks, path)
        else:
            for row_index, row in enumerate(block.rows):
                for cell_index, cell in enumerate(row.cells):
                    yield from _walk(
                        cell.blocks, (*path, "row", row_index, "cell", cell_index)
                    )


def to_json(document: Document) -> Json:
    """The document in the JSON form of model.md section 5; ``changes`` only when a
    draft has tracked changes."""
    out: dict[str, Json] = {
        "reader": document.reader,
        "parts": [
            {"name": part.name, "blocks": [_block_json(b) for b in part.blocks]}
            for part in document.parts
        ],
        "anchors": [_anchor_json(anchor) for anchor in document.anchors],
        "sheets": [
            {
                "name": sheet.name,
                "epoch": sheet.epoch,
                "cells": {
                    address: _cell_json(cell)
                    for address, cell in sorted(sheet.cells.items())
                },
            }
            for sheet in document.sheets
        ],
    }
    if document.changes:
        out["changes"] = [
            {"path": list(c.path), "original": c.original, "accepted": c.accepted}
            for c in document.changes
        ]
    return out


def _block_json(block: Block) -> dict[str, Json]:
    if isinstance(block, Paragraph):
        out: dict[str, Json] = {
            "kind": "p",
            "text": block.text,
            "runs": [_run_json(run) for run in block.runs],
        }
        _properties(out, block, ("style", "label", "indent"))
        if block.objects:
            out["objects"] = list(block.objects)
        if block.fields:
            out["fields"] = [[s, e] for s, e in block.fields]
        return out
    if isinstance(block, Table):
        return {
            "kind": "table",
            "rows": [
                {
                    "cells": [
                        {"blocks": [_block_json(b) for b in cell.blocks]}
                        for cell in row.cells
                    ]
                }
                for row in block.rows
            ],
        }
    return {
        "kind": "section",
        "anchor": block.anchor,
        "blocks": [_block_json(b) for b in block.blocks],
    }


_RUN_KEYS = ("font", "size", "bold", "italic", "caps")


def _run_json(run: Run) -> dict[str, Json]:
    out = _properties({"text": run.text}, run, _RUN_KEYS)
    if run.resolved is not None:
        resolved = _properties({}, run.resolved, _RUN_KEYS)
        if resolved:
            out["resolved"] = resolved
    return out


def _properties(
    out: dict[str, Json], source: object, keys: tuple[str, ...]
) -> dict[str, Json]:
    for key in keys:
        value = getattr(source, key)
        if value is not None:
            out[key] = cast(Json, value)
    return out


def _anchor_json(anchor: Anchor) -> dict[str, Json]:
    out: dict[str, Json] = {"name": anchor.name, "path": list(anchor.path)}
    if anchor.start is not None:
        out["start"] = anchor.start
        out["end"] = anchor.end
    return out


def _cell_json(cell: CellValue) -> dict[str, Json]:
    out: dict[str, Json] = {"value": cell.value}
    if cell.formula is not None:
        out["formula"] = cell.formula
    if cell.error is not None:
        out["error"] = cell.error
    return out


def from_json(value: Json) -> Document:
    """A document from its JSON form. Raises ``ValueError`` on a malformed form."""
    doc = _obj(value, "document")
    return Document(
        reader=_str(doc.get("reader"), "reader"),
        parts=tuple(_part(part) for part in _list(doc.get("parts"), "parts")),
        anchors=tuple(_anchor(a) for a in _list(doc.get("anchors", []), "anchors")),
        sheets=tuple(_sheet(s) for s in _list(doc.get("sheets", []), "sheets")),
        changes=tuple(_change(c) for c in _list(doc.get("changes", []), "changes")),
    )


def _change(value: Json) -> Change:
    change = _obj(value, "change")
    path = tuple(
        p if isinstance(p, int) and not isinstance(p, bool) else _str(p, "path element")
        for p in _list(change.get("path"), "change path")
    )
    return Change(
        path,
        _str(change.get("original"), "change original"),
        _str(change.get("accepted"), "change accepted"),
    )


def _obj(value: Json, what: str) -> dict[str, Json]:
    if not isinstance(value, dict):
        raise ValueError(f"model: {what} must be an object")
    return value


def _list(value: Json, what: str) -> list[Json]:
    if not isinstance(value, list):
        raise ValueError(f"model: {what} must be an array")
    return value


def _str(value: Json, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"model: {what} must be a string")
    return value


def _opt_str(value: Json, what: str) -> str | None:
    return None if value is None else _str(value, what)


def _part(value: Json) -> Part:
    part = _obj(value, "part")
    return Part(_str(part.get("name"), "part name"), _blocks(part.get("blocks")))


def _blocks(value: Json) -> tuple[Block, ...]:
    return tuple(_block(b) for b in _list(value, "blocks"))


def _span_pair(value: Json) -> tuple[int, int]:
    pair = _list(value, "field span")
    if len(pair) != 2 or not all(
        isinstance(x, int) and not isinstance(x, bool) for x in pair
    ):
        raise ValueError("a field span is two integers")
    return cast(int, pair[0]), cast(int, pair[1])


def _block(value: Json) -> Block:
    block = _obj(value, "block")
    kind = block.get("kind")
    if kind == "p":
        runs = tuple(_run(r) for r in _list(block.get("runs"), "runs"))
        objects = tuple(
            _str(o, "object") for o in _list(block.get("objects", []), "objects")
        )
        return Paragraph(
            text=_str(block.get("text"), "text"),
            runs=runs,
            style=_opt_str(block.get("style"), "style"),
            label=_opt_str(block.get("label"), "label"),
            indent=_opt_str(block.get("indent"), "indent"),
            objects=objects,
            fields=tuple(
                _span_pair(f) for f in _list(block.get("fields", []), "fields")
            ),
        )
    if kind == "table":
        return Table(
            tuple(
                Row(
                    tuple(
                        Cell(_blocks(_obj(cell, "cell").get("blocks")))
                        for cell in _list(_obj(row, "row").get("cells"), "cells")
                    )
                )
                for row in _list(block.get("rows"), "rows")
            )
        )
    if kind == "section":
        return Section(
            _str(block.get("anchor"), "section anchor"), _blocks(block.get("blocks"))
        )
    raise ValueError(f"model: unknown block kind {kind!r}")


def _run(value: Json) -> Run:
    run = _obj(value, "run")
    resolved = run.get("resolved")
    direct = _looks(run)
    return Run(
        text=_str(run.get("text"), "run text"),
        font=direct.font,
        size=direct.size,
        bold=direct.bold,
        italic=direct.italic,
        caps=direct.caps,
        resolved=None if resolved is None else _looks(_obj(resolved, "resolved")),
    )


def _looks(value: dict[str, Json]) -> Looks:
    return Looks(
        font=_opt_str(value.get("font"), "font"),
        size=_opt_str(value.get("size"), "size"),
        bold=_flag(value.get("bold"), "bold"),
        italic=_flag(value.get("italic"), "italic"),
        caps=_flag(value.get("caps"), "caps"),
    )


def _flag(value: Json, what: str) -> bool | None:
    if value is not None and not isinstance(value, bool):
        raise ValueError(f"model: {what} must be a boolean")
    return value


def _anchor(value: Json) -> Anchor:
    anchor = _obj(value, "anchor")
    path = tuple(
        p if isinstance(p, int) and not isinstance(p, bool) else _str(p, "path element")
        for p in _list(anchor.get("path"), "anchor path")
    )
    start, end = anchor.get("start"), anchor.get("end")
    if (start is not None and not isinstance(start, int)) or (
        end is not None and not isinstance(end, int)
    ):
        raise ValueError("model: anchor start and end must be integers")
    return Anchor(_str(anchor.get("name"), "anchor name"), path, start, end)


def _sheet(value: Json) -> Sheet:
    sheet = _obj(value, "sheet")
    cells: dict[str, CellValue] = {}
    for address, cell_value in _obj(sheet.get("cells"), "cells").items():
        cell = _obj(cell_value, "cell")
        raw = cell.get("value")
        if raw is not None and not isinstance(raw, str | bool):
            raise ValueError("model: a cell value is text, a flag or null")
        cells[address] = CellValue(
            raw,
            _opt_str(cell.get("formula"), "formula"),
            _opt_str(cell.get("error"), "error"),
        )
    return Sheet(
        _str(sheet.get("name"), "sheet name"),
        cells,
        _str(sheet.get("epoch", "1900"), "epoch"),
    )
