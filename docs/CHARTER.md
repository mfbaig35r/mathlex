# Mathlex charter

Status: draft (2026-12-09)
Owner: Fahad Baig

This charter fixes the name, vocabulary, principles, scope and layout of
Mathlex. Architecture, code and infrastructure follow it. A change to anything
here is made by editing this document first. The requirements it serves are
in [REQUIREMENTS.md](REQUIREMENTS.md).

## 1. What Mathlex is

Mathlex is a **universal primitive for checking legal documents against their
evidence**, as Lean and Mathlib are for mathematics. Every claim in a document
(a party, an amount, a date, a ticked box, a rider kept or removed, the agreed
form text around them, a rule the document must satisfy) is checked by a small
deterministic **kernel** against the sources, the approved form, a shared,
versioned **library**, and the recorded human sign-offs. The kernel alone
decides whether a document can become final, and it can show, for every claim,
what supports it and who signed off on anything it could not check.

The design is borrowed from the Lean theorem prover: untrusted, clever
machinery proposes; a tiny, auditable checker disposes. As Lean's kernel knows
no mathematics, **the Mathlex kernel knows no law, no file format and no
producer**. It checks claims, evidence, derivations and propositions over an
abstract document model. Practice knowledge lives in the library, formats live
in small readers, and producers are interchangeable. The name joins *Mathlib*,
Lean's shared library, with *lex*, law.

Mathlex does not interpret legal meaning, give legal advice, or decide
anything a lawyer should decide. It records those decisions and shows what
depends on them. **Check levels say what was matched, never that a document is
legally correct.**

## 2. Scope

- Mathlex **stands alone**. It has a first producer, but it is not a component
  of that system or of any other. It is a separate repository and set of
  packages with a published, versioned interface: the IR, bundle and verdict
  schemas.
- **Any producer.** The first producer, a drafting system that tags claims with
  content controls (ADR 0009), is the first and nothing more. Human
  drafts, other drafting systems, filings, playbook reviews and data
  migrations are all producers. Each one emits the IR, or an elaborator builds
  it. Mathlex never imports a producer.
- **Any practice area.** Transactions, finance, real estate, litigation,
  regulatory and corporate work are all library content. Adding a practice
  area or jurisdiction adds library packages, never kernel code.
- **Any format**, through small trusted readers (docx, xlsx and text first,
  then HTML). PDFs and scans enter only as text layers produced by an
  elaborator, at a lower trust level.
- **One shared library, many private ones.** The Mathlex Library is shared
  content, like Mathlib. Each firm's own forms, playbooks and positions are
  private packages that import from it.
- Deployment is **single-tenant per firm, one codebase**.
  Differences live in library content and configuration, not code forks. The
  kernel also runs anywhere as a plain library or CLI, and the MCP server has
  a local mode that needs no service or database.
- **MCP is a primary interface.** Most hosts (drafting systems' assistants,
  legal AI assistants, Claude, others) will reach Mathlex as tools a model calls.
  The model is a tactic: it proposes, the kernel checks, and no tool signs
  or sets a check level
  ([ADR 0014](architecture/decisions/0014-mcp-primary-interface.md)).

## 3. Principles

These are non-negotiable. A design that breaks one is wrong even if it works.

1. **A small trusted kernel.** Only the kernel decides pass or fail. It is
   pure, deterministic, uses the Python standard library only, and stays
   within the size budget of
   [ADR 0001](architecture/decisions/0001-trusted-kernel-boundary.md). Code
   that could live outside it does.
2. **Everything else is untrusted.** Mapping, generators, tactics, models and
   the platform services may be wrong without risk, because the kernel checks
   what they produce. None of them can set a check level.
3. **Check the file, not the description.** Verdicts are about one exact
   document file, identified by its content hash, and the kernel reads that file
   itself.
4. **The spec is the trust point.** The library (forms, schemas, mappings,
   rules) is what the kernel enforces, so no library change takes effect
   without a named lawyer's approval.
5. **Gaps are loud.** An open item is a recorded goal that blocks a final
   document, never a silent omission. Drafts may circulate with open goals,
   clearly marked.
6. **Every assumption is named.** Human sign-offs, accepted inputs and "these
   are the current sources" are recorded, dated and listable for any
   conclusion, and they lapse when what they rest on changes.
7. **Reproducible and hash-bound.** The same bundle always gives the same
   verdict, byte for byte. Sources, forms, library versions, bundles and
   verdicts are immutable and identified by content hash.
8. **Models are optional.** Mathlex is fully usable with no AI model. Model
   checks are switched on per matter, only for approved endpoints, and their
   answers never rise above Attested.
9. **No client data in git.** Client documents, values, names and libraries
   never enter a code repository, the test corpus or the issue tracker. Tests
   and the corpus use public forms and synthetic deals only.

## 4. Thesis

