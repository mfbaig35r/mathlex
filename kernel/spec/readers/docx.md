# The docx reader

Status: specified 2026-12-09 (M1 PR 1.4, the M1 subset); numbering added
2026-12-11 (M3 PR 3.1); style resolution 2026-12-11 (M3 PR 3.2). Budget:
900 lines (ADR 0001; the raise comes by amendment when a PR needs it). Reference implementation:
`mathlex_kernel.readers.docx`. Vectors: `conformance/vectors/readers/docx/`.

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
`w:pPr/w:ind/@w:left` (else `@w:start`), both as given. `label` is the
numbering label (§7) computed from the paragraph's own `w:pPr/w:numPr`, or,
when it has none, from the `w:pPr/w:numPr` of the nearest style in its
paragraph style chain (above) that has one; a `w:numId` of `0` on either
cancels numbering. Among a paragraph's children, `w:r` is a run; `w:sdt` is an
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

A run's **direct properties** are its own `w:rPr`: `font` is
`w:rFonts/@w:ascii` (else `@w:hAnsi`; else a theme role, `@w:asciiTheme` or
`@w:hAnsiTheme`, resolved through the theme part: a role starting `major`
is the major font's Latin typeface, any other the minor font's, and no theme
part means no font); `size` is `w:sz/@w:val` half-points as points (`"22"` →
`"11"`, `"21"` → `"10.5"`); `bold`, `italic`, `caps` are `w:b`, `w:i`,
`w:caps`: absent → unset, present → true unless `@w:val` is `0`, `false` or
`off`.

A run's **resolved properties** (`model.md` §1, `resolved`; M3 PR 3.2) are
the same five once its styles are applied, in this order, a set property
winning over what came before: the document defaults
(`w:docDefaults/w:rPrDefault/w:rPr` in the styles part); for a run inside a
table, the table's style (`w:tblPr/w:tblStyle/@w:val`, else the default table
style) and the styles it is based on, root first; the paragraph's style
(`w:pStyle`, else the default paragraph style) and its bases, root first;
the run's character style (`w:rPr/w:rStyle/@w:val`, else the default
character style) and its bases, root first; then the direct properties. A
style's properties are its own `w:rPr`, read as direct properties are; a
style's bases follow `w:basedOn/@w:val` until a style that has none, one
the part does not define, or one already in the chain; the default of a
kind is the style of that `@w:type` with `@w:default` `1`. A nested table's
own style replaces the outer one for its cells. Without a styles part, the
resolved properties equal the direct ones. Known limits, M3 exit review:
conditional table-style formatting (`w:tblStylePr`) and numbering-level run
properties are not applied, and a toggle property set at two levels is
simply overridden rather than toggled.

Adjacent pieces with equal direct and resolved properties merge into one
run; empty pieces are dropped.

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

## 7. Numbering

The numbering part the main part relates to (`w:numbering`), when there is
one, defines **abstract lists** (`w:abstractNum`, by `@w:abstractNumId`), each
with **levels** (`w:lvl`, by `@w:ilvl`, 0 to 8) that carry a format
(`w:numFmt/@w:val`, default `decimal`), a pattern (`w:lvlText/@w:val`, default
empty), a start (`w:start/@w:val`, default 1) and whether numbering is legal
(`w:isLgl` present); and **lists** (`w:num`, by `@w:numId`), each pointing at
one abstract list (`w:abstractNumId/@w:val`) and optionally overriding levels
(`w:lvlOverride/@w:ilvl`): a `w:startOverride/@w:val` restarts that level, and
a nested `w:lvl` replaces the abstract level's definition for that list.

A paragraph whose `w:pPr/w:numPr` names a list (`w:numId/@w:val`) and a level
(`w:ilvl/@w:val`, default 0) is **numbered**: its `label` is the level's
pattern with each `%n` (n from 1 to 9) replaced by the count of level n−1,
formatted; the result is the label, or no label when it is empty. Counting
follows Word:

- counts belong to the **abstract** list, so lists sharing one continue the
  same sequence, in reading order across every part (§2);
