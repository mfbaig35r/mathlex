# Records: sign-offs, assumptions and attestations

Status: specified 2026-12-09 (M1 PR 1.11). Implements architecture §9,
ADR 0008 and ADR 0013, HR-1, HR-2, HR-4, HR-8, MV-3 and MV-6. Reference
implementation: `mathlex_kernel.core.records`. Vectors:
`conformance/vectors/records/cases.json`.

Records are immutable and hashed. Whether one is **in force** is computed by
the kernel from the bundle, never stored. The bundle stage (`bundle.md` §2.6)
already dropped every record the trust root does not roster, so everything
here is rostered.

## 1. In force

A sign-off, assumption or attestation is in force on `bundle.as_of` when none
of the following holds. Each finding is a failure naming the record; a record
with any failure is not in force.

| Finding | Code | Class |
|---|---|---|
| a rostered revocation names it | `core.record.revoked` | `stale_source` |
| `valid_until` is before `as_of` (ISO strings compare) | `core.record.lapsed` | `stale_source` |
| it binds a hash the bundle does not have, or a different one (§2) | `core.record.binding` | `stale_source` |
| its role is not allowed by the policy (§3) | `core.record.role` | `spec_or_mapping` |
| an attestation's quote is not in the cited span (§4) | `core.record.quote` | `value_vs_source` |

## 2. Binding

A **sign-off** that covers a document (`claim`, `deviation`, `open_item`,
`text_layer`)
binds to that document: `bound.type`, `bound.document` (the file's address)
and `bound.ir`, when given, must equal the bundle's; a document the bundle
does not have is a binding failure. `bound.sources` must all be bundle
sources and `bound.library` all listed manifests. A `package` sign-off's
`covers.manifest` must be a listed manifest. A `text_layer` sign-off (ADR 0004,
D5) also binds to its document, and its `covers.source` must be a bundle
source; it confirms the layer only at the `covers.locators` it names
(`verdict.md` §3).

An **assumption**'s `covers.documents` must all be bundle documents and its
`covers.sources` all bundle sources.

An **attestation** cites a `source` that must be a readable source or
document in the bundle; otherwise it is a binding failure.

## 3. Policy

The library gives a policy: `signoff_roles` maps a coverage kind (`claim`,
`deviation`, `open_item`, `package`) to the roles that may sign it, and
`assumption_roles` maps an assumption name to the roles that may make it. A
kind or name not listed allows any role. The kernel checks roles only; who the
person is, and that they really signed, is the authority's responsibility
(ADR 0013).

## 4. Attestations

The record's `locator` is resolved in its `source` as a claim locator is
(`claims.md` §1). The `quote` must occur in the text found there, exactly: no
normalizations, because a model's quote is evidence that the words exist, not
a reading of them (MV-3). Attestations never rise above Attested (MV-6); the
verdict applies that.

## 5. What a claim may rest on

- A **decided** claim cites a sign-off. It must be in force
  (`core.record.not_in_force`) and cover this document, this claim and
  exactly this value (`core.record.coverage`).
- An **assumed** claim cites an assumption. It must be in force and, when it
  lists documents, list this one.
- An **attested** claim cites an attestation. It must be in force, cover this
  document and claim, and its `answer` must equal the claim's value
  (`core.record.answer`).

Any failure leaves the claim Open; the verdict says so.

## 6. Source currency (HR-8)

Every document needs an in-force assumption named `core.source_currency`
that covers it (its `covers.documents` lists it or is absent) and, when the
assumption lists sources, lists every source the document's claims use. This
holds whether or not the document's claims cite any source: the assumption also
says the document's file is the current one.
Without one, `core.record.source_currency` (`stale_source`) is reported for
the document and every claim resting on a source is capped at Assumed; the
verdict applies the cap and makes the document Draft.

## 7. Deviations and accepted open items

A form deviation is accepted when an in-force sign-off covers `kind:
deviation` for the document with the same `at` and `text` as the deviation's
location and found text. A missing or extra part (`core.form.missing_part`,
`core.form.extra_part`) has no location: it is accepted at `{"path": [<part
name>]}` with `text` empty. A matching sign-off that is not in force accepts
nothing, and the verdict reports its failures beside the deviation (or the
open item) it no longer covers, so a lapsed acceptance is never silent. An open item is accepted for a final (HR-4) when an
in-force sign-off covers `kind: open_item` for the document with the goal's
id; the verdict then makes that item Assumed with the sign-off as evidence.

A sign-off of kind **`final_without_verdict`** (D3) covers a document and
carries a reason. It accepts nothing and changes no level or status; when in
force it is listed in the document's verdict as an override and relied on, so
that a producer which makes a final without a final-eligible verdict does so
under a named person's record that every reader of the verdict sees. Policy
says which roles may sign one (`approver`, in the corpus).

## 8. Vectors

`conformance/vectors/records/cases.json`: each case gives `as_of`, `documents` (id →
type, file, ir), `sources`, `manifests`, an optional `policy`, `records` by
name (addresses are derived from the names by the harness, and names appear
in `revokes` fields), and `expected`: per record, `in_force` and the sorted
failure codes; and `source_currency` per document, a code or null.
