# Levels, status and the verdict

Status: specified 2026-12-09 (M1 PR 1.12). Implements architecture §4 steps
2, 9 and 10, K-12, K-15, HR-3, HR-4, HR-5, HR-8, HR-9, MV-6, EV-1 and EV-5.
Reference implementation: `mathlex_kernel.core.verdict`. Vectors:
`conformance/vectors/verdict/`. Output schema: `urn:mathlex:schemas:verdict:1`.

`check(bundle directory)` is the kernel's one entry point. It runs the
earlier stages in order and emits one verdict, in canonical JSON, with no
prose (K-15): every string in it is a code, an id, a hash, a value, or the
text of a failure as the earlier stages produced it.

## 1. Reading

Every source and every document is read by the reader its `media_type`
names: `text/plain` and `text/markdown` by the text reader, `text/html` by the
html reader, the Word and Excel OOXML types by the docx and xlsx readers. A media type without a reader,
or a reader refusal, is `core.verdict.reader` (`bundle`) in the verdict's
top-level failures. An unreadable source is simply absent, so every claim
citing it fails at the claim stage. An unreadable document has every claim
Open with `core.verdict.unreadable`, nothing in it checked, and its form
unchecked. `kernel.readers` lists the readers the bundle needed, so a
re-checker knows the trusted base.

## 2. The library in the bundle

A document type `name@version` is defined by the listed package whose
manifest has that version and a `types` entry with that name (the
`manifest` schema). The entry names the type's **definition** blob (its schema and rules,
`schema-rules.md` §1), and optionally its **form** blob with the reader to
read it and its **form spec** blob (`forms.md`). The manifest may name the
package's **policy** blob (`records.md` §3), its **derivations** and
**data** blobs (`prelude.md` §10), its **kinds** blob (`claims.md` §1), and
`sets` entries for document-set types,
whose definition holds only rules. The bundle stage reads these blobs like
any other; a missing or mismatched one is fatal there.

Every expression of a type or set type (its claims' derivations and its
rules) may cite the names of the type's package and of the packages it
imports, transitively (`prelude.md` §10). Those names are read when the type
is loaded, with the kinds those packages define: a malformed derivations,
data or kinds blob, derivations that cite each other in a cycle, or a kind
defined twice, is `core.verdict.library` like any definition that does not
load.

A type no listed package defines is `core.verdict.unknown_type`
(`spec_or_mapping`) on the document, which is then Draft; its claims are
still located and checked. A definition that does not load is
`core.verdict.library`. A type's package, or any package it imports
transitively, with no approval in force (`bundle.md` §2 step 9) is
`core.verdict.unapproved_package`, and every claim of the document is capped
at Assumed; the approving sign-off of each approved package in that closure
is relied on.

## 3. Check levels

Each claim gets one level, the weakest of:

| Source of the level | Level |
|---|---|
| any failure on the claim | Open |
| a `value`, `derived`, `copied` or `embedded` claim with none | Matched |
| an `attested` claim whose attestation is in force and answers its value | Attested, never higher (MV-6) |
| a `decided` or `assumed` claim whose record is in force and covers it | Assumed |
| the claim stage's cap (a formula cell, K-13) | Assumed |
| the document's package, or one it imports, unapproved | Assumed |
| no source currency for the document (§5), on a sourced claim | Assumed |

`Matched` is stronger than `Attested`, which is stronger than `Assumed`,
which is stronger than `Open`. A record-backed claim whose record the trust
root does not roster is Open with `core.verdict.record` (`stale_source`); one
whose record does not cover it is Open with the records stage's failure.

**Why a claim is capped** is stated in its certificate's `capped_by`, in this
order: `formula_cell`, `unapproved_package`, `source_currency`, `text_layer`,
and `accepted_open_item` (below). It is empty when nothing capped the level.

**Text layers (ADR 0004, D5).** A `value`, `copied` or `embedded` claim whose
evidence source is a text layer (a source with `layer`, `bundle.md` §2) is
capped at Assumed (`text_layer`) unless an in-force sign-off covers `kind:
text_layer` for the document, that layer and the claim's evidence locator
(compared as canonical JSON); then the claim is not capped and the sign-off is
relied on and listed. A matching sign-off that is not in force confirms
nothing, and its failures are added to the claim's, so a lapsed or revoked
confirmation is never silent.

**Accepted open items (HR-4).** An Open claim becomes Assumed when an in-force
sign-off covers `kind: open_item` for the document with goal `<document
id>:<claim id>`. Its certificate keeps the failures and lists the sign-off.
When the only matching sign-off is not in force (lapsed, revoked, mis-bound),
the claim stays Open and that record's failures are added to its certificate,
so the reader sees that an acceptance existed and why it no longer counts.

## 4. Certificates

Each document's verdict also lists its **overrides**: the in-force sign-offs
of kind `final_without_verdict` that cover it (`records.md` §7, D3). They do
not change any level or status; they record, and are relied on, so a final
made without a final-eligible verdict is never silent.

One per claim, in IR order: the claim id, type, kind and level; its value;
`capped_by` (§3);
its evidence exactly as the IR gave it; the normalizations the match used;
its dependencies; the sign-offs, assumptions and attestations it rests on;
and its failures. A certificate is re-checkable offline from the bundle
alone (EV-1).

