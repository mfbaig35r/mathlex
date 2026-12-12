# Defined terms and cross-references

Status: specified 2026-12-11 (M3 PR 3.4); `external_references` added 2026-12-12. Implements K-4's defined-term
usage and cross-references; the library side is LIB-5. Reference
implementation: `mathlex_kernel.core.terms`. Vectors:
`conformance/vectors/terms/cases.json`.

A document type may name the terms a document of that type defines, and the
words that introduce a cross-reference in its text. The kernel checks that a
named term the document uses is defined in it, and that a cross-reference
names a paragraph the document numbers (`model.md` §1, `label`; computed by
the docx reader, `readers/docx.md` §7). The kernel knows neither what a term
means nor what a section is: both come from the library, and a type that
names none is not checked.

## 1. The spec

Inside a document type's definition blob, beside `claims`, `rules` and
`presentation`:

```json
"terms": {
  "Confidential Information": { "definition": "tag:ci_definition" },
  "Agreement": {}
},
"references": [ "Section", "Article" ],
"external_references": [ "Section 2510.3" ]
```

- `terms`: term → where it is defined. With `definition`, an anchor name the
  document must have. Without, the **quoted form**: a paragraph of the
  document holds the term in straight or curly double quotes (`"Agreement"`
  or `“Agreement”`), which is how a definition is written whatever the
  practice area.
- `references`: words that introduce a cross-reference. A reference is such
  a word, a space, and a **number**: digits and letters in dotted groups
  (`3`, `3.03`, `1.1`), optionally followed by parenthesised groups
  (`3.03(a)(ii)`) that name a sub-paragraph.
- `external_references` (optional): references, written as the word, a space
  and the number (no sub-paragraph groups), that the type knows name
  something outside the document, such as a section of a statute or a
  regulation. They are not resolved and never reported. The list is part of
  the package a lawyer approves, so what the check leaves out is on the
  record. (Added 2026-12-12 for a public form that cites a federal
  regulation.)

A malformed spec is a `ValueError` when read; library lint keeps that from
reaching the kernel.

## 2. Checks

Over the document's paragraphs in document order, through every part, table
cell and section:

| Finding | Code | Class |
|---|---|---|
| a term with a `definition` anchor the document does not have | `core.term.definition` | `rule`, with the anchor expected; the term is not checked further |
| a term the document uses, as a whole word, case-sensitively, with no definition in the quoted form | `core.term.undefined` | `rule`, with the term expected, at the paragraph of its first use |
| a cross-reference, not listed in `external_references`, whose number, with or without the word, is no paragraph's label (a trailing `.` on a label ignored) | `core.reference.unresolved` | `rule`, with the reference as first written expected, at the paragraph of its first occurrence; once per word and number, whatever sub-paragraph groups follow |

A term is used when it occurs outside letters and digits on both sides. A
reference's number resolves when a label equals `Section 3.03` or `3.03`;
sub-paragraph groups are not resolved, so `Section 3.03(a)` resolves on
`3.03`. A term defined but never used, and a reference word that never
appears, are nothing.

These are document failures (`verdict.md` §5): they make the document a
draft and are not goals, and no sign-off accepts them (M3; a coverage kind
for them is a records schema change for a later milestone). A document whose
reader computes no labels, or whose type names no references, has no
reference findings.

## 3. Vectors

`conformance/vectors/terms/cases.json`: each case has a `document` in the
model's JSON form (labels set directly), a `spec` holding `terms`,
`references` and optionally `external_references`, and `expected` failures as `{code, expected, found, path}`
with absent fields null, in order.
