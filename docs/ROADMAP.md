# Mathlex roadmap

Status: draft (2026-12-09). The full vision is a universal kernel, a shared
library, any producer and any practice area, delivered in eleven milestones.
Each milestone ends at an exit gate, and the next one starts only when the
gate is met or Fahad waives it.

Each milestone gets a PR-level plan when it starts, written from the outline
below and agreed with Fahad before any code. The plans are working documents
kept with the platform, in the private `mathlex-platform` repository; this
outline is the public record of what each milestone delivers and its exit
gate.

## Milestones at a glance

| | Milestone | Proves | Requirements phase |
|---|---|---|---|
| M0 | Foundations | the guards that keep the kernel small and pure exist before the kernel does | 1 |
| M1 | The core kernel | a format-free, law-free kernel decides exactly right on a seeded synthetic corpus | 1 |
| M2 | The first producer | a real generator's drafts can be checked, and planted defects in every error class are caught or honestly reported | 2a (+ part of 4) |
| M3 | The Mathlex Library | shared, approved, importable library content, `core` first, and the spec review lawyers sign | 6 (foundations) |
| M4 | Ledger, API and MCP | sign-offs, assumptions and dependency-driven re-checking as a service; tactics propose repairs | 4, 5 |
| M5 | Human drafts | unanchored documents are elaborated and checked; blind review against lawyers | 2b |
| M6 | Universality | a second format, producer and practice area, with no kernel changes beyond a reader | 6 |
| M7 | Model-assisted checks | narrow, measured, optional model attestations | 3 |
| M8 | The second kernel | an independent Rust kernel agrees byte for byte on everything | (K-8) |
| M9 | Portfolio views and routing | reviewers see goals, certificates and failures by class; scale | 5 |
| M10 | Production and breadth | deployed alongside the first producer; migrations; more jurisdictions; publishing per D1 | 6 |

M6 to M8 can overlap once M5 has started, because they touch different code.

## Three products, three tracks

The charter's thesis (§4) says Mathlex is a standard with an institution behind
it, not an application. The milestones above build three products, and each
piece of work should know which one it serves:

