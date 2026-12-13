# Mathlex architecture

Status: draft (2026-12-09). Read with the [charter](../CHARTER.md) and the
[requirements](../REQUIREMENTS.md). Requirement IDs (K-3, LIB-6, ...) refer to
the requirements.

## 0. The Lean analogy, taken seriously

Lean's kernel knows nothing about mathematics. It checks terms of one small
core language, and all of mathematics lives in Mathlib, a separate, shared,
versioned library. Mathlex follows the same split:

| Lean | Mathlex |
|---|---|
| Kernel checks the core type theory; knows no mathematics | Kernel checks claims, evidence, derivations and propositions over an abstract document model; **knows no law, no file format, no producer** |
| Mathlib: shared definitions and theorems, organised in modules that import each other | **Mathlex Library**: shared document types, defined terms, clause forms, rules and calendars, organised in packages that import each other |
| Elaborators and tactics: large, untrusted | Producers, elaborators, tactics and models: untrusted |
| `.olean` files and proof terms checked again on import | Bundles and verdicts checked again offline |
| Multiple independent checkers (lean4lean, nanoda) | A second kernel in Rust that must agree byte for byte |

So the kernel is a **universal primitive**. Any producer, whether a drafting
system, a human, a model in a host, a filing tool or a migration, can hand it
a bundle. Any practice area can be expressed as library content.

## 1. Layers and the trust boundary

```
            UNTRUSTED (may be clever and wrong)                              TRUSTED
 ┌───────────────────────────────────────────────────────────────┐   ┌──────────────────────┐
 │ Producers: drafting systems · models · human drafts · filings  │   │ Readers (per format) │
 │            · migrations · anything that can emit the IR        │   │  docx · xlsx · text  │
 │     │                                                         │   │  (small, specified,  │
 │     ▼                                                         │   │   separately budgeted)│
 │ Elaborators ──► Bundle (documents + IRs + sources + library   │──►├──────────────────────┤──► Verdict
 │     ▲            packages + sign-offs + assumptions +         │   │ Core kernel          │    + certificates
 │     │            attestations)                                │   │  claims · evidence · │    + goal list
 │ Tactics / assistants (MCP) · model attestations (optional)    │   │  derivations · rules │
 │ Library tooling ── lawyer approval ──► Library packages        │   │  · forms · sign-offs │
 └───────────────────────────────────────────────────────────────┘   └──────────────────────┘
                 ▲                                                              │
                 └────────── Ledger: verdicts, records, dependency graph ◄──────┘
                             re-check queue, audit log (platform)
```

- The **core kernel** works only on the abstract document model (§5) and the
  IR. It has no format code and no legal vocabulary.
- **Readers** turn bytes into the abstract document model, one per format. A
  reader is trusted code, so each one is small, has a written specification and
  a size budget of its own, and is loaded only when a bundle uses its format.
- Everything else is untrusted, including the MCP server and HTTP API that
  most hosts will reach the kernel through (§12).

## 2. Bundle

A bundle is a directory: `bundle.json` plus `blobs/<hex>`, one file per blob
named by the 64 hex digits of its address (`kernel/spec/bundle.md`). JSON blobs
are stored as canonical bytes, so one value has one address. It can hold **a set of
documents**, because real checks often span several: the agreement, the note
and the guaranty in a closing set must agree; 56 property agreements must name
the same borrower.

```json
{
  "mathlex_bundle": "1",
  "purpose": "draft",
  "as_of": "2026-12-09",
  "documents": [
    { "id": "agreement", "file": "sha256:9f2c…", "media_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "ir": "sha256:41ab…", "type": "us.freddie-mac.sbl.loan-agreement@0.4.0" },
    { "id": "note",      "file": "sha256:1b7e…", "media_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "ir": "sha256:8c20…", "type": "us.freddie-mac.sbl.note@0.2.0" }
  ],
  "set_type": "us.freddie-mac.sbl.closing-set@0.1.0",
  "library": [ { "package": "us.freddie-mac.sbl", "version": "0.4.0", "manifest": "sha256:77d0…" },
               { "package": "core", "version": "1.2.0", "manifest": "sha256:03aa…" } ],
  "sources": [ { "hash": "sha256:c3e1…", "class": "commitment_letter", "media_type": "…" } ],
  "signoffs": ["sha256:…"], "assumptions": ["sha256:…"], "attestations": ["sha256:…"],
  "trust_root": "sha256:e4d2…"
}
```

