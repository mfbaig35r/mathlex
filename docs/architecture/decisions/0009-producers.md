# 0009. Producers, and the first one

Status: Accepted (2026-12-09, Fahad Baig). Amendment 1 (D3: gating finals)
Accepted 2026-12-10 by Fahad Baig. Amendment 2 (the second producer)
Accepted 2026-12-10 by Fahad Baig.

## Context

Mathlex needs a real producer to prove itself against before it widens. The
first producer is a drafting system Fahad built, which lives in a private
repository in a separate organisation. It tags every claim's location in the
rendered document with a content control, keeps its decision answers and
approvals in authenticated tables, and today checks drafts by regenerating them
with its own engine. It is referred to here only as **the first producer**.
Its name, its organisation and its clients never appear in this repository.

## Decision

- Mathlex has **no built-in producer**. Its published schemas (IR, bundle,
  verdict, records, trust root) and a small **producer SDK** (`mathlex.ir`:
  models, bundle writer, library closure resolver, rehearsal trust root) are
  the whole interface. Mathlex never imports a producer.
- **The first producer's adapter lives in its own repository**, which depends
  on Mathlex and never the other way round:
  - **template package → library package**: fields become claim kinds and the
    schema, mappings and rules become named derivations and rules, the tagged
    template becomes the form and holes, and draft marking becomes an
    allowance. A public-form template compiles into a package for the shared
    library (such as `us.freddie-mac.sbl`). A client template compiles into a
    private firm package.
  - **plan → IR**: slots become claims anchored by their tags, origins become
    locators and quotes, transforms become derivations, and decision answers
    become `decided` claims with sign-offs.
  - **validate**: builds the bundle, calls the kernel in-process and stores
    the verdict as run output.
- **Finals:** once the M2 gate passes, the first producer requires a
  Final-eligible verdict before it makes a final (decision D3).
- **Corpus:** the first producer generates synthetic drafts on public-form
  templates (Cedar Hollow on the Freddie Mac SBL form, Juniper Ridge on Fannie
  Mae 6001.NR, the 56-property rehearsal portfolio). A script in its
  repository exports their bundles into `mathlex/corpus/`. No client template,
  deal or document is ever used.
- **Other producers** (architecture §11): human drafts and public negotiated
  agreements through elaborators (M5); other drafting systems, bespoke
  documents and playbook reviews (M6); models in MCP hosts (M4); migrations
  (M10).

## Consequences

- The first producer keeps its own validate checks as a fast self-check, not
  as evidence.
- Its PRs follow its own repository's rules.
- The generality of the IR is tested from M5 onwards by producers that are not
  the first. Until then, a first-producer-shaped assumption creeping into the
  IR is the main design risk, so every IR change is reviewed against
  architecture §11. To test it earlier than M5, the **M1 demonstration
  document type is deliberately not real-estate finance and not anchored by
  content controls**: a plain-text agreement checked against a short playbook
  of rules, located by path and span. If the IR cannot express it cleanly, the
  IR is wrong before the first producer ever uses it.
- In M2, **the first producer is the authority** for its own trust roots
  (ADR 0013): its authenticated decision answers and approvals go on the
  roster. The ledger takes over in M4.
- Over MCP (ADR 0014), **the model is the elaborator**: it proposes claims and
  the kernel checks them. That is the M5 untrusted-elaborator case arriving
  earlier through a different door, and it is why the IR must be writable by
  something that is not the first producer.

## Amendment 1: D3 decided (Accepted 2026-12-10)

The first producer **requires a Final-eligible verdict before making a
final, once the M2 gate passes** on its three exported deals. One escape, and
it is never silent: a final made without a final-eligible verdict needs a
sign-off of a new kind, **`final_without_verdict`**, by an approver, naming
the document and the reason, rostered by the authority like any sign-off and
shown in the verdict's relied-on records and in the gate report. Until the
gate passes, finals stay ungated and the verdict is shown beside them.

The new coverage kind is a records-schema change (`covers.kind`), made before
publication (D1) so the published standard carries the escape its first
adopter will use. Every such override is a data point: it is how the Open
rate on real deals becomes visible. **The pushback Fahad heard:** gating
finals on a checker that has never seen a real deal would block deliveries for
reasons the kernel got wrong; the gate must pass first, and the escape must
carry a name.

## Amendment 2: the second producer is a CLM, not a drafting system (Accepted 2026-12-10)

D7 is decided early: the second producer for M6 is **Twenty CLM**, Fahad's
open-source contract lifecycle product (public, MIT), and the second practice
area is commercial contracts against a playbook. The roadmap had expected
another drafting system; a CLM is the sharper test, for three reasons the
first producer cannot supply.

- **It does not produce documents.** It ingests contracts other people wrote,
  versions them, and structures them deterministically into clauses and
  facts. Its facts (counterparty, dates, obligations, renewal terms) are the
  claims, located in the ingested document by path and span; the kernel's
  question is whether the contract says what the record says (K-9), which is
  the question a CLM otherwise never answers.
- **Its decisions are records.** A model-extracted fact awaiting a person is
  an attestation; the person's commit is a sign-off or an accepted assumption,
  by an authenticated user in a role, so the CLM can issue `producer` roots
  for its own users' decisions (ADR 0013, ADR 0015), scoped like the first
  producer's.
- **It is a host.** It already runs an MCP adapter over its own routes, so it
  reaches Mathlex as a client (ADR 0014), and the thesis that platforms embed
  the primitive is tested first on a platform Fahad controls.

Its public synthetic demo corpus of contracts has no client data and may be
used; its adapter lives in its own repository and depends on Mathlex, never
the reverse.

**What this asks of Mathlex.** Matched is scarce for an ingested contract:
the document is often the only source, so claims rest at Assumed or Attested
until a real source exists (a prior version, a signed counterpart, a
counterparty record). The value is consistency and playbook rules, not
provenance, and the Open rate on such documents is the number M5 must set a
target for with this producer in mind. PDF versions need the M5 text layer
(D5). And this is the first producer that is not the first producer: the IR
must not bend to a CLM's shape any more than to a drafting system's, which is
exactly why it is worth having.

Not started before the M2 gate.
