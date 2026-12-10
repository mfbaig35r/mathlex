# The docx reader

Status: specified 2026-12-09 (M1 PR 1.4, the M1 subset). Budget: 900 lines
(ADR 0001; numbering and style resolution are M3 and are expected to need a
raise). Reference implementation: `mathlex_kernel.readers.docx`. Vectors:
`conformance/vectors/readers/docx/`.

Reads Word documents (WordprocessingML in an OPC zip) into the document
model (`model.md`). Readers are most of the trusted code, so this one takes
only a defined subset and **refuses** everything else by name. A refused
document is reported, never misread.

## 1. The package

`opc.md` applies: zip limits, DTD refusal, XML depth, relationships and the
main part. The main part is the Word document.

## 2. Parts

In this order:

1. `body`: the children of `w:body`.
2. `header:<n>` and `footer:<n>`: each distinct header or footer part, in the
   order its first `w:headerReference` or `w:footerReference` appears in the
   main part, numbered from 1 separately for headers and footers.
   Unreferenced header and footer parts are ignored.
3. `footnotes`, then `endnotes`: when the main part has that relationship.
   Each note except separators (`separator`, `continuationSeparator`,
   `continuationNotice`) is a **section** block with anchor `footnote:<id>`
   or `endnote:<id>`.
4. `textbox:<n>`: one part per text box, numbered in the order text boxes are
   met while reading the parts above (and inside earlier text boxes). A text
   box leaves nothing in the paragraph that holds it.

No sheets.

## 3. Blocks

Among the children of a body, header, footer, note, cell, text box or block
content control:

| Element | Becomes |
|---|---|
| `w:p` | a paragraph (§4) |
| `w:tbl` | a table; `w:tr` rows; `w:tc` cells of blocks |
| `w:sdt` with a `w:tag` | a **section** with anchor `tag:<val>` holding its `w:sdtContent` blocks |
| `w:sdt` without a tag | transparent: its content blocks join the parent |
| `w:customXml`, `w:smartTag`, `w:hyperlink`, `w:fldSimple`, `w:dir`, `w:bdo` | transparent |
| `w:sectPr`, `w:bookmarkStart`, `w:bookmarkEnd`, `w:proofErr`, `w:tblPr`, `w:tblGrid`, `w:trPr`, `w:tblPrEx`, `w:tcPr`, `w:pPr`, `w:sdtPr`, `w:sdtEndPr`, `w:smartTagPr`, comment range marks | ignored |
| anything else | refused: `unsupported_element` |

Inside a table, a `w:sdt` wrapping rows yields, when tagged, an anchor on the
**first** row it wraps (path `[…, "row", i]`); inside a row, one wrapping
cells yields an anchor on the first cell. Their content is read as if
unwrapped. Bookmarks are not anchors in M1.

## 4. Paragraphs and runs

A paragraph's `style` is `w:pPr/w:pStyle/@w:val` and its `indent` is
`w:pPr/w:ind/@w:left` (else `@w:start`), both as given. `label` is not
computed in M1. Among a paragraph's children, `w:r` is a run; `w:sdt` is an
inline control whose content is read in place and, when tagged, yields an
anchor `tag:<val>` spanning the text its content produced
(`[start, end)` in the paragraph); the transparent and ignored elements of §3
behave the same; `mc:AlternateContent` is replaced by the children of its
`mc:Fallback` (missing: `unsupported_element`); anything else is refused.

Within a run, in document order:

| Element | Canonical text |
|---|---|
| `w:t` | its text, whitespace kept |
| `w:tab`, `w:ptab` | `\t` |
| `w:br` (any type), `w:cr` | `\n` |
| `w:noBreakHyphen` | U+2011 |
| `w:softHyphen` | U+00AD |
| `w:sym` | the code point of `@w:char` (hex) |
| `w:drawing`, `w:pict` | §5 |
| `mc:AlternateContent` | its `mc:Fallback` children, read as run children |
| `w:fldChar`, `w:instrText` | fields, §6; no text |
| `w:rPr`, note references and marks, separators, `w:lastRenderedPageBreak`, `w:annotationRef`, `w:pgNum`, comment marks | nothing |
| anything else (`w:object`, `w:ruby`, date elements, …) | refused: `unsupported_element` |

A run's **properties** are its own `w:rPr` only (direct formatting; style
resolution is M3): `font` is `w:rFonts/@w:ascii` (else `@w:hAnsi`); `size`
is `w:sz/@w:val` half-points as points (`"22"` → `"11"`, `"21"` → `"10.5"`);
`bold`, `italic`, `caps` are `w:b`, `w:i`, `w:caps`: absent → unset, present
→ true unless `@w:val` is `0`, `false` or `off`. Adjacent pieces with equal
properties merge into one run; empty pieces are dropped.

## 5. Drawings and pictures

- A drawing or picture containing `w:txbxContent` is a **text box** (§2.4).
- Otherwise, one containing `a:blip/@r:embed` (drawing) or
  `v:imagedata/@r:id` (picture) is an **embedded object**: U+FFFC in the text
  and the content address of the image part's bytes in `objects`.
- Otherwise a `w:pict` (VML shapes, lines) contributes nothing, and a
  `w:drawing` contributes nothing when every `a:graphicData/@uri` is a
  picture, shape, group or canvas; any other kind (chart, diagram, OLE) is
  refused: `unsupported_drawing`.

## 6. Fields

`w:fldChar` with `begin` opens a field in its instruction state, `separate`
switches the innermost open field to its result state, `end` closes it. Text
counts only while every open field is in its result state, so field codes
never reach canonical text and a field with no result contributes nothing.
`w:fldSimple` is transparent: its children are the result. `w:instrText` is
never text.

The **result span** of every outermost field that produced text, `[start,
end)` in the paragraph's canonical text, is recorded in the paragraph's
`fields` (`model.md` §2), in document order; a `w:fldSimple` counts as a field.
Nested fields are inside their parent's span and are not recorded separately.
A field whose result is empty records nothing. The form check treats field
spans as holes on both sides (`forms.md` §2), so a page number, a
cross-reference or a table-of-contents entry that Word computes never
counts as form text. (M2 PR 2.3, from the template survey.)

## 7. Refusals that apply anywhere in a part

| Code | When |
|---|---|
| `tracked_changes` | any `w:ins`, `w:del`, `w:moveFrom`, `w:moveTo`, their range marks, `w:delText`, `w:delInstrText`, `w:cellIns`, `w:cellDel`, `w:cellMerge`, or any `w:*Change` element |
| `alt_chunk` | any `w:altChunk` |
| `unsupported_element` | any element in the math namespace |
| `comment_in_control` | a comment range mark or reference inside any `w:sdt` (comments outside controls are ignored) |
| `duplicate_anchor` | two anchors with the same name, across all parts |

## 8. Vectors

`conformance/vectors/readers/docx/<case>.docx` with `<case>.json` holding either
`document` (model JSON form) or `error` (a code). The packages are built by
`kernel/tests/build_docx_vectors.py` from WordprocessingML fragments with
fixed zip timestamps, and a test fails if the committed files differ from a
fresh build. The expected documents were produced by the reference
implementation and reviewed by hand, with targeted assertions in
`test_docx_reader.py` on the points that matter.

The public Freddie Mac SBL Loan Agreement form (`corpus/public/`) is a real
Word document the reader must read without refusal; its shape is asserted in
the tests.