- `trust_root` names the one record the kernel believes without checking its
  provenance ([ADR 0013](decisions/0013-trust-roots.md)): which sign-offs,
  assumptions and attestations count, who may approve which library
  namespace, and which authority says so. Records not on its roster are
  reported and ignored. A root with authority `rehearsal` marks the whole
  verdict rehearsal.

- `purpose` is `draft` or `final`. The kernel computes the document status
  either way, and asking for `final` makes a draft status a failure.
- `as_of` is the date sign-offs and assumptions are judged against. It is an
  input, not the clock, so checks are reproducible.
- `library` lists every package the bundle uses, **with its imports
  resolved**: the producer, not the kernel, resolves the dependency closure,
  and the kernel verifies that the closure is complete and that every package
  is approved.

## 3. Claim IR (the core language)

`ir.json`, one per document, validated by `schemas/ir.v1.json`. The IR is the
Mathlex equivalent of Lean's core terms: small, typed, and independent of who
produced it. The schema is binding; the example below illustrates it. Every
claim's evidence sits under one `evidence` key, whatever its type.

```json
{
  "ir": "1",
  "document_type": "us.freddie-mac.sbl.loan-agreement@0.4.0",
  "producer": { "name": "example-drafter", "version": "1.9.0" },
  "claims": [
    { "id": "borrower_name", "type": "value", "kind": "core.party.name",
      "at": { "anchor": "tag:borrower_name" },
      "value": "Cedar Hollow Apartments LLC",
      "evidence": { "source": "sha256:c3e1…",
                    "locator": { "path": ["body", "p", 14], "start": 22, "end": 49 },
                    "quote": "Cedar Hollow Apartments LLC", "normalize": ["whitespace"] } },

    { "id": "loan_amount", "type": "value", "kind": "core.money.usd",
      "at": { "anchor": "tag:loan_amount" }, "value": "$4,250,000.00",
      "evidence": { "source": "sha256:0a9b…", "locator": { "path": ["sheet", "B-1", "F12"] },
                    "quote": "4250000",
                    "derivation": { "op": "core.money", "args": [{ "quote": true }], "opts": { "cents": true } } } },

    { "id": "repair_deposit", "type": "derived", "kind": "core.money.usd",
      "at": { "anchor": "tag:priority_repairs_deposit" }, "value": "$62,500.00",
      "evidence": { "derivation": { "op": "core.money", "args": [ { "op": "core.mul", "args": [ { "claim": "priority_repairs_total" }, { "number": "1.25" } ] } ] } } },

    { "id": "riders.tax_credit", "type": "decided", "kind": "core.flag",
      "at": { "anchor": "tag:riders.tax_credit" }, "value": false,
      "evidence": { "signoff": "sha256:5e6f…" } },

    { "id": "property_name", "type": "attested", "kind": "core.text",
      "at": { "path": ["body", "p", 3], "start": 10, "end": 28 }, "value": "Cedar Hollow",
      "evidence": { "attestation": "sha256:aa01…" } }
  ]
}
```

**Claim types**

| Type | Evidence | Kernel check |
|---|---|---|
| `value` | source + locator + quote, optional derivation of the quote | re-read the span; quote matches under the declared normalizations; derivation(quote) = value |
| `derived` | derivation over other claims, in this or another document of the bundle (`{"claim": "note:loan_amount"}`), and constants | re-run; result = value; no cycles |
| `decided` | sign-off | well formed, covers this claim and value, bound hashes current, signer's role allowed |
| `assumed` | assumption | well formed and in force on `as_of` |
| `attested` | attestation | quote found in the cited span; question template allows Attested for this kind |
| `copied` | source + block locator | the block's canonical form equals the source block's (signature blocks, schedules) |
| `embedded` | source + object locator | the object's bytes equal the source's (pictures, org charts) |