- numbering a paragraph at level *i* sets that level's count to its start
  when it has not been counted since the last reset, else to one more, and
  resets every deeper level;
- the first time a list is used at a level it overrides with a start, that
  level's count restarts there;
- a level that has not been counted shows its start when a pattern names it
  (a `%1.%2` paragraph with no level-0 paragraph before it reads `1.1`), and a
  level the abstract list does not define shows nothing;
- with `w:isLgl`, every placeholder in that level's pattern renders in
  Arabic numerals: as `decimal` unless its own level's format is already
  `decimal` or `decimalZero`, which it keeps, so a heading whose section
  level is `decimalZero` reads `Section 1.01` under an `upperRoman` article.
  (Corrected 2026-12-12: the first statement forced every placeholder to
  `decimal`, which dropped the zero padding Word keeps.)

Formats: `decimal` (`1`), `decimalZero` (`01`), `lowerLetter` and
`upperLetter` (`a`, `z`, `aa`), `lowerRoman` and `upperRoman` (`iv`, `IV`),
`bullet` (the pattern itself, usually a glyph), `none` (nothing). Any other
format is refused: `unsupported_numbering`.

No label: `w:numId` `0` (which cancels a style's numbering), a list or
abstract list the part does not define, a level the list does not define, or
an empty result. Inline `LISTNUM` fields are field results (§6), not
paragraph labels. The suffix after a label (`w:suff`: tab, space, nothing)
is not part of it and not part of canonical text.

The label is not in canonical text, so spans and anchors are unchanged by
numbering; the form check compares labels beside text (`forms.md` §3).

## 8. Tracked changes, and refusals that apply anywhere in a part

A draft with tracked changes (D5, decided 2026-12-17) is read in one of two
**views**, chosen by the document entry (`bundle.md`): `accepted` (the
default) and `original`.

- **Accepted:** `w:ins` and `w:moveTo` are unwrapped (their content kept);
  `w:del` and `w:moveFrom` are dropped with their content.
- **Original:** the reverse. `w:ins` and `w:moveTo` are dropped; `w:del` and
  `w:moveFrom` are unwrapped, `w:delText` read as `w:t` and `w:delInstrText`
  as `w:instrText`.
- **Both views:** move range marks and every `w:*Change` element (the
  formatting before a change) are dropped; the current formatting is the
  one read.

Every paragraph a tracked change touches (one that contains any of the
elements above) is listed, in document order, in the accepted view's
`changes`: its path, its text in the original view and its text in the
accepted view (equal when only its formatting changed; `model.md` §5). The
original view lists none. Each listed change is a form deviation
(`verdict.md` §5).

Tracked changes to structure have no paragraph-for-paragraph match between
the views and are refused:

| Code | When |
|---|---|
| `tracked_structure` | an inserted or deleted paragraph mark (`w:ins` or `w:del` in a paragraph's `w:pPr` or its `w:rPr`), an inserted or deleted table row (in `w:trPr`), or `w:cellIns`, `w:cellDel`, `w:cellMerge` |
| `view` | a view other than `accepted` or `original` |
| `alt_chunk` | any `w:altChunk` |
| `unsupported_element` | any element in the math namespace |
| `comment_in_control` | a comment range mark or reference inside any `w:sdt` (comments outside controls are ignored) |
| `duplicate_anchor` | two anchors with the same name, across all parts |
| `unsupported_numbering` | a numbering level whose format is not one of §7's |

## 9. Vectors

`conformance/vectors/readers/docx/<case>.docx` with `<case>.json` holding either
`document` (model JSON form) or `error` (a code). The packages are built by
`kernel/tests/build_docx_vectors.py` from WordprocessingML fragments with
fixed zip timestamps, and a test fails if the committed files differ from a
fresh build. The expected documents were produced by the reference
implementation and reviewed by hand, with targeted assertions in
`test_docx_reader.py` on the points that matter.

The public Freddie Mac SBL Loan Agreement and Fannie Mae 6001.NR forms
(`corpus/public/`) are real Word documents the reader must read without
refusal; their shapes, and the labels their directly numbered paragraphs
carry, are asserted in the tests.