## 5. Document failures, goals and status

The document's failures are the schema findings (`schema-rules.md` §2), the
rule findings (§3), the presentation findings (`presentation.md`, M2), the term and
cross-reference findings (`terms.md`, M3), the form deviations not accepted (§6), the tracked changes not accepted (`core.form.tracked_change`, `form_text`, one per change the reader lists, `docx.md` §8: `at` the paragraph's path, `expected` its original text, `found` its accepted text; a deviation sign-off accepts one exactly as it accepts a form deviation, D5), the type and
package findings (§2 above) and the source-currency finding: the document
needs an in-force `core.source_currency` assumption covering it and every
source its `value`, `copied` and `embedded` claims use (`records.md` §6),
else `core.record.source_currency` and the cap of §3; the covering assumption
is relied on.

The **goal list** (HR-3) says everything that keeps a document from a final. It
holds one goal per Open claim (`<document>:<claim>`, with `claim`), then, in the
order of the document's failures, one per missing obligation
(`<document>:<claim>`, with `obligation`), one per rule that does not hold
(`<document>:rule:<rule id>`), and one per **other document failure**, a
finding (`<document>:finding:<code>`, numbered `:2`, `:3` and on when a code
repeats). A goal's `reason` names **every failure behind it**, once each, in
order and joined by `; `: all of an Open claim's certificate failures, and for
an obligation or rule whose acceptance is not in force, that record's failures
too. `closes_with` is fixed by the error class of the first. A goal an
in-force `open_item` sign-off names is left off the list and the sign-off
relied on; the failure stays in the document's failures. Only claim,
obligation and rule goals can be accepted so; a finding closes only as its
`closes_with` says. (Before 2026-12-16 a goal named only its first failure and
findings had no goals, so a document could be a draft with an empty goal
list; M4 walk-through, finding 1.)

A document is **final_eligible** when it has no goal, no Open certificate,
and no failure other than an accepted obligation or rule. Otherwise it is
**draft**.

## 6. Forms

When the type has a form, `form_checked` is true and the form check runs
with the IR's claim locations as holes and its values for options. A
deviation an in-force `kind: deviation` sign-off covers (same document,
`at` and text) is dropped and the sign-off relied on; any other deviation
stays a document failure, and when a matching sign-off exists but is not in
force, its failures follow the deviation in the document's failures. A goal
accepted by a sign-off that is not in force stays on the goal list, with the
record's failures added to the document's.

## 7. The set, the purpose and the whole

With `set_type`, the set verdict checks the set definition's membership
(`schema-rules.md` §4) over the bundle's documents, then runs its rules over a
scope of `doc:claim` and `*:claim` references only; an unknown set type is
`core.verdict.unknown_type` there. The set is final_eligible when it has no
failure and every document is.

A bundle whose `purpose` is `final` while any document or the set is draft
gets `core.verdict.purpose` (`bundle`) at the top level.

The verdict names the bundle's address, the trust root (HR-9), its
**authority** (kind, id, and the address of its statement of what it warrants,
or null when it has published none, ADR 0015) and whether it is a rehearsal, the as-of date, every record relied on (HR-5: the record
addresses that backed a level, accepted a goal or deviation, approved a
package or established source currency), the unrostered records the bundle
cited, and the top-level failures: the bundle stage's non-fatal ones, reader
failures and the purpose failure.

Every relied-on record is also named, under `records`, by address: its kind,
what it calls itself (an assumption's `name`, the `kind` a sign-off `covers`,
an attestation's `template`), who made it and in what role (an attestation's
`model`, in the role `model`). Addresses remain the citation everywhere else;
the names let a reader say what a level rests on without the records in hand.

## 8. Vectors

`conformance/vectors/verdict/<case>/` is a bundle directory plus `verdict.json`, the
exact canonical bytes the kernel must emit. The cases start from one clean
plain-text mutual NDA checked against a two-package library and change one
thing each:

`clean`, `final_requested`, `rehearsal`, `unstated_authority` (a ledger with no
statement: a rehearsal, `bundle.md` §2), `text_layer_unconfirmed`,
`text_layer_confirmed`, `text_layer_lapsed_confirmation`,
`text_layer_reconfirmed` and `text_layer_wrong_source` (the term sheet declared a text layer, §3), `open_value` (a wrong quote under
`purpose: final`), `accepted_open_item`, `no_source_currency`,
`unapproved_package`, `obligation_and_rule` and `accepted_rule` (a four-year
term, on the type defined without its form, since the form has no hole for
the term),
`wrong_attestation`, `unknown_type`, `unreadable_document`,
`form_deviation`, `accepted_deviation`, `document_set` (a set rule that
wants three documents over two clean ones), `set_members` (three documents a
set admits at most two of), `unknown_set`,
`final_without_verdict` (a clean document with an in-force override sign-off
listed in its `overrides`), and three kinds the example package defines for
the term (ADR 0016): `named_kind` (a number rendered by its own derivation,
as the document shows it), `kind_renders_otherwise` (a renderer that writes
the number in words) and `kind_misread` (a kind whose values are dates); and
`blank_assumed` (the term's unit left blank, `claims.md` §3).

The text reader anchors only headings, so the vectors' form has one hole,
the title; forms with inline holes are exercised by the corpus (PR 1.14).