**Locations** use the abstract document model (§5): an **anchor** (a named
place the format marks, such as a content-control tag, an HTML id or a
bookmark) or a **path plus span** (block path and character range in canonical
text). Both work the same way in every format.

**What the IR cannot do:** carry check levels, carry generator reasoning, or
leave out a form, rule or obligation. Those come from the library (§6–§7), so a
producer cannot weaken them.

## 4. Kernel pipeline

All steps are pure and run in this order. Each failure becomes an ERR-1 record:
claim, rule, expected, found, location.

1. **Verify the bundle.** Hashes match, versions are supported, schemas
   validate, the trust root is present and well formed, every record the
   bundle cites is on its roster (K-14), the library closure is complete, and
   every package carries approval sign-offs over its manifest by people the
   trust root's approver roster allows for that namespace (LIB-6, LIB-10). An
   unapproved package caps what depends on it at Assumed.
2. **Read** every document and source through its format's reader into the
   abstract document model. Refuse anything outside the reader's supported
   subset.
3. **Locate** every claim and read what the document shows there (K-9). The
   shown text must equal the claim's value as its kind renders it.
4. **Check evidence** per claim type.
5. **Forms** (K-10): each document's approved form, with its holes, matches
   the document outside its claims, under declared allowances (§6).
6. **Schema and obligations** (K-4, K-12): required claims are present, kinds
   and cardinalities fit, defined terms are used as defined, and
   cross-references resolve.
7. **Rules**: every library proposition that applies to the document or set
   evaluates to true (§7). A false rule is a failure naming the rule and the
   claim values it saw.
