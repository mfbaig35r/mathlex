"""Builds the xlsx reader vectors in ``conformance/vectors/readers/xlsx/`` (xlsx.md §7)."""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

from xlsx_builder import XlsxBuilder, c, f, inline, row

from mathlex_kernel.core import model
from mathlex_kernel.readers import xlsx

VECTORS = (
    Path(__file__).resolve().parents[2] / "conformance" / "vectors" / "readers" / "xlsx"
)


def _values(b: XlsxBuilder) -> None:
    b.shared_strings("<t>Term</t>", "<t>Northwind Holdings LLC</t>")
    b.sheet(
        "Terms",
        row(
            1,
            c("A1", "0", "s"),
            c("B1", "3"),
            c("C1", "1", "b"),
            c("D1", None, "inlineStr", inline("inline text")),
            c("E1", "text result", "str"),
            c("F1", s="2"),
            c("G1", "1E-05"),
            c("H1", "4.5000000000000002E-2"),
            c("I1", "-12.50"),
            c("J1", "0", "b"),
            c("K1", "2026-12-09", "d"),
            c("L1", "1"),
        )
        + row(2, c("A2", "1", "s"), c("B2", "1250000")),
    )


def _rich_strings(b: XlsxBuilder) -> None:
    b.shared_strings(
        '<r><t>Rich</t></r><r><rPr><b/></rPr><t xml:space="preserve"> text</t></r>',
        '<t>plain</t><rPh sb="0" eb="1"><t>skip me</t></rPh>',
        "",
    )
    b.sheet("S", row(1, c("A1", "0", "s"), c("B1", "1", "s"), c("C1", "2", "s")))


def _formulas(b: XlsxBuilder) -> None:
    b.sheet(
        "Calc",
        row(
            1,
            c("A1", "3"),
            c("B1", "36", formula=f("A1*12")),
            c("C1", None, formula=f("A1*2")),
            c("D1", "6", formula=f("A1*2", t="shared", si="0", ref="D1:D3")),
        )
        + row(
            2,
            c("A2", "4"),
            c("D2", "8", formula=f(t="shared", si="0")),
            c("E2", "#DIV/0!", "e", formula=f("A2/0")),
        )
        + row(
            3,
            c("A3", "5"),
            c("D3", "10", formula=f(t="shared", si="0")),
            c("E3", None, formula=f(t="shared", si="7")),
            c("F3", "1", formula=f("SUM(A1:A3)", t="array", ref="F3")),
        )
        + row(4, c("A4", "#N/A", "e")),
    )


def _two_sheets_and_chartsheet(b: XlsxBuilder) -> None:
    b.shared_strings("<t>Unit</t>")
    b.sheet("Terms", row(1, c("A1", "1")))
    b.chartsheet("Chart")
    b.sheet("Rent Roll", row(1, c("A1", "0", "s"), c("B1", "1450")))


def _date1904(b: XlsxBuilder) -> None:
    b.sheet("Dates", row(1, c("A1", "45999")))


def _defined_names(b: XlsxBuilder) -> None:
    b.sheet("Terms", row(4, c("B4", "4250000")))
    b.sheet("Rent Roll", row(1, c("A1", "x", "str")))
    b.defined_name("LoanAmount", "Terms!$B$4")
    b.defined_name("FirstUnit", "'Rent Roll'!A1")
    b.defined_name("Local", "Terms!$B$4", local_sheet=1)
    b.defined_name("Units", "'Rent Roll'!$A$1:$C$9")
    b.defined_name("_xlnm.Print_Area", "Terms!$A$1:$D$20", local_sheet=0)
    b.defined_name("Missing", "Nowhere!$A$1")


def _no_workbook(b: XlsxBuilder) -> None:
    b.sheet("S", "")
    b.main_relationship = "styles"


def _missing_sheet_part(b: XlsxBuilder) -> None:
    b.sheet("S", "")
    b.drop_sheet_parts = True


def _dtd(b: XlsxBuilder) -> None:
    b.sheet("S", row(1, c("A1", "1")))
    b.doctype = True


def _duplicate_name(b: XlsxBuilder) -> None:
    b.sheet("S", row(1, c("A1", "1"), c("B1", "2")))
    b.defined_name("Same", "S!$A$1")
    b.defined_name("Same", "S!$B$1")


def _simple(
    rows: str, *, strings: tuple[str, ...] = ()
) -> Callable[[XlsxBuilder], None]:
    def build(b: XlsxBuilder) -> None:
        if strings:
            b.shared_strings(*strings)
        b.sheet("S", rows)

    return build


CASES: dict[str, tuple[Callable[[XlsxBuilder], None], str | None, bool]] = {
    "values": (_values, None, False),
    "rich-strings": (_rich_strings, None, False),
    "formulas": (_formulas, None, False),
    "two-sheets-and-chartsheet": (_two_sheets_and_chartsheet, None, False),
    "date1904": (_date1904, None, True),
    "defined-names": (_defined_names, None, False),
    "no-workbook": (_no_workbook, "missing_part", False),
    "missing-sheet-part": (_missing_sheet_part, "missing_part", False),
    "bad-cell-type": (_simple(row(1, c("A1", "1", "zzz"))), "unsupported", False),
    "cell-without-address": (
        _simple('<row r="1"><c><v>1</v></c></row>'),
        "unsupported",
        False,
    ),
    "shared-string-out-of-range": (
        _simple(row(1, c("A1", "5", "s")), strings=("<t>only</t>",)),
        "xml",
        False,
    ),
    "bad-number": (_simple(row(1, c("A1", "twelve"))), "xml", False),
    "duplicate-name": (_duplicate_name, "duplicate_anchor", False),
    "dtd": (_dtd, "dtd", False),
}


def build_case(name: str) -> bytes:
    builder = XlsxBuilder(date1904=CASES[name][2])
    CASES[name][0](builder)
    return builder.build()


def build(root: Path) -> None:
    """Write every case under ``root``, replacing what is there."""
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    for name, (_, error, _) in CASES.items():
        data = build_case(name)
        (root / f"{name}.xlsx").write_bytes(data)
        expected: dict[str, object]
        if error is None:
            expected = {"document": model.to_json(xlsx.read(data))}
        else:
            try:
                xlsx.read(data)
            except model.ReaderError as failure:
                if failure.code != error:
                    raise AssertionError(
                        f"{name}: expected {error}, got {failure.code}"
                    ) from failure
            else:
                raise AssertionError(f"{name}: expected refusal {error}, but it read")
            expected = {"error": error}
        (root / f"{name}.json").write_bytes(
            (json.dumps(expected, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        )
    (root / "not-a-zip.xlsx").write_bytes(b"This is not a zip archive.\n")
    (root / "not-a-zip.json").write_bytes(b'{\n  "error": "not_zip"\n}\n')


def main() -> int:
    build(VECTORS)
    sys.stdout.write(f"wrote {len(CASES) + 1} xlsx vectors to {VECTORS}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
