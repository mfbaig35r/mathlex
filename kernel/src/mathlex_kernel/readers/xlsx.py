"""The xlsx reader: raw cell values from Excel workbooks (``kernel/spec/readers/xlsx.md``).

Sheets of cells with the values the file stores, never display text. A
formula cell carries its formula, so the kernel knows its value is a cached
result (K-13). Single-cell defined names become anchors.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from mathlex_kernel.core.model import Anchor, CellValue, Document, ReaderError, Sheet
from mathlex_kernel.core.opc import Package, R

NAME = "xlsx"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
CELL_REFERENCE = re.compile(
    r"^(?:'((?:[^']|'')+)'|([^'!]+))!\$?([A-Z]{1,3})\$?([1-9][0-9]{0,6})$"
)


def read(data: bytes) -> Document:
    """Read a .xlsx into a document of sheets, or raise :class:`ReaderError`."""
    package = Package(data)
    workbook_part = package.main_part()
    workbook = package.xml(workbook_part)
    properties = workbook.find(S + "workbookPr")
    epoch = (
        "1904"
        if properties is not None and _flag(properties.get("date1904"))
        else "1900"
    )
    strings = _shared_strings(package, workbook_part)
    names: list[str] = []
    sheets: list[Sheet] = []
    for element in workbook.iter(S + "sheet"):
        name = element.get("name", "")
        names.append(name)
        relationship = package.relationship(workbook_part, element.get(R + "id", ""))
        if relationship.kind != "worksheet":
            continue
        cells = _cells(package.xml(relationship.target), strings, relationship.target)
        sheets.append(Sheet(name, cells, epoch))
    document = Document(NAME, (), (), tuple(sheets))
    return Document(
        NAME, (), tuple(_defined_names(workbook, names, document)), tuple(sheets)
    )


def _flag(value: str | None) -> bool:
    return value is not None and value not in ("0", "false")


def _shared_strings(package: Package, workbook_part: str) -> list[str]:
    strings: list[str] = []
    for target in package.related(workbook_part, "sharedStrings")[:1]:
        for item in package.xml(target).iter(S + "si"):
            text = []
            for child in item:
                if child.tag == S + "t":
                    text.append(child.text or "")
                elif child.tag == S + "r":
                    text.extend(t.text or "" for t in child.iter(S + "t"))
            strings.append("".join(text))
    return strings


def _cells(sheet: ET.Element, strings: list[str], part: str) -> dict[str, CellValue]:
    cells: dict[str, CellValue] = {}
    shared: dict[str, str] = {}
    for cell in sheet.iter(S + "c"):
        reference = cell.get("r")
        if not reference:
            raise ReaderError("unsupported", f"{part!r} has a cell without an address")
        formula = None
        f = cell.find(S + "f")
        if f is not None:
            formula = f.text or ""
            group = f.get("si")
            if f.get("t") == "shared" and group is not None:
                if formula:
                    shared[group] = formula
                else:
                    formula = shared.get(group, "")
        v = cell.find(S + "v")
        raw = None if v is None else (v.text or "")
        value, error = _value(
            cell.get("t", "n"), raw, cell.find(S + "is"), strings, part, reference
        )
        cells[reference] = CellValue(value, formula, error)
    return cells


def _value(
    kind: str,
    raw: str | None,
    inline: ET.Element | None,
    strings: list[str],
    part: str,
    reference: str,
) -> tuple[str | bool | None, str | None]:
    if kind == "inlineStr":
        return (
            ""
            if inline is None
            else "".join(t.text or "" for t in inline.iter(S + "t"))
        ), None
    if raw is None:
        return None, None
    if kind == "s":
        try:
            return strings[int(raw)], None
        except (ValueError, IndexError) as problem:
            raise ReaderError(
                "xml", f"{part!r} {reference}: no shared string {raw!r}"
            ) from problem
    if kind in ("str", "d"):
        return raw, None
    if kind == "b":
        return raw == "1", None
    if kind == "e":
        return None, raw
    if kind == "n":
        try:
            return format(Decimal(raw), "f"), None
        except InvalidOperation as problem:
            raise ReaderError(
                "xml", f"{part!r} {reference}: {raw!r} is not a number"
            ) from problem
    raise ReaderError("unsupported", f"{part!r} {reference}: cell type {kind!r}")


def _defined_names(
    workbook: ET.Element, names: list[str], document: Document
) -> list[Anchor]:
    anchors: list[Anchor] = []
    for defined in workbook.iter(S + "definedName"):
        name = defined.get("name", "")
        match = CELL_REFERENCE.match(defined.text or "")
        if name.startswith("_xlnm.") or match is None:
            continue
        sheet = (match.group(1) or "").replace("''", "'") or match.group(2)
        local = defined.get("localSheetId")
        if local is not None and local.isdigit() and int(local) < len(names):
            name = f"{names[int(local)]}!{name}"
        anchor = Anchor(
            f"name:{name}", ("sheet", sheet, match.group(3) + match.group(4))
        )
        try:
            document.sheet(sheet)
        except LookupError:
            continue
        if any(existing.name == anchor.name for existing in anchors):
            raise ReaderError(
                "duplicate_anchor", f"defined name {name!r} appears twice"
            )
        anchors.append(anchor)
    return anchors