The long-term ambition for Mathlex is to become an underlying trust primitive
that legal platforms can embed, rather than another application competing with
them. Its open specification, deterministic kernel and portable certificates
should establish a producer-agnostic standard for independently verifiable
legal artefacts. The kernel is a reference implementation of the protocol, not
the protocol itself: an alternative implementation written from the
specifications must produce equivalent verdicts. The library should grow into
a composable ecosystem of lawyer-governed, executable legal knowledge, much as
Mathlib did for mathematics. At maturity, Mathlex's greatest value is
institutional trust in its verification standard, whichever platform produced
the document.

Four things the thesis asks for that the artefact does not yet give, kept here
so that the argument and its gaps are read together:

1. **The kernel is still the protocol.** The specifications were written with
   the code, and twice in M1 a published schema changed because the kernel
   needed it. A standard exists when a kernel change the specification does not
   license is a bug. The second kernel (M8) and a conformance suite that stands
   on its own make that true; until then, treat every schema change as a
   standards change (roadmap, D1).
2. **The authority is the trust primitive, not the kernel.** A verdict is worth
   what the trust root behind it is worth, and the only authority that exists
   today is `rehearsal`. Who issues roots, who enrols approvers and signers, and
   who stands behind their rosters is an institution, with liability, that no
   code supplies ([ADR 0015](architecture/decisions/0015-the-authority.md)).
   It is the critical path of this thesis.
3. **"Whichever platform produced the document" holds for anchored documents
   today.** For prose from other platforms, an untrusted elaborator proposes
   the claims and a wrong proposal fails rather than passes, which is the right
   failure mode; but the verdict is then a verdict on the proposal, and its
   Open rate decides whether platforms find it useful. M5 sets that target
   before it builds.
4. **The library's trust is social, not mechanical.** Mathlib's contributions
   are checked by Lean. A library rule here is checked for type and evaluation,
   not for legal correctness: the kernel checks that a document satisfies a
   rule a lawyer wrote. Governance therefore comes from named approvers,
   revocation and provenance (ADR 0011, ADR 0013), not from the checker, and
   most of the valuable rules will stay in private firm packages. The
   standard's value is that a private package still produces a certificate
   anyone can verify.

The thesis also says where the value accrues. If the kernel is a reference
implementation, it earns nothing directly. What a platform pays for is a trust
root it can cite, approved packages it can rely on, and re-checking when
sources change: the authority and the library, not the kernel. The roadmap's
three tracks follow from this.

## 5. Glossary

Use these terms, and only these terms, in code, UI, docs and conversation.
Producers keep their own vocabulary; their adapters translate into these terms.

| Term | Meaning |
|---|---|
| **Kernel** | The small deterministic checker that alone assigns check levels and verdicts: the core plus the readers a bundle uses. |
| **Bundle** | Everything one check needs, addressed by content hash: the document file, its claim IR, the library package, cited sources, sign-offs and attestations. |
| **Claim** | One checkable statement a document makes: a value, a derived value, a decided value, a form-text region, or a presentation property. |
| **Claim IR** | The typed, cited list of a document's claims; the only description of a document the kernel accepts. |
| **Evidence** | What a claim rests on: a source locator and quote, a derivation, a sign-off or an attestation. |
| **Derivation** | An expression in the derivation language that computes a claim's value from other claims, re-run by the kernel. |
| **Check level** | How a claim was checked: Matched, Attested, Assumed or Open. Assigned by the kernel. |
| **Sign-off** | A named person's dated record approving something exact (a claim, a form deviation, an open item, a library version), bound to the hashes it approved. |
| **Assumption** | A named input the kernel accepts without checking, such as "these sources are current". |
| **Trust root** | The one record per bundle the kernel believes without checking: which sign-offs, assumptions and attestations count, who may approve which library namespace, and which authority says so. Named in every certificate. |
| **Authority** | The system that issues trust roots and answers for the records on them: the ledger, or a producer with its own authenticated decision log. `rehearsal` when there is none. |
| **Host** | An application that runs a model and calls Mathlex over MCP. Untrusted; approved per matter. |
| **Attestation** | A model's answer to one narrow question, with a verbatim quote the kernel confirms exists. |
| **Obligation** | A claim a document type requires. A missing one is an unmet obligation. |
| **Goal list** | A document's open items and unmet obligations: what remains, why, and what would close it. |
| **Verdict** | The kernel's output for one bundle: every claim's check level and certificate, and the document status. |
| **Certificate** | One claim's evidence as the kernel checked it, re-checkable offline from the bundle. |
| **Document status** | *Final-eligible* (no open goals) or *Draft* (open goals listed). |
| **Library** | Versioned, lawyer-approved content, organised in packages: claim kinds, defined terms, document types, document-set types, approved forms, schemas, derivations, rules, presentation invariants, calendars, question templates. |
| **Library package** | A namespaced, versioned unit of library content (such as `core` or `us.freddie-mac.sbl`) that imports other packages at exact versions. A producer's template package compiles to one. |
| **Rule** | A proposition in the library that a document or document set must satisfy, such as "the closing date is not after the outside date". |
| **Document set** | Documents checked together, whose claims may refer to each other, such as a closing set or a portfolio. |
| **Reader** | Trusted code that turns one file format into the abstract document model. |
| **Producer** | Anything that makes documents and emits their IR: a drafting system, a model in a host, a migration. |
| **Approved form** | The template a document type's drafts must follow word for word outside their claims. |
| **Elaboration** | Turning a document and its sources into a claim IR. Untrusted. |
| **Tactic** | An untrusted routine that proposes claims, repairs or library changes. |
| **Ledger** | The platform's append-only store of verdicts, sign-offs, assumptions, attestations, library approvals and the dependency graph. |
| **Error class** | The kind of defect: value vs source, spec or mapping, form text, presentation, stale source. |