8. **Presentation** (K-11): the declared invariants hold.
9. **Assign check levels**, then compute each **document status** (and the
   set's status): Final-eligible only if nothing is Open, no obligation or rule
   is unmet, and every required sign-off and assumption is in force. An Open
   item a lawyer has accepted for a final becomes Assumed with that sign-off
   as evidence (HR-4). A rehearsal trust root marks every status rehearsal.
10. **Emit the verdict** as canonical JSON, with a certificate per claim, the
    goal list, the trust root (HR-9), and the full list of assumptions and
    sign-offs relied on (HR-5). The kernel emits no prose: `explain` is a
    platform function over the verdict (K-15).

**Size budget** ([ADR 0001](decisions/0001-trusted-kernel-boundary.md)): the
core kernel has 2,500 lines, and each reader has its own budget (docx 900,
xlsx 300, text 150). A bundle's trusted code is the core plus only the readers
it uses.

## 5. Abstract document model

Every reader produces the same structure, and the core knows nothing else:

- a document is a list of **parts** (for example `body`, `header:1`,
  `footer:1`, `notes`), and a part is a tree of **blocks**: `p`
  (paragraph), `table` → `row` → `cell` → blocks, and `section` (a container
  with an anchor);
- a paragraph has **canonical text** (tab `\t`, line break `\n`, embedded
  object `￼` with its bytes hash) and **runs** with resolved presentation
  properties (font, size, bold, italic, case, indentation) where the format
  has them;
- **anchors** are named ranges the format marks: content-control tags in
  docx, ids in HTML, bookmarks;
- **numbering**: the computed label of each numbered block (for example
  "Section 1.05") where the format numbers automatically;
- tabular sources (xlsx, CSV) are **sheets of cells** with raw values (never
  display strings).

**Readers in the plan:**

| Reader | Formats | Milestone |
|---|---|---|
| `docx` | Word documents and sources (content controls, tables, fields' results, pictures, headers and footers, numbering, styles) | M1 (numbering and styles in M3) |
| `xlsx` | Excel sources: raw cell values only; a formula cell is reported as formula plus cached value, and the cached value is never treated as raw (K-13) | M1 |
| `text` | plain text and Markdown sources and documents | M1 |
| `html` | HTML documents (filings, web forms) | M6 |
| (none) PDF and scans | never read in the kernel: an elaborator produces a **text layer** registered as its own source with its method; claims citing it stop at Assumed unless a sign-off confirms the layer (ADR 0004) | (none) |

## 6. Forms

A document type can have an **approved form**, which is the agreed text plus a
**holes map** of the places claims may fill. The kernel requires the
document's canonical text between holes to equal the form's **exactly**, in
every part, except for declared **allowances**: draft marking, optional
sections removed when their section claim is false, repeated rows, and the
declared normalizations.

Every other difference is a **form deviation**. It stays Open until a lawyer
signs it off.

- For **anchored documents** (the first producer), holes are anchors, so the
  check is a straight walk.
- For **unanchored documents** (human drafts, documents from other systems),
  an untrusted aligner proposes the spans. The kernel checks the alignment
  exactly, so a wrong alignment can fail but never pass.

Not every document type has a form. A bespoke contract or a brief is checked
by its claims, obligations and rules only. Its verdict says the form was not
checked, and its Open rate shows how thin the guarantees are.

## 7. The Mathlex Library

The library is the Mathlib of this design. It is a separate repository and
release train (`mfbaig35r/mathlex-library`, created in M3, private until
decision D1) for shared content.
Each firm keeps its own private packages, which import from it.

**Packages and namespaces.** Ids are dotted namespaces, such as `core`,
`us.ucc`, `us.ny.real-property`, `us.freddie-mac.sbl` or `firm.<name>.playbook`.
A package declares its version, the packages it imports (with exact versions),
its owners, where and when it applies, and its content. Each version lives in
a folder named by its package and version (`packages/` in the library
repository); `mathlex.bundles.load_library` reads it and hashes each file
into a blob, and the **manifest** it emits (`schemas/manifest.v1.json`) is
what an approval signs.

```
<package>/<version>/
  package.json        package, version, imports (exact versions), owners,
                      jurisdiction and effective_from/effective_to (LIB-4),
                      and the paths of the files below
  policy.json         who may sign what in this package's types (records.md §3)
  derivations.json    named derivations claims and rules cite (ADR 0016)
  data.json           named data, such as holiday calendars (ADR 0016)
  kinds.json          claim kinds: a value type and a renderer (ADR 0016)
  types/<name>/
    definition.json   claims (kinds, obligations, repeats), rules,
                      presentation, defined terms and cross-references
    form.docx         the approved form, with its holes (optional)
    form_spec.json    which holes hold which claims, and the optional sections
  sets/<name>/
    definition.json   the document types a set holds, and its rules
```

Every file is optional except `package.json` and each type's definition. A
package's examples (known-good and known-bad cases with their expected
verdicts) live beside it in the library repository, under
`examples/<package>/`. There is no `status` field: an approval signs the
manifest's hash and an approved version never changes, so whether a version
is proposed or approved comes from its approvals, and when it stops applying
is its `effective_to`.

**`core`** is the shared foundation that every other package imports, much as
Mathlib builds on Lean's core library. It holds the basic kinds (text, flag,
date, money in each currency, percent, party name, address, entity type),
their renderings, the common derivations and the common rules (a date is not
before another, amounts add up, names are consistent across a set).

**Rules are propositions**, the theorems a document or set must satisfy.
They are written in the derivation language, evaluate to true or false, and
live in the definition of the type or set they constrain (`schema-rules.md`):

```json
"rules": [
  {"id": "us.example.closing-before-outside-date",
   "holds": {"op": "core.le", "args": [{"claim": "closing_date"}, {"claim": "outside_date"}]},
   "explain": "The closing date must not be after the outside date."},
  {"id": "us.example.closing-within-five-business-days",
   "holds": {"use": {"package": "core", "name": "within-business-days"},
             "args": {"from": {"claim": "commitment_date"}, "to": {"claim": "closing_date"},
                      "days": {"number": "5"}}},
   "explain": "Closing is within five business days of the commitment."}
]
```

A set's rules read across its documents (`{"claim": "*:borrower_name"}`). The
second rule cites a named derivation of `core` by package and name; the
kernel replaces the citation with its body before it checks anything
(ADR 0016), so a rule written once in `core` is approved once and applied
wherever it is cited.

