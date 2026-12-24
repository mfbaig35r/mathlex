# Claim checks

Status: specified 2026-12-09 (M1 PR 1.8). Implements architecture §4 steps 3
and 4, ADR 0003 and ADR 0006. Reference implementation:
`mathlex_kernel.core.claims`. Vectors: `conformance/vectors/claims/cases.json`.

For every claim in a document's IR the kernel does two things: it checks that
the document **shows** the claim's value where the claim says it is (K-9),
and it checks the claim's **evidence** by type (K-3). The result for each
claim is an outcome: what was shown, the failures found, the claims it
depends on, the normalizations used, and any cap on its check level. Check
levels themselves are assigned later (the verdict), from these outcomes.

## 1. Location and what the document shows

A claim's `at` is an anchor name or a path, with an optional span.

- An **anchor** resolves through the document's anchors to a path, and to a
  span when the anchor has one.
- A **path** resolves as `model.md` §3 says: to a node, or to a sheet cell.
- A **span** must lie within a paragraph's canonical text (`0 ≤ start ≤ end
  ≤ length`); the shown text is that slice.
- Without a span, the shown text of a node is: a paragraph's text; a sheet
  cell's value rendered (text as itself, a flag as `true`/`false`, an empty
  cell as empty); a table's rows joined with `\n`, each row its cells joined
  with `\t`; a section, cell or part's blocks joined with `\n`.

A claim's `at` may be `null` only when the document type's form names the
claim as governing an optional section or row (`forms.md` §1): such a claim
is a fact the document shows nowhere, such as whether a rider is attached,
and its value is checked by its evidence alone. Any other claim with `at:
null` is `core.claim.location`.

A location that resolves to nothing is `core.claim.location`
(`spec_or_mapping`). Otherwise the shown text must equal the claim's value
**as its kind renders it**. A claim's kind may be **defined** by the package
of its document's type or by a package it imports (ADR 0016; `prelude.md`
§10): a value type (`text`, `number`, `bool` or `date`) and optionally a
renderer, a named derivation of the kind's package with one parameter,
`value`. For a defined kind:

- the claim's value is read as that type (an integer for a `number` as its
  digits); a value that does not read is `core.claim.value`
  (`spec_or_mapping`), and the shown text is then not compared;
- the expected text is the renderer's result with the read value as its
  argument, or, with no renderer, the read value rendered as §1 of
  `prelude.md` renders values; a renderer that does not run, or gives
  something other than text, is `core.claim.derivation` (`spec_or_mapping`).

A kind nobody defines renders by the default: text as itself, a flag as
`true`/`false`, an integer as its digits. A mismatch is `core.claim.shown`
(`spec_or_mapping`) with the expected and found texts. Claims with no value
(`copied`, `embedded`) are only located.

A package defines kinds in its `kinds` blob: `{kind: {"type": ...,
"render": name}}`, each kind's name beginning with its package's name and a
dot. A kind outside its package's namespace, with another type or key, with
a renderer that is not one of its package's derivations taking exactly
`value`, or defined by two packages a type can see, is refused when the
type's names are read (`core.verdict.library`).

## 2. Normalizations

The closed list of ADR 0006, applied in this fixed order to **both** texts
being compared, and only when the claim lists them:

| Id | Effect |
|---|---|
| `line_breaks` | `\n` becomes a space |
| `dashes` | U+2011 and U+2013 become `-`; U+00AD is removed |
| `quotes` | U+2018, U+2019, U+201A, U+201B become `'`; U+201C, U+201D, U+201E, U+201F become `"` |
| `whitespace` | runs of space, tab and U+00A0 become one space; leading and trailing spaces are removed |
| `case_fold` | upper-case letters in the closed case range (`prelude.md` §6) become lower-case; nothing else changes |

## 3. Evidence by type

**`value`.** The source must be a readable document in the bundle, else
`core.claim.source` (`value_vs_source`). The locator (a span or a block, or a
sheet cell) is resolved in the source as in §1; a locator that resolves to
nothing is also `core.claim.source`. If the locator is a sheet cell with a
formula, the outcome is **capped at Assumed** (K-13) and checking continues.
The text found must equal the claim's `quote` under the claim's
normalizations, else `core.claim.quote` with the quote expected and the text
found. Then:

- with no derivation, the quote must equal the value's default rendering
  under the same normalizations, else `core.claim.value`;
- with a derivation, it runs with the quote in scope (§4); the result,
  rendered, must equal the value's default rendering, else `core.claim.value`.
  A derivation that does not check or evaluate is `core.claim.derivation`
  (`spec_or_mapping`) with the derivation error's message.

**`derived`.** The derivation runs with no quote; the rendered result must
equal the value's default rendering, else `core.claim.value`; a derivation
error is `core.claim.derivation`.

**`decided`, `assumed`, `attested`.** Only located and compared (§1). Their
records are checked at the records stage.

An `assumed` claim's value may be `null`: the document leaves it **blank**,
as a fill-in line or an empty row, and its assumption says so. A blank is
located (§1) and nothing is compared, since there is no value to show; it is
in no expression's scope (§4), so a derivation or rule that reads it fails
as one that reads a claim the document does not have; and its kind is not
read (a blank is not a value of any type).

**`copied`.** The node at `at` and the node at the source `locator` must have
the same **structure**: paragraph texts and object hashes, table shape, and
nesting, ignoring run properties. Else `core.claim.copied`.

**`embedded`.** The paragraph at `at` and the source paragraph at `object`
must each hold exactly one embedded object, and the two hashes must be equal.
On either side, a section or a cell holding exactly one paragraph stands for
that paragraph, so a tagged block around a picture is a valid location. Else
`core.claim.embedded`, with the hashes expected and found.

## 4. Scope and dependencies

A derivation sees every claim value in the bundle as a typed value (text as
text, a flag as a bool, an integer as a number): its own document's claims by
id, every document's claims as `doc:id`, and `*:id` as the list of that id's
values across the set, in document order (blanks, §3, are not among them);
`*:id` is also the empty list for a non-repeating claim the document's type
declares and no document has (ADR 0017; for a set, `schema-rules.md` §3).
Values are the IR's declared values, each read as its kind's type when the
expression's package or an import defines the kind (§1), and as written when
none does or the value does not read; each is checked on its own, so no
evaluation order is needed.

A claim's **dependencies** are the claim references in its derivation,
sorted. A derived claim whose derivation reaches itself through other
derivations in the same document is `core.claim.cycle` (`spec_or_mapping`):
such values justify each other and nothing else.

## 5. Vectors

`conformance/vectors/claims/cases.json` holds cases built on plain-text documents read
by the text reader, so a kernel needs only `readers/text.md` to run them.
Each case has `document` (text), `sources` (name to text), `claims` (IR
claims, with `evidence.source` naming a source), optional `others` (other
documents' claims for `doc:id` and `*:id`), optional `structural` (the claim
ids the form would let govern a section or row), and `expected`: per claim, the
sorted failure codes, `depends_on`, `normalizations` and `cap`. A kernel
passes when every outcome matches.
