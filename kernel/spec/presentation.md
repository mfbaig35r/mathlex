# Presentation invariants

Status: specified 2026-12-09 (M2 PR 2.4, pulled forward from M3 by the M2
plan); `form` added 2026-12-10 (pulled forward from M3 after the M2 gate). Implements architecture §4 step 8 and K-11, in its minimal form; LIB-9
is the library side. Reference implementation:
`mathlex_kernel.core.presentation`. Vectors: `conformance/vectors/presentation/cases.json`.

A document type may say how its text must look, not only what it must say.
The library declares the invariants; the kernel checks what the reader carried.
A run carries what was set on it directly and, where the reader resolves
styles (docx, `readers/docx.md` §4, since M3 PR 3.2), its **resolved** looks:
what the text looks like once every style is applied. `styles` and
`text_only` read the resolved looks where a run has them, else the direct
ones; `form` reads the direct ones, because it is about what the approved
form set by hand. A property that is not known passes.

## 1. The spec

Inside a document type's definition blob, beside `claims` and `rules`:

```json
"presentation": {
  "styles": {
    "Title": { "size": "14", "bold": true },
    "Heading1": { "caps": true },
    "BodyText": { "font": "Times New Roman", "size": "10" }
  },
  "text_only": [ "tag:notice_block" ],
  "form": [ "size", "font" ]
}
```

- `styles`: paragraph style name → the run properties every run in a
  paragraph of that style must have, read from its resolved looks (else what
  it sets). Only `font`, `size` (points, as the reader renders them), `bold`,
  `italic` and `caps` may be named; `font` and `size` take text, the rest
  booleans. The style name is the one the paragraph declares, as the reader
  carries it; a paragraph that declares none is not checked under the
  format's default style.
- `text_only`: anchor names whose content must hold text, never an embedded
  object.
- `form`: run properties (the same five names) the document must keep as the
  approved form sets them by hand. Checked inside the form check (forms.md
  §3): wherever a form paragraph or row sets one of these on a run that
  carries the form's own text (not a hole's placeholder or a field), the
  paired document paragraph or row must set that value on some run of its own. Values the form does not set are unknown and pass, so a
  producer that fills a hole in the form's own run formatting is never
  flagged, and a style change the form never set by hand is still M3's work.

A malformed spec is a `ValueError` when read; library lint keeps that from
reaching the kernel. A type with no `presentation` has no invariants.

## 2. Checks

| Finding | Code | Class |
|---|---|---|
| a run in a paragraph of a named style sets a property to another value | `core.presentation.style` | `presentation`, with the required value expected and the run's value found, at the paragraph's path; one failure per property per paragraph |
| an embedded object under a `text_only` anchor | `core.presentation.image` | `presentation`, at the paragraph's path |
| a `text_only` anchor the document does not have | `core.presentation.anchor` | `presentation` |
| a paired paragraph or row lost a run property the form sets by hand (`form`) | `core.presentation.form` | `presentation`, with the form's value expected, the document's values found (comma-separated, or null when it sets none), at the document's path; one failure per property per unit |

For `caps: true`, a run that does not set `caps` but whose text is entirely
upper case passes, and one whose text is not fails: the invariant is about
what a reader sees, and the two ways of producing capitals are both evidence.

Paragraphs are visited in document order through every part, table cell and
section. Presentation failures are document-level: they make the document a
draft and are not goals (they are not open items or obligations), and no
sign-off accepts them, `core.presentation.form` included. A form that is itself checked for presentation is not
in scope: the form's text is what the form check compares, and its
formatting is the library's own business.

## 3. Vectors

`conformance/vectors/presentation/cases.json`: each case has a `document` in the model's
JSON form, a `spec`, and `expected` failures as `{code, expected, found,
path}` with absent fields null, in order.
