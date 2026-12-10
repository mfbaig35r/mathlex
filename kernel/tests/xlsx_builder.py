"""Builds small, deterministic .xlsx packages from SpreadsheetML fragments. Tests and vectors only."""

from __future__ import annotations

import io
import zipfile

S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
PKG_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


class XlsxBuilder:
    """Accumulates sheets, strings and names, then zips them in a fixed order."""

    def __init__(self, *, date1904: bool = False) -> None:
        self.date1904 = date1904
        self.sheets: list[tuple[str, str, str]] = []  # (name, kind, inner xml)
        self.strings: list[str] | None = None
        self.names: list[str] = []
        self.main_relationship = "officeDocument"
        self.drop_sheet_parts = False
        self.doctype = False

    def sheet(self, name: str, rows: str) -> None:
        self.sheets.append((name, "worksheet", rows))

    def chartsheet(self, name: str) -> None:
        self.sheets.append((name, "chartsheet", ""))

    def shared_strings(self, *items: str) -> None:
        """Each item is the inner XML of one ``si`` element."""
        self.strings = list(items)

    def defined_name(
        self, name: str, reference: str, *, local_sheet: int | None = None
    ) -> None:
        scope = f' localSheetId="{local_sheet}"' if local_sheet is not None else ""
        self.names.append(
            f'<definedName name="{name}"{scope}>{reference}</definedName>'
        )

    def build(self) -> bytes:
        files: dict[str, bytes] = {}
        workbook_rels: list[str] = []
        sheet_elements: list[str] = []
        for index, (name, kind, inner) in enumerate(self.sheets, start=1):
            rid = f"rId{index}"
            folder = "worksheets" if kind == "worksheet" else "chartsheets"
            target = f"{folder}/sheet{index}.xml"
            workbook_rels.append(
                f'<Relationship Id="{rid}" Type="{REL}{kind}" Target="{target}"/>'
            )
            sheet_elements.append(
                f'<sheet name="{name}" sheetId="{index}" r:id="{rid}"/>'
            )
            if not self.drop_sheet_parts:
                root = "worksheet" if kind == "worksheet" else "chartsheet"
                body = f"<sheetData>{inner}</sheetData>" if kind == "worksheet" else ""
                files[f"xl/{target}"] = (
                    f'{HEADER}<{root} xmlns="{S_NS}">{body}</{root}>'
                ).encode()
        if self.strings is not None:
            workbook_rels.append(
                f'<Relationship Id="rId900" Type="{REL}sharedStrings" Target="sharedStrings.xml"/>'
            )
            items = "".join(f"<si>{item}</si>" for item in self.strings)
            files["xl/sharedStrings.xml"] = (
                f'{HEADER}<sst xmlns="{S_NS}" count="{len(self.strings)}" uniqueCount="{len(self.strings)}">{items}</sst>'
            ).encode()
        properties = '<workbookPr date1904="1"/>' if self.date1904 else "<workbookPr/>"
        names = (
            f"<definedNames>{''.join(self.names)}</definedNames>" if self.names else ""
        )
        prefix = (
            f'{HEADER}<!DOCTYPE workbook [<!ENTITY e "x">]>' if self.doctype else HEADER
        )
        files["xl/workbook.xml"] = (
            f'{prefix}<workbook xmlns="{S_NS}" xmlns:r="{R_NS}">{properties}'
            f"<sheets>{''.join(sheet_elements)}</sheets>{names}</workbook>"
        ).encode()
        files["xl/_rels/workbook.xml.rels"] = (
            f'{HEADER}<Relationships xmlns="{PKG_NS}">{"".join(workbook_rels)}</Relationships>'
        ).encode()
        files["_rels/.rels"] = (
            f'{HEADER}<Relationships xmlns="{PKG_NS}"><Relationship Id="rId1" '
            f'Type="{REL}{self.main_relationship}" Target="xl/workbook.xml"/></Relationships>'
        ).encode()
        files["[Content_Types].xml"] = (
            f'{HEADER}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/></Types>'
        ).encode()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(files):
                info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0
                archive.writestr(info, files[name])
        return buffer.getvalue()


def row(number: int, *cells: str) -> str:
    return f'<row r="{number}">{"".join(cells)}</row>'


def c(
    reference: str,
    value: str | None = None,
    kind: str | None = None,
    formula: str | None = None,
    **attributes: str,
) -> str:
    """A cell. ``formula`` is the whole ``f`` element's inner XML and attributes, if any."""
    attrs = (
        f' r="{reference}"'
        + (f' t="{kind}"' if kind else "")
        + "".join(f' {k}="{v}"' for k, v in attributes.items())
    )
    inner = (formula or "") + (f"<v>{value}</v>" if value is not None else "")
    return f"<c{attrs}>{inner}</c>" if inner else f"<c{attrs}/>"


def f(text: str = "", **attributes: str) -> str:
    attrs = "".join(f' {k}="{v}"' for k, v in attributes.items())
    return f"<f{attrs}>{text}</f>" if text else f"<f{attrs}/>"


def inline(text: str) -> str:
    return f"<is><t>{text}</t></is>"
