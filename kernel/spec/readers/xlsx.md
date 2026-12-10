# The xlsx reader

Status: specified 2026-12-09 (M1 PR 1.5). Budget: 300 lines (ADR 0001).
Reference implementation: `mathlex_kernel.readers.xlsx`. Vectors:
`conformance/vectors/readers/xlsx/`.

Reads Excel workbooks into sheets of raw cells (`model.md` §1). It reads what
the file **stores**, never what Excel would **display**: no number formats,
no dates rendered, no rounding. Display rounding is a derivation the kernel
re-runs (ADR 0001).

## 1. The package

`opc.md` applies. The main part is the workbook. Its `sharedStrings`
relationship, when present, gives the shared string table; its `worksheet`
relationships give the sheets.

## 2. Sheets

Every `w:sheet` in the workbook, in workbook order, whose relationship is a
`worksheet` becomes a sheet with that name. Chart sheets and other kinds are
skipped and leave no sheet. The **epoch** of every sheet is `1904` when
`workbookPr/@date1904` is set and not `0` or `false`, else `1900`; a date
serial is interpreted by a derivation, never here.

## 3. Cells

Every `c` element in a sheet, in file order, becomes a cell at its `r`
address. A cell without `r` is refused: `unsupported`. The cell's value
follows its type `t` (default `n`):

| `t` | Value |
|---|---|
| `n` or absent | the `v` text parsed as an exact decimal and written in plain notation: `1E-05` → `0.00001`, `4.5000000000000002E-2` → `0.045000000000000002`, `3.50` → `3.50`. Not a number: `xml` |
| `s` | the shared string at index `v`; out of range: `xml` |
| `str`, `d` | the `v` text as given |
| `b` | `true` when `v` is `1`, else `false` |
| `inlineStr` | the concatenated `t` texts of `is` |
| `e` | value null; `error` is the `v` text (`#DIV/0!`, `#N/A`) |
| anything else | refused: `unsupported` |

A cell with no `v` (and not `inlineStr`) has value null. A shared string is
the concatenation of its `t` elements and the `t` elements of its rich-text
runs `r`; phonetic runs `rPh` are skipped.

## 4. Formulas

A cell with an `f` element is a **formula cell**: `formula` is the `f` text
as stored (no leading `=`), and its value, when present, is the **cached
result** the last application to save the file computed. The kernel treats a
cached value as such (K-13): a claim citing it stops at Assumed unless it
cites the inputs with a derivation. A formula cell with no `v` has formula
text and value null, which is what a file written without recalculation
looks like.

A **shared formula** (`f/@t="shared"`, `@si`) stores its text once, on the
first cell of the group; later cells of the group carry an empty `f`. The
reader gives every cell of the group the group's text. A dependent met before
its master has formula `""`.

## 5. Defined names

Each `definedName` whose text is a single-cell reference
(`Sheet!$B$4`, `'Rent Roll'!A1`) to a sheet that exists becomes an anchor
`name:<name>` with path `["sheet", <sheet>, <cell>]`. A name scoped to a
sheet (`localSheetId`) is `name:<sheet name>!<name>`. Built-in names
(`_xlnm.*`), range references and references to missing sheets yield
nothing. Two anchors with the same name: `duplicate_anchor`.

## 6. Output

No parts. Anchors in workbook order. Sheets in workbook order, each with its
cells by address and its epoch. The reader name is `xlsx`.

## 7. Vectors

`conformance/vectors/readers/xlsx/<case>.xlsx` with `<case>.json` holding either
`document` (model JSON form) or `error` (a code). Built by
`kernel/tests/build_xlsx_vectors.py` from SpreadsheetML fragments with fixed
zip timestamps; a test fails if the committed files differ from a fresh
build. Expected documents were produced by the reference reader and reviewed
by hand, with targeted assertions in `test_xlsx_reader.py`.
