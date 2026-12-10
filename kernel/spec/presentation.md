# Presentation invariants

Status: specified 2026-12-09 (M2 PR 2.4, pulled forward from M3 by the M2
plan). Implements architecture §4 step 8 and K-11, in its minimal form; LIB-9
is the library side. Reference implementation:
`mathlex_kernel.core.presentation`. Vectors: `conformance/vectors/presentation/cases.json`.

A document type may say how its text must look, not only what it must say.
The library declares the invariants; the kernel checks what the reader carried.
In M2 a reader carries **direct run formatting only** (`readers/docx.md` §4):
a property a run does not set is unknown and passes. Resolving a paragraph's
style to the properties it implies is M3's work, and until then an invariant
catches only formatting that was set by hand, which is also the formatting a
person is most likely to have changed.

## 1. The spec

Inside a document type's definition blob, beside `claims` and `rules`:

```json
"presentation": {
  "styles": {
    "Title": { "size": "14", "bold": true },
    "Heading1": { "caps": true },
    "BodyText": { "font": "Times New Roman", "size": "10" }
  },
  "text_only": [ "tag:notice_block" ]
}
```

- `styles`: paragraph style name → the run properties every run in a
  paragraph of that style must carry when it sets them. Only `font`, `size`
  (points, as the reader renders them), `bold`, `italic` and `caps` may be
  named; `font` and `size` take text, the rest booleans.
- `text_only`: anchor names whose content must hold text, never an embedded
  object.

A malformed spec is a `ValueError` when read; library lint keeps that from
reaching the kernel. A type with no `presentation` has no invariants.

## 2. Checks

| Finding | Code | Class |
|---|---|---|
| a run in a paragraph of a named style sets a property to another value | `core.presentation.style` | `presentation`, with the required value expected and the run's value found, at the paragraph's path; one failure per property per paragraph |
| an embedded object under a `text_only` anchor | `core.presentation.image` | `presentation`, at the paragraph's path |
| a `text_only` anchor the document does not have | `core.presentation.anchor` | `presentation` |

For `caps: true`, a run that does not set `caps` but whose text is entirely
upper case passes, and one whose text is not fails: the invariant is about
what a reader sees, and the two ways of producing capitals are both evidence.

Paragraphs are visited in document order through every part, table cell and
section. Presentation failures are document-level: they make the document a
draft and are not goals (they are not open items or obligations), and in M2 no
sign-off accepts them. A form that is itself checked for presentation is not
in scope: the form's text is what the form check compares, and its
formatting is the library's own business.

## 3. Vectors

`conformance/vectors/presentation/cases.json`: each case has a `document` in the model's
JSON form, a `spec`, and `expected` failures as `{code, expected, found,
path}` with absent fields null, in order.