**Governance** (LIB-2, LIB-3, LIB-6): every package version is immutable once
approved, and approval is a named lawyer's sign-off over its manifest hash.
Anyone, including tactics and assistants, may propose a change. It takes
effect only once approved. The library repository has its own CI: every
package lints, every import resolves, and every package's examples pass the
kernel.

## 8. Derivation language

A total expression language written as JSON trees
([ADR 0005](decisions/0005-derivation-language.md)). Numbers are decimals
carried as strings. There are no loops, recursion, variables, I/O, clock or
locale. Operations are namespaced, and the kernel implements the `core.*`
prelude only. Library packages compose prelude operations into **named
derivations**, but cannot add primitive operations.

| Group | Prelude operations |
|---|---|
| Values | `quote`, `claim` (incl. `doc:claim` and `*:claim` across a set), `number`, `text`, `bool`, `date` |
| Arithmetic | `add`, `sub`, `mul`, `div` (declared scale), `round` (mode, place), `min`, `max`, `sum` |
| Logic | `eq`, `lt`, `le`, `and`, `or`, `not`, `if`, `all_equal`, `count` |
| Text | `upper`, `lower`, `title`, `trim`, `concat`, `join` (separator, final separator), `lines`, `format` (named holes) |
| Money and numbers | `money` (currency, symbol, cents), `money_words`, `integer_words`, `ordinal`, `percent` (places), `integer` |
| Dates | `date_format`, `parse_date` (closed sets of patterns), `add_days`, `add_months` (end-of-month rule), `add_business_days` (calendar from the library), `day_count` |
| Choices | `option`, `yes_no`, `present`, `absent` |

Each operation is specified in `kernel/spec/prelude.md` with test vectors.
Both kernels implement it identically, and adding one is a kernel change.

## 9. Sign-offs, assumptions, attestations

Sign-offs, assumptions and attestations are immutable records with canonical
JSON and a hash ([ADR 0008](decisions/0008-signoffs-assumptions-attestations.md)).

```json
{ "signoff": "1", "by": "reviewer@example.com", "role": "approver", "at": "2026-12-09T15:04:00Z",
  "covers": { "document": "agreement", "claim": "riders.tax_credit", "value": false },
  "bound": { "type": "us.freddie-mac.sbl.loan-agreement@0.4.0", "sources": ["sha256:…"] },
  "note": "No tax credit financing per commitment §4" }
```

- **Validity is computed**, from bound hashes, revocations and `valid_until`.
  It is never stored.
- **Source currency** (HR-8) is the first built-in assumption.
- **Who may sign what** is policy in the library package. The kernel checks
  that the record's role is one the policy allows. Proving identity is the
  authority's job.
- **Which records count** is fixed by the bundle's **trust root**
  ([ADR 0013](decisions/0013-trust-roots.md)): a roster of record hashes and
  an approver roster per library namespace, issued by an authority (the
  ledger from M4; the first producer for its own bundles in M2; `rehearsal`
  when there is none). The kernel believes the root, names it in every certificate, and
  ignores records it does not list. This is the one axiom the kernel takes on
  faith, and it is why offline re-checking is honest: the guarantee is stated
  relative to a named authority rather than implied.

## 10. Platform

| Component | Job | Milestone |
|---|---|---|
| `mathlex.ir` | Pydantic models + JSON Schemas; bundle writer; library closure resolver; rehearsal trust root | M1 |
| `mathlex.explain` | lawyer-readable account of a verdict or one claim; outside the kernel (ADR 0001, K-15). A summary mode groups the claims that need nothing by what they rest on and keeps open claims, goals and findings in full; the MCP tool summarises by default | M1 |
| `mathlex.cli` | `mathlex check`, `explain`, `corpus run`, `library lint` | M1 |
| `mathlex.mcp` (`--stdio`) | local-mode MCP server: `check`, `goals`, `certificate`, `explain` over local files, kernel in-process, no ledger (ADR 0014) | M1 |
| Producer SDK | a small Python package plus the schemas, so any producer can emit IR and bundles | M2 |
| First producer's adapter (in its own repository) | template package → library package, plan → IR, bundle at validate | M2 |
| `mathlex.library` | package tooling, approvals, proposals, spec review report | M3 |
| `mathlex.ledger` | PostgreSQL: records, hash-chained audit log, dependency graph, re-check queue; issues trust roots | M4 |
| `mathlex.api`, `mathlex.mcp` (`--http`) | HTTP API and remote-mode MCP server over one shared service layer (§12) | M4 |
| `mathlex.elaborate` | form alignment, claim finding in unanchored documents, text layers | M5 |
| `mathlex.attest` | question templates, clean-context runner, dual validators, measurement | M7 |
| `kernel-rs` | second kernel; agreement on the whole corpus in CI | M8 |
| Review views | goal lists, certificates, portfolio failures by class, reviewer routing | M9 |

