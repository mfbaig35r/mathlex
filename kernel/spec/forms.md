# The form-text check

Status: specified 2026-12-09 (M1 PR 1.9). Implements architecture §6 and
ADR 0007. Reference implementation: `mathlex_kernel.core.forms`. Vectors:
`conformance/vectors/forms/cases.json`.

Most of a negotiated agreement is the agreed form, not claims. The kernel
requires the document's canonical text **outside the holes** to equal the
approved form's text outside them, part by part, under the declared
normalizations and allowances. Every other difference is a **deviation**,
reported with both texts and the document location. Deviations are Open until
a lawyer signs them off. A wrong alignment of an unanchored document produces
deviations; it can never pass.

## 1. The form spec

A library package describes a form with a spec (`holes.yaml`, carried as
JSON):

```json
{
  "holes": { "tag:party_a": "party_a", "tag:riders": "riders" },
  "normalize": ["whitespace", "quotes"],
  "draft_marking": [ { "text": "DRAFT", "part": "header:1" } ],
  "optional_sections": { "tag:rider_tax_credit": "riders.tax_credit" },
  "repeated_rows": [ "tag:property_row" ]
}
```

- `holes`: form anchor name → claim id. The anchor is where the hole is in
  the **form**; the claim's `at` in the IR is where it is in the
  **document**. For anchored documents both are the same anchor name.
- `normalize`: the ADR 0006 normalizations applied to both texts before
  comparison (`claims.md` §2). `case_fold` is never applied to form text by
  convention, but the spec does not forbid it.
- `draft_marking`: texts a document may carry as whole paragraphs that the
  form does not, optionally restricted to one part.
- `optional_sections`: form section anchor, or the anchor of a table row, →
  claim id. When that claim's value is `false`, the section or row is absent
  from the document and the form's section or row is skipped, with every hole
  inside it; otherwise it is compared like any other text. Only anchored
  sections and rows are optional in M1. The governing claim is usually shown
  nowhere, so it may be unlocated (`at: null`, `claims.md` §1).
- `repeated_rows`: form row anchors (a row-level content control) marking a
  template row the document may repeat.

An unknown normalization or a malformed spec is a `ValueError` when the spec
is read; the library's own checks keep that from reaching the kernel.

## 2. Linearization

Each part of each side is turned into a list of **units**, in document order:

| Unit | From | Text |
|---|---|---|
| `p` | a paragraph | its canonical text with each hole span, and each of the paragraph's field spans (`model.md` §2), replaced by one hole mark |
| `hole` | a paragraph or section that is wholly a hole | a hole mark |
| `table-start`, `table-end` | a table | (none) |
| `row` | a table row | the cells' texts joined with `\t`; a cell's blocks joined with `\n`; holes masked |
| `repeat` | the form's template row | as `row` |
| `instance` | a document row standing where the form repeats a row | as `row` |

Sections are transparent: their blocks join the stream. A skipped optional
section contributes nothing. Document rows are instances when they lie in the
same table, at the template row's index and onward, leaving room for the
form's rows after the template.

Holes in the form come from `holes` and `repeated_rows` anchors; holes in the
document come from the located claims (`claims.md` §1). A hole whose anchor is
missing on either side, or whose claim is missing from the IR, unlocated, or
not where the IR says, is `core.form.hole`. A hole inside a skipped section or row is
expected on neither side: the document has no such place, and the IR need not
carry a claim for it. An optional section whose governing claim has no
value is `core.form.option`.

## 3. Comparison

Parts are paired by name, except headers and footers, whose numbers shift when
a removed block carried its own: a form header or footer pairs with the first
unpaired document part of its kind whose units equal it under the
normalizations, with holes masked and markings left out; the rest of each kind
pair in order of appearance. A form part left unpaired is
`core.form.missing_part`; a document part left unpaired that holds anything
but holes and markings is `core.form.extra_part`.

Per pair, the two unit lists are walked together:

- a document `p` unit that equals a draft marking for that part (under the
  normalizations) is skipped;
- a form `repeat` unit consumes every consecutive document `instance` unit;
  each must match the template's text with holes as wildcards, else a
  deviation; none at all is `core.form.repeat`;
- units of different kinds are a deviation naming both kinds, and the part's
  walk stops there to avoid a cascade;
- `p` and `row` units must have equal normalized texts, else a deviation with
  the form's text expected, the document's text found, and the document path;
- a `p` unit's computed numbering label (`model.md` §1; `readers/docx.md` §7)
  must equal the form's, else `core.form.label` with the form's label
  expected, the document's found (either null when only that side is
  numbered) and the document path, beside any text deviation. Labels are not
  normalized. Row units compare text only; the labels of paragraphs inside
  table cells are not compared (M3 PR 3.1);
- for each run property the type's presentation spec lists under `form`
  (presentation.md §1), a value the form unit's text-carrying runs outside
  holes and fields set that no run of the document unit sets is
  `core.presentation.form`, in the
  `presentation` class, with that value expected, the document's values found
  and the document path; one per property per unit, beside any text deviation;
- form units left over are deviations (text the document lacks); document
  units left over, other than markings, are deviations (text the form lacks).

Every `core.form.*` code has `error_class` `form_text`; the kept looks report
under `core.presentation.form`. In expected and found texts, a hole mark is
shown as `{…}`.

## 4. Vectors

`conformance/vectors/forms/cases.json` gives `document` and `form` in the model's JSON
form (`model.md` §5), the `spec`, `locations` (claim id → IR `at`), `values`
(claim id → value) and `expected`: the failures as `{code, expected, found,
path}` with absent fields null, in order. A kernel passes when the failures
match exactly.
