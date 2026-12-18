# The abstract document model

Status: specified 2026-12-09 (M1 PR 1.3). Implements architecture §5 and
ADR 0004. Reference implementation: `mathlex_kernel.core.model`. Vectors:
`conformance/vectors/model/`.

Every reader turns one file format into this model, and the core kernel
works on nothing else. Two readers for the same format, in two kernels, must
produce the same model for the same bytes, so this document fixes it exactly.

## 1. Structure

- A **document** has a reader name, an ordered list of **parts**, an ordered
  list of **anchors**, and an ordered list of **sheets**.
- A **part** has a name and an ordered list of blocks. Part names are
  `body`, `header:<n>`, `footer:<n>`, `notes`, or others a reader's
  specification defines. A plain text document has only `body`.
- A **block** is one of:
  - a **paragraph** (`p`): canonical text (§2), its **runs**, and optional
    `style`, `label` (the computed numbering label, such as `Section 1.05`),
    `indent` (a decimal string), `fields` (the `[start, end)` spans of text a
    format computed rather than an author wrote, such as a field result), and
    `objects` (the hash of each embedded
    object, in order);
  - a **table**: rows of cells, each cell an ordered list of blocks;
  - a **section**: an anchor name and an ordered list of blocks. A section is
    a container the format marks as a unit (a block content control, an HTML
    element with an id).
- A **run** is a stretch of a paragraph's text with the presentation
  properties set on it directly, where the format has them: `font`, `size`
  (points, decimal string), `bold`, `italic`, `caps`. Where the reader
  resolves styles (docx, `readers/docx.md` §4), the run also carries
  `resolved`: the same five properties once every applicable style is
  applied, which is what the text looks like. Properties that are not known
  are absent; a `resolved` with none known is absent too. The runs' texts
  concatenate to the paragraph's text, exactly.
- An **anchor** names a place: a whole node by path (§3), or a span inside a
  paragraph by path, `start` and `end`. Anchor names are unique within a
  document. Each reader's specification says how its format's marks become
  anchors.
- A **sheet** has a name, an **epoch** (`1900` or `1904`, the workbook's
  date system, so date serials can be derived) and cells by A1 address. A
  cell holds a raw value: text, a flag, a number as a decimal string, or null
  for an empty cell. A formula cell also carries its formula text; its value
  is then the cached value and the kernel treats it as such (K-13). An error
  cell (`#DIV/0!`, `#N/A`) has a null value and the error text in `error`.

## 2. Canonical text

A paragraph's text is a sequence of Unicode scalar values in which:

- `\t` (U+0009) is a tab;
- `\n` (U+000A) is a manual line break within the paragraph;
- U+FFFC stands for one embedded object, whose hash is the next entry in
  `objects`;
- no other code point below U+0020, and not U+007F, appears.

Readers map their format's constructs onto exactly these (`readers/<format>.md`
says how). Text is **not** normalized: whitespace, case and quote characters
are kept as the format gives them, and only declared normalizations
(ADR 0006) may be applied later, by the core, visibly.

## 3. Paths

A path names a node from a part down:

```
[<part name>, (<kind>, <index>)*]
```

`kind` and `index` pairs descend one level each. Under a part, a section or
a cell, `kind` is `p`, `table` or `section`, and `index` counts the blocks
**of that kind** among the siblings, from 0. Under a table, `kind` is `row`;
under a row, `kind` is `cell`. So `["body", "p", 14]` is the fifteenth
paragraph among the body's top-level blocks, and
`["body", "table", 0, "row", 2, "cell", 1, "p", 0]` is the first paragraph
in the second cell of the third row of the first table. A path with no pairs
names the part. A malformed path, or one that names nothing, resolves to an
error, never to a neighbour.

A **cell path** names a cell of a sheet: `["sheet", <sheet name>, <A1
address>]`, exactly three elements. `sheet` is reserved and is never a part
name.

A **span** is a path to a paragraph plus `start` and `end`: code-point
offsets into its canonical text, `start` inclusive, `end` exclusive.

## 4. Invariants

- Runs concatenate to the paragraph's text.
- A paragraph has exactly one object hash per U+FFFC in its text.
- An anchor has both `start` and `end` or neither.
- Anchor names are unique within a document.

## 5. JSON form

The vectors, and anything that compares two kernels' readers, use this form:

```json
{
  "reader": "text",
  "parts": [
    { "name": "body", "blocks": [
      { "kind": "p", "text": "Title", "runs": [ { "text": "Title", "bold": true, "resolved": { "font": "Calibri", "size": "14", "bold": true } } ], "style": "h1" },
      { "kind": "table", "rows": [ { "cells": [ { "blocks": [ … ] } ] } ] },
      { "kind": "section", "anchor": "tag:riders", "blocks": [ … ] }
    ] }
  ],
  "anchors": [
    { "name": "h:Title", "path": ["body", "p", 0] },
    { "name": "tag:amount", "path": ["body", "p", 3], "start": 10, "end": 21 }
  ],
  "sheets": [
    { "name": "Terms", "epoch": "1900", "cells": {
      "A1": { "value": "Term" },
      "B1": { "value": "3" },
      "C1": { "value": "36", "formula": "B1*12" },
      "D1": { "value": null },
      "E1": { "value": null, "formula": "B1/0", "error": "#DIV/0!" }
    } }
  ]
}
```

A draft with tracked changes read in its accepted view also has `changes`
(`docx.md` §8), present only when there are some: `[{ "path": [...],
"original": "…", "accepted": "…" }]`, one per paragraph a change touched, in
document order.

Optional properties are present only when they have a value. Cells are
ordered by address. Everything else keeps document order. The form is
canonical JSON when hashed.

## 6. Vectors

`conformance/vectors/model/paths.json` holds one document in the JSON form and a list of
path cases, each either `{"path": […], "kind": "p", "text": "…"}` (or `kind`
`table`, `section`, `row`, `cell`, `part`, or `sheet_cell` with `value`) or `{"path": […], "error": true}`.
A kernel passes when resolving each path against the document gives the
named node or an error.