**Re-checking** (DEP-1 to DEP-3): each verdict records every hash it rests on.
When a source, library package, sign-off or assumption changes, the ledger
finds the dependent verdicts, rebuilds those bundles and runs the kernel again
on just those.

## 11. Producers

Mathlex has no favourite producer. Each one emits the IR through the producer
SDK, or an elaborator builds the IR for it.

| Producer | How it gets an IR | Milestone |
|---|---|---|
| **The first producer** (ADR 0009): a drafting system that tags claims with content controls | its adapter turns generation plans into IR, so claims are anchored exactly | M2 |
| **Human drafts** of a document type with a form | form alignment plus claim finding (untrusted), checked by the kernel | M5 |
| **Public negotiated agreements** (for example SEC EDGAR credit-agreement exhibits) | as human drafts; a real, public corpus with no client data | M5 |
| **A contract lifecycle system** (Twenty CLM, the second producer, D7): it ingests contracts and keeps structured facts and people's decisions about them | its adapter turns facts into claims located in the ingested document and decisions into records; the kernel checks that the contract says what the record says, and the playbook holds | M6 |
| **Other drafting systems** | adapter if they expose structure, else as human drafts | M6 |
| **Bespoke documents** without a form (contracts against a playbook, briefs citing a record) | claims and rules only; playbook packages express positions as propositions | M6 |
| **Models in a host** (Claude, a legal AI assistant, a drafting system's assistant) over MCP | the model proposes claims through `propose_claims`; the server builds the bundle and the kernel checks it; nothing the model says sets a level | M4 |
| **Migrations** (practice-management and matter-data moves) | each migrated record is a document whose claims cite the export | M10 |

## 12. MCP: the interface most hosts will use

Mathlex is most likely to be reached as tools a model calls
([ADR 0014](decisions/0014-mcp-primary-interface.md)). One server,
`mathlex-mcp` in the platform package, has two modes and one tool surface. It
calls the kernel in-process and never decides anything itself:

- **`--stdio`, local mode** (M1): `check`, `goals`, `certificate`, `explain`,
  local files, a rehearsal trust root, no ledger, no state. Installs with
  `mathlex` and the `mcp` SDK alone. For Claude Code, Claude Desktop, CI and
  anyone running the kernel on their own machine.
- **`--http`, remote mode** (M4): the same tools plus
  `depends_on`, `library_search`, `propose_claims`, `propose_repair`,
  `propose_library_change` and `propose_signoff`, on the ledger. Stateless
  per request, OAuth 2.1, access by matter, and GET on the MCP endpoint
  rejected. It shares a service layer with the HTTP API so the two cannot
  disagree.

What stays fixed whichever host calls:

- The server is a **producer and a reader of verdicts**. It never assigns a
  level and never signs. The model on the other side is a tactic.
- **Blobs travel by hash.** Documents reach the server through a blob
  endpoint or declared filesystem roots, never as tool arguments. A tool that
  lacks a blob returns only the missing hashes.
- **Outputs are model-sized.** The goal list, counts by level and error
  class, one certificate at a time, paged. The verdict is a resource.
- **The verdict is the verdict.** Every output carries the verdict hash and
  URI, and hosts render the verdict from the server, not the model's
  paraphrase.
- **Document text is data**, wrapped and labelled in every output.
- **Sign-offs come from a person** through a channel the authority controls.
  The host is never trusted to say who confirmed.
- **Hosts are approved per matter**, as model endpoints are.