| Track | What it is | Open or ours | Milestones |
|---|---|---|---|
| **The standard** | the specifications in `kernel/spec/`, the published schemas, the conformance vectors, a versioning policy, and the reference kernel that implements them | open, early (D1, after M2) | M0, M1, M6, M8 |
| **The authority** | trust roots, approver enrolment, the ledger and its audit log, re-checking when sources change, the statement of what an authority warrants (ADR 0015) | ours; the institution the thesis depends on | M2 (the producer's own log), M4, M9, M10 |
| **The library** | `core`, public forms, and the governance that lets a firm publish private packages whose certificates anyone can verify | `core` and public packages open with the standard; firm packages private | M3, M5, M6, M7 |

Two deliverables follow from the tracks and are not yet in any milestone:

- **The conformance suite as its own artefact.** Done in M2 PR 2.8:
  `conformance/` holds the vectors by specification, a README for a second
  kernel's author, and `run.py`, which runs any kernel command over every
  bundle and compares verdict bytes.
- **A target for M5 before it starts.** On the public negotiated agreements
  in the M5 corpus, the acceptable Open rate for a model-proposed IR is agreed
  with the supervising lawyers first, so elaboration is done when it is useful
  rather than when it works.

## M0. Foundations

The repository, CI and kernel guards, before any kernel logic.

**Exit:** CI green with every kernel guard in place. The ADRs were accepted
and D9 decided on 2026-12-09, before the repository existed.

## M1. The core kernel

`check(bundle) -> verdict`, with the docx, xlsx and text readers, the full
prelude, forms, rules, records, trust roots, check levels and the goal list;
`explain` in the platform; the `mathlex-check` CLI; and `mathlex-mcp --stdio`,
the local-mode MCP server (ADR 0014). The demonstration document type is deliberately not real-estate
finance and not anchored (ADR 0009).

**Exit:**
- `mathlex corpus run` gives exactly the expected verdict for every corpus
  bundle.
- Verdict bytes are identical on Linux and Windows.
- Every budget is held, with 100% kernel branch coverage, and the real core
  count is reviewed against the 2,500 budget (ADR 0001).
- A Claude Code session checks a corpus bundle through `mathlex-mcp --stdio`
  and reads one certificate.

## M2. The first producer

The first producer (ADR 0009) is a drafting system that tags every claim's
location with a content control and keeps an authenticated decision log. Work
happens in both repositories, and its PRs follow its own repository's rules.

1. Producer SDK: `mathlex.ir` installable by the producer, pinned by commit
   until a private index exists.
2. Producer adapter: **template package → library package** for the
   public-form templates (Freddie Mac SBL, Fannie Mae 6001.NR). Transforms and
   rules become prelude trees. Anything it can't translate is listed and left
   `assumed`.
3. Producer: **plan → IR**. Decision answers and approvals become sign-off
   records, and the producer issues the **trust root** for its own bundles as
   the authority, from its authenticated decision tables (ADR 0013, GEN-6).
4. Producer: **validate calls the kernel**. The verdict is stored with the run,
   exposed in the deal context, and finals stay ungated until D3.
5. Producer UI: a check level on each plan row, a goal list per document, and
   verdict status where drafts are approved.
6. Producer: the delivery step that strips content controls is re-checked by
   text against the verdict (GEN-5).
7. Producer: an export script writes the bundles for Cedar Hollow, Juniper
   Ridge and the 56-property rehearsal into `mathlex/corpus/first-producer/`.
8. Mathlex: a **defect planter** with mutators for each error class (value vs
   source, wrong derivation, form text edited, rider dropped, wrong font, stale
   source, spec or mapping error via a wrong library variant), plus expected
   verdicts and a metrics report (miss, false-alarm and Open rates by class).
9. Mathlex: a gate report written for the supervising lawyers.

**Exit:**
- Every planted defect outside the spec class is flagged, with the right class.
- There are no failures on the clean corpus.
- The Open rate is reported.
- Spec-class misses are reported as expected. Catching those is M3's job.
- Fahad decides D3.

## M3. The Mathlex Library

**Closed 2026-12-15 on rehearsal approvals** (`docs/roadmap/M3.md`, "The
exit"): the library, `core` 2.0.0, the public packages with examples,
governance and the spec review reports are built, and every defect class is
caught with no false alarm; the named approvers (D2) and the first outside
reading of the reports carry to M4.

1. With Fahad's OK, create the `mfbaig35r/mathlex-library` repository: package
   format, CI, `mathlex library lint`, import resolution, and a synthetic
   example corpus per document type.
2. **`core` v1**: kinds and their renderings, common derivations, common rules,
   US federal holiday calendars as data.
3. Move the public packages compiled from the first producer's templates into
   the library
   (`us.freddie-mac.sbl`, `us.fannie-mae.mf-6001-nr`), with their examples.
4. Governance: owners, approvals over manifest hashes, proposals, scoping by
   jurisdiction and effective date (LIB-2 to LIB-6).
5. The **spec review report**: for each document type, a plain-English account
   of every claim, where it comes from, how it is derived, every rule, and
   every form allowance. This is the "theorem statement" a lawyer approves.
6. Kernel: defined terms and cross-references, using docx numbering (K-4).
7. Kernel: presentation invariants with style resolution (K-11, LIB-9).
8. Document-set types and cross-document rules (a closing set; a portfolio
   where every agreement names the same borrower).

- **Presentation invariants from producer templates** (from the M2 gate's
  listed misses): **pulled forward 2026-12-10.** The kernel's `presentation.form`
  keeps the run properties the approved form sets by hand (presentation.md §1);
  the first producer's compiler declares it, so a changed font in its drafts is
  caught. What remains for M3 is resolving paragraph styles to the properties
  they imply.

**Exit:**
- Library CI is green.
- `core` and two public packages are approved by the lawyers named in D2,
  using the spec review report.
- Presentation and cross-reference defects in the corpus are now caught.

## M4. Ledger, API and MCP

**Exit met 2026-12-18** (`docs/roadmap/M4.md`, `docs/walkthrough/M4.md`):
- **Three hosts:** every exit step held from Claude Code (locally), Claude
  Desktop and ChatGPT on the web. The two remote hosts reached a short-lived
  private deployment through OAuth, with a person confirming the sign-off
  outside the model loop. The deployment was torn down the same day.
- **Re-checking:** changing a source re-checks exactly what depends on it, and
  lapses are shown.
- **Findings:** each host's findings are fixed (#96, #97, #112).
- **D10** is decided.
- **Carried:** the supervising lawyers (D2), the outside reading of the spec
  review reports, the library's CI deploy key, D1's last steps.

0. The authority's shape is decided first (ADR 0015, Fahad's questions
   answered) and its statement of what it warrants is written and schematised
   before the ledger issues a non-rehearsal root.
1. PostgreSQL: records (sign-offs, assumptions, attestations, revocations),
   verdicts and library approvals. Append-only triggers and a hash-chained
   audit log. The ledger issues trust roots (ADR 0013).
2. The dependency graph and "what depends on this?" (DEP-3).
3. The re-check queue and workers (DEP-2). Lapsed sign-offs (HR-2) and expired
   source-currency assumptions (HR-8) are flagged.
4. HTTP API: submit a bundle, read verdicts, goal lists, records and
   dependents. OIDC sign-in, dev tokens locally, access by matter.
5. `mathlex-mcp --http`, the remote mode (ADR 0014, MCP-2 to MCP-11): the M1
   tools plus
   `depends_on`, `library_search`, `propose_claims`, `propose_repair`,
   `propose_library_change` and `propose_signoff` (GEN-3, GEN-4, LIB-3), over
   the same service layer as the API. Blob endpoint. Hosts approved per
   matter. It **never signs**: `propose_signoff` makes a pending record a
   person confirms in a review view.
6. The repair loop: when a check fails, a tactic proposes a fix, and the fixed
   bundle is checked again from scratch.
7. Host walk-throughs: the first producer's assistant and Claude Desktop check a
   synthetic document set, and Fahad decides D10 with any other host's client
   support confirmed or ruled out.

**Exit:**
- Changing a source re-checks exactly the verdicts that depend on it.
- Lapsed sign-offs are shown.
- A full MCP walk-through on a synthetic document set works from two hosts,
  including a sign-off confirmed by a person outside the model loop.

## M5. Human drafts

**In progress (2026-12-18)** (`docs/roadmap/M5.md`).

- **Landed:** 5.0 to 5.3, the human drafts, text layers, tracked changes and
  the public EDGAR agreements, with `us.lending` in the library.
- **Ready for the supervising lawyers (D2):** 5.4's Open-rate brief and 5.7's
  blind review packets.
- **Waiting on 5.4:** 5.5 and 5.6.

1. **Form aligner** (untrusted). It proposes claim spans in an unanchored
   draft, and the kernel checks the alignment exactly.
2. **Claim finder.** It reads values from the aligned spans and searches the
   sources for evidence (untrusted).
3. **Text layers** for PDFs and scans, run locally and never through an
   outside service (D5).
4. **Tracked changes** policy (D5).
5. **Corpus with no client data:**
   - synthetic human drafts: public forms completed by hand in Word, with
     planted errors;
   - public negotiated agreements from SEC EDGAR exhibits, for claims-only
     checks.
6. A **blind review pilot**: lawyers review synthetic human drafts without
   seeing verdicts, and their findings are captured in structured form (HR-7).
7. The **Open-rate target** for model-proposed IR on the public agreements is
   agreed with the supervising lawyers before items 1 and 2 are built.

**Exit:** the requirements' phase 2b gate: miss and false-alarm rates on human
drafts, agreed with the supervising lawyers.

## M6. Universality

**Planned (`docs/roadmap/M6.md`, agreed 2026-12-19).** D-I to D-M are decided as
recommended. The Twenty CLM adapter waited on D1's split (D-K), done
2026-12-23. The third producer is M5's human-draft elaborator (D-I), so M6's
exit follows M5's. **Landed:** 6.0, the openly licensed forms and EDGAR
commercial contracts, and 6.1, the html reader.

1. Kernel: the **html reader**.
2. **Bespoke documents without a form**: a playbook package whose positions
   are propositions over claims, such as "confidentiality term at most 3
   years". The corpus is openly licensed standard agreements, after their
   licences are checked.
3. A **second producer adapter**: **Twenty CLM** (D7, decided 2026-12-10), a
   contract lifecycle product rather than a drafting system: its facts become
   claims located in the ingested contract, its proposal decisions become
   records, and it issues `producer` roots for its own users' decisions. An
   MCP client first (ADR 0014); its adapter lives in its own public
   repository and depends on Mathlex, never the reverse. Another
   drafting system follows if a customer brings one.
4. The **second practice area**: commercial contracts (NDA, MSA) against a
   playbook, on Twenty CLM's public synthetic corpus and openly licensed
   standard forms (D7).
5. An **IR generality review**: list every change the later producers
   needed, and release them as schema 1.x.

**Exit:** three producers, two practice areas and three formats pass their
corpora, with no kernel changes except the html reader and any ADR-approved
prelude operations.

## M7. Model-assisted checks

Question templates in library packages, a clean-context runner, a quote
pre-check, dual validators for high-stakes templates, a measurement harness
against lawyer-labelled synthetic cases (MV-9), endpoints approved per matter
(MV-10, NF-5), and provider adapters per D6.

**Exit:**
- Every template in use has measured, published rates.
- With models switched off, everything else still passes.

## M8. The second kernel

`kernel-rs`: canonical JSON, the docx, xlsx, text and html readers, the
prelude, and every check, written from `kernel/spec/` only. Where the spec is
silent, fix the spec first. CI runs both kernels over every corpus, Mathlex's
and the library's, and fails on any difference in verdict bytes.

**Exit:**
- The two kernels agree everywhere, on the conformance suite and both corpora.
- The specification is amended wherever the second kernel found it silent.

## M9. Portfolio views and routing

The review web app (D4) shows:
- goal lists;
- a certificate for every claim;
- portfolio failures, sortable by rule, document, severity and error class
  (ERR-2);
- reviewers routed to Open and Attested items by risk (HR-6);
- HR-7 findings capture;
- metrics.

Scale benchmarks: a 5,000-document portfolio in batch (NF-6), and incremental
re-checks after one change.

**Exit:**
- The benchmarks meet the targets set in M9's plan.
- Reviewer time per document is measured with and without triage.

## M10. Production and breadth

- Deployment alongside the first producer (D8).
- Migration certificates: each migrated record (practice-management or
  matter-data moves) is a document whose claims cite the export.
- More jurisdictions and practice packages.
- A trademark search before any external use.
- Publishing per D1.

## Decisions for Fahad

Each decision is taken at the milestone shown. Each one has a recommendation,
but the call is Fahad's.

| | Decision | When | Recommendation |
|---|---|---|---|
| D1 | Open-source the kernel, specifications and shared library? | after the M2 exit (moved from M8 at the M1 exit) | **Decided 2026-12-10: yes, published when the M2 gate passes.** The standard (kernel and specifications, schemas, conformance suite, synthetic corpus, `core` and public-form packages, charter, requirements, architecture, ADRs) goes to a public `mfbaig35r/mathlex` under Apache-2.0 with a trademark notice; the platform and library governance stay private in `mathlex-platform`; firm packages are never published. Plan kept with the platform (ADR 0012 Amendment 1). **Published 2026-12-23 as `v0.2.0`.** |
| D2 | Who approves shared library packages, and who are the supervising lawyers for the gates? | M2 exit / M3 | **Decided 2026-12-10: two named lawyers per namespace**, enrolled under D11's two-person rule and accountable for an approval as a signing partner is for a signature; `core` and the public-form packages need both. The people are named in M3 when the library repository exists; until then Fahad approves synthetic and public packages as rehearsal, which cannot make a real final (ADR 0011 Amendment 1). **M3 closed 2026-12-15 without them, on rehearsal approvals with the gap named; carried to M4.** |
| D3 | Does the first producer require a Final-eligible verdict before making a final? | M2 exit | **Decided 2026-12-10: yes, once the M2 gate passes on its three exported deals**, with one escape that is never silent: a final made without a final-eligible verdict needs a `final_without_verdict` sign-off by an approver naming the reason, rostered like any sign-off and shown in the verdict and the gate report. Until the gate passes, finals stay ungated with the verdict shown beside them (ADR 0009 Amendment 1). |
| D4 | Where do review views live: Mathlex's own web app, or the first producer's? | M9 | Mathlex's own small app, because Mathlex serves more than one producer. |
| D5 | OCR text layers and tracked changes in human drafts | M5 | **Decided 2026-12-17: as recommended** (`docs/roadmap/M5.md`). Claims citing text layers stop at Assumed unless signed. Drafts with tracked changes are checked as two documents (accepted view and original), and every change is a form deviation. |
| D6 | Which model providers and endpoints are built first? | M7 | Whatever the firm already has approved. Never a provider a client's terms exclude. |
| D7 | The second practice area for M6 | M6 | **Decided 2026-12-10, early: commercial contracts against a playbook, with Twenty CLM (Fahad's open-source contract lifecycle product, public, MIT) as the second producer.** It does not generate documents; it ingests contracts, structures them into clauses and facts, and records people's decisions on model-extracted proposals. Those facts are the claims, its decisions are the records, its public synthetic demo corpus is the corpus, and its playbook is a package of positions as propositions. A CLM is a sharper test of the IR than another drafting system, and it is also an MCP host (ADR 0014). Not started before the M2 gate; M5's Open-rate target is set with it in mind (ADR 0009 Amendment 2). |
| D8 | Production deployment | M10 | Alongside the first producer, on whatever cloud subscription the firm running it approves. |
| D9 | Accept the kernel budgets in ADR 0001 | M0 | **Decided 2026-12-09: accepted.** **Amendment 1 accepted the same evening: core 4,000; Amendment 2 at the M1 exit review: core 4,500 (ADR 0001).** **Amendment 3 Accepted 2026-12-11 in M3 PR 3.4: core 5,500, docx 1,400, with the counts in hand (core 4,548 after terms and cross-references; docx 800 after numbering and styles).** Core 2,500; docx 900; xlsx 300; text 150; html 600, with `explain` outside the kernel, the core count reviewed at the M1 exit, and a docx raise expected by ADR at M3 when numbering and styles land. |
| D11 | The shape of the authority (ADR 0015): who runs the first non-rehearsal one, who enrols approvers, what it keeps, whether a shared authority is a goal | before M4 | **Decided 2026-12-10: all five answers as recommended (ADR 0015 §5).** The first producer's firm runs the first authority in M4; two people enrol approvers, one enrols signers, every enrolment a record; evidence kept while any verdict relies on it; a shared authority is the named destination, a separate entity, built only when two firms want mutual recognition; the project warrants the specification's implementability and the kernel's conformance, nothing else, Apache-2.0 at D1 with a trademark notice. |
| D10 | Which MCP hosts first? | M4 | **Decided 2026-12-09: accepted as recommended.** Claude Code and Claude Desktop through the local mode from M1; the first producer's assistant through the remote mode in M4. Confirm any other host's MCP client support and terms before M4; a host that cannot call tools receives goal lists and explanations as documents through its upload path. **Open part decided 2026-12-18 (Fahad), as recommended:** first hosts are Claude Code, Claude Desktop and claude.ai (custom connector), and ChatGPT on the web (custom MCP server with a user-defined OAuth client), all checked through the M4 walk-through; Harvey next, once a workspace admin turns on its MCP connectors; MCP forms with no OAuth client field are not supported, because a host must keep one client to be approved per matter. |

## Requirements traceability

| Requirement | Milestone |
|---|---|
| IR-1 to IR-6 | M1 |
| MAP-1 | M2 (the first producer's extraction), M5 (OCR and human drafts) |
| MAP-2 to MAP-4 | M2, M5 |
| MAP-5 | M1 (closed normalizations), M3 (library forms) |
| K-1, K-2, K-3, K-5, K-6, K-7, K-9, K-10, K-12 | M1 |
| K-4 | M1 (schema, kinds), M3 (defined terms, cross-references) |
| K-8 | M8 |
| K-11 | M3 |
| K-13, K-14, K-15 | M1 |
| EV-1, EV-2, EV-4, EV-5 | M1 |
| EV-3 | M2 (in the first producer), M9 |
| LIB-1, LIB-2 | M1 (format), M3 (repository and governance) |
| LIB-3 to LIB-7, LIB-9 | M3 |
| LIB-8 | M1 |
| LIB-10 | M1 (kernel check), M4 (ledger issues rosters) |
| GEN-1, GEN-2, GEN-5, GEN-6 | M2 |
| GEN-3, GEN-4 | M4 |
| MCP-1 | M1 |
| MCP-2 to MCP-11 | M4 |
| MCP-12 | M0 (guards), M1 |
| MCP-13 to MCP-16 | M4 follow-up (`docs/roadmap/M4-followup.md`) |
| DEP-1 to DEP-3 | M4 |
| ERR-1 | M1 |
| ERR-2 | M9 |
| ERR-3 | M1 (`explain`), M9 |
| MV-1 to MV-10 | M7 |
| HR-1, HR-2, HR-4, HR-5, HR-8, HR-9 | M1 (kernel side), M4 (ledger side) |
| HR-3 | M1 (goal list), M9 (views) |
| HR-6 | M9 |
| HR-7 | M5 |
| HR-10 | M4 follow-up |
| NF-1 to NF-4, NF-7 | M1 |
| NF-5 | M4 (access), M7 (model endpoints) |
| NF-6 | M9 |
| NF-8 | M0 |