## 6. Naming

| Thing | Name |
|---|---|
| Product | Mathlex |
| Repository | `mfbaig35r/mathlex` (private): kernel, readers, platform, schemas, corpus |
| Library repository | `mfbaig35r/mathlex-library` (private until decision D1): shared packages, `core` first |
| Trusted kernel package | `mathlex-kernel` (import `mathlex_kernel`) |
| Platform package | `mathlex` (import `mathlex`) |
| Second kernel | `mathlex-kernel-rs` (Rust crate, in `kernel-rs/`) |
| MCP server | `mathlex-mcp` (platform package): `--stdio` local mode from M1, `--http` remote mode from M4 |
| CLI | `mathlex` (platform), `mathlex-check` (kernel only) |
| Cloud resources | named by the deploying firm's convention, when deployment is approved (D8) |

Before Mathlex is sold outside the firm, run a trademark search. Other
software projects already use the name (math parsers on npm, crates.io and
GitHub), though no legal-tech product does.

## 7. Architecture in one paragraph

The **core kernel** is a pure function from a bundle to a verdict, with no
network, database, model or legal vocabulary. It works on an abstract document
model that small, separately budgeted **readers** build from each format.
Around it, the untrusted **platform**:

- builds bundles, through a producer SDK and elaborators for unanchored
  documents;
- manages **library** packages and their approvals;
- runs optional **model attestations**;
- keeps the **ledger** (verdicts, sign-offs, dependency graph, audit log) and
  re-checks what a change affects;
- serves an API, an MCP server and review views.

Details are in [ARCHITECTURE.md](architecture/ARCHITECTURE.md) and the
decision records.

## 8. Repository layout

```
mathlex/
  kernel/            mathlex-kernel: the trusted kernel (stdlib only)
    src/mathlex_kernel/
      core/          claims, evidence, derivations, forms, rules, verdicts (no formats)
      readers/       docx, xlsx, text, html: each specified and budgeted separately
    spec/            written specification + test vectors (both kernels implement it)
    tests/
  platform/          mathlex: untrusted platform (private mathlex-platform repository from publication, ADR 0012)
    src/mathlex/
      ir/            IR and bundle models, JSON Schemas (shared with clients)
      explain/       lawyer-readable account of a verdict (outside the kernel)
      library/       library packages, compiler checks, approvals
      elaborate/     elaborators (tagged documents, human drafts)
      attest/        model attestations (optional)
      ledger/        PostgreSQL store, dependency graph, re-check queue
      api/           HTTP API
      mcp/           MCP server, --stdio and --http (shares a service layer with api/)
      cli/           command line
    tests/
  kernel-rs/         second kernel (Rust), from M8
  corpus/            public-form and synthetic documents, seeded defects, expected verdicts
  schemas/           published JSON Schemas for IR, bundle, verdict, records
  docs/              charter, requirements, architecture, decision records, roadmap

mathlex-library/     separate repository (from M3), like Mathlib
  core/              foundation every package imports
  us/…               jurisdiction and public-form packages (e.g. us.freddie-mac.sbl)
  examples/          synthetic example documents per document type; CI runs the kernel on them
```

Client library packages and client documents live outside both repositories,
in firm-controlled storage.

## 9. Engineering conventions

- Python 3.13, `uv` with a hash-pinned lock, ruff, strict mypy, pytest; `main`
  is the only long-lived branch; pull requests with required checks; squash
  merges; semantic versioning.
- **Kernel rules, enforced in CI:** imports only the standard library and
  itself; `core/` never imports `readers/`, and no reader imports another;
  core and each reader stay within their line budgets; 100% branch coverage;
  every change reviewed line by line, and marked `kernel:` in the PR title.
- **No legal vocabulary in the kernel.** A word like "borrower", "loan" or
  "Freddie Mac" in kernel code is a bug: that knowledge belongs in a library
  package. CI scans for a list of such words.
- Canonical JSON everywhere a hash is taken: UTF-8, sorted keys, no
  insignificant whitespace, decimals as strings.
- Files are written with LF line endings; a repository test fails on CRLF.
- Architecture decisions are short documents in `docs/architecture/decisions/`.

## 10. Open questions

Decisions that wait for a milestone are listed in the
[roadmap](ROADMAP.md#decisions-for-fahad), each with a recommendation.
