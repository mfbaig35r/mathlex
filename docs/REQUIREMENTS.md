# Mathlex: Requirements

Status: draft (2026-12-09). Owner: Fahad Baig. Revised from the
"Legal Validation Kernel" requirements on the day Mathlex became a separate
product; see the decided question at the end.

## Purpose and scope

Mathlex checks legal documents against their evidence so that every conclusion carries checkable evidence, and a small deterministic kernel, not a model, decides what passes. The design borrows its architecture from the Lean theorem prover: untrusted, clever machinery proposes; a tiny, auditable checker disposes. Mathlex owns no generator: producers make documents, and Mathlex checks them.

**In scope**

- Turning source material (contracts, recorded instruments, filings, correspondence, data schedules) into structured, citable facts.
- Checking drafts from any producer, generated or written by people, against sources, approved forms, rules and defined terms, where every claim links to the source or rule behind it.
- Showing open issues, assumptions and human decisions explicitly, per document and across a portfolio.
- Re-checking only what is affected when a source, rule, form or definition changes.
- Serving the kernel to agents and applications as MCP tools and an HTTP API, so hosts such as drafting systems, legal AI assistants and Claude can check documents without embedding Mathlex (ADR 0014).

**Non-goals**

- Replacing legal judgment. Mathlex records and tracks judgment calls; it does not make them silently.
- Proving legal meaning in a formal logic. The kernel checks structure, references, form text and encoded rules, not interpretation.
- Generating documents. Generation is a producer's job; the requirements on producers below are conformance requirements at the interface.
- Any single matter, client or practice area. Matter-specific requirements live in separate documents that build on this one.

**Success looks like** a reviewer can open any passed document and, for every claim, see what supports it, how it was checked, and who signed off on anything the kernel could not check; and can rely on every word outside a claim being identical to the approved form.

## Design principles from Lean

Eleven ideas shape this design; each one becomes a hard requirement in the sections that follow.

1. **Small trusted kernel (de Bruijn criterion).** Lean's whole mathematical library rests on a kernel of a few thousand lines of C++ (approximate). Our kernel must likewise be small enough for one engineer to audit and for a second team to reimplement. Lean already has independent kernel checkers (for example lean4lean, written in Lean, and nanoda, written in Rust), so a second implementation is an established practice, not an experiment.
2. **Elaboration before checking.** Lean's elaborator turns loose notation into a strict core language; the kernel only sees the core. Our mapping stage turns messy text into a structured claim representation, and the kernel only sees that, plus the document file it describes.
3. **Proof terms as certificates.** Every Lean theorem carries a term that can be re-checked independently. Every claim here carries an evidence certificate that the kernel re-checks against the source, never trusting the citation alone.
4. **Types as invariants.** Ill-typed terms are rejected outright. Document schemas and clause types encode rules, so a document that breaks one cannot pass.
5. **Explicit goals and `sorry`.** Lean lists every open obligation and marks gaps loudly. Unresolved issues here are first-class objects that block a final document, never silent omissions.
6. **Axiom tracking.** Lean can list every assumption a theorem rests on. Every conclusion here can list the facts, instructions, legal positions and human sign-offs it depends on.
7. **Tactics are untrusted.** A Lean tactic may be wrong at no risk, because the kernel checks its output. Generators, playbooks and models here may propose anything, including changes to the library; none has the final say.
8. **A curated shared library.** Mathlib defines things once and reuses them everywhere. A versioned library of legal definitions, approved forms and clause patterns stops each document redefining terms its own way.
9. **Incremental re-checking.** Lean tracks dependencies and re-checks only what changed. A changed source, rule, form or definition here triggers re-validation of exactly the affected claims and documents.
10. **Precise error messages.** Lean names the failing goal and why. Every rejection here names the claim, the rule and the evidence that failed.
11. **The statement is the trust point.** Lean checks that a proof proves the theorem as written, not that the theorem says what was meant, so people review the statements. Here the statement is the spec: the document-type schema, the approved form, the mapping from sources to document slots, and the rules. The kernel certifies whatever the spec says, so the spec gets named lawyer sign-off before it takes effect.

## Architecture

Generation and validation share one pipeline but meet at a single narrow point, the claim IR and the document file it describes, so the generator can be swapped without weakening any guarantee.

**Untrusted, may be clever and wrong:**
- **Mapping** turns sources and drafts into the claim IR.
- **Generators and tactics** propose claims, repairs and library changes.
- **Model validators** answer narrow questions as quote-checked attestations.

**The narrow interface:** the claim IR together with the document file it describes.

**Trusted:** the **kernel** checks that IR and file against the sources, the library and the recorded sign-offs, and produces verdicts and certificates.

The kernel re-checks each claim against its source, the approved form, the rule library and recorded sign-offs, then passes it, fails it or leaves it open. It reads claims back out of the final document file and checks them against the IR, so a correct IR cannot certify a different file. Its verdict is bound to that file's content hash.

Two supporting services sit beside the pipeline. A **dependency graph** links sources, rules, forms, definitions, decisions and sign-offs to the claims that use them, and sends affected claims back through the kernel when anything changes. An **append-only audit log** records every verdict, attestation, sign-off, proposal and library change.

## Trust model

Trust has two independent parts. The kernel assigns both; nothing upstream can set them.

**Check level** says how a claim was checked:

| Level | Meaning |
| --- | --- |
| Matched | The kernel matched the claim to its source, the approved form or a library rule, directly or by re-running a declared derivation. It means "matches what it was checked against", not "legally correct": a misspelling in a source is still Matched. |
| Attested | A model answered a narrow question, and the kernel confirmed the answer's quote exists in the cited source. |
| Assumed | An accepted input the kernel does not check. |
| Open | Unresolved. |

**Sign-offs** record which named people approved the claim, when, and against which versions. A claim can be Matched and signed off; a sign-off does not change its check level.

## Functional requirements

Requirements are numbered by component. "Must" items are needed for the first pilot; "Should" items follow.

### Claim representation (IR)

The claim IR is the only interface between generation and validation, the equivalent of Lean's core language.

| ID | Requirement | Priority |
| --- | --- | --- |
| IR-1 | Represent every document as a set of typed claims: value claims (party, date, amount, reference, obligation, condition, definition use, and so on), derived claims, form-text claims and presentation claims. | Must |
| IR-2 | Each value claim carries a source locator: document ID, version hash, page or section, and character span. A derived claim carries its inputs' locators and its derivation. | Must |
| IR-3 | Each claim carries the evidence for it. The kernel alone assigns check levels and records sign-offs; any trust level in generator output is ignored. | Must |
| IR-4 | Each claim lists the claims, definitions and rules it depends on. | Must |
| IR-5 | The IR schema is versioned, documented and readable without the generator's code. | Must |
| IR-6 | The IR carries no generator prompts, reasoning, confidence scores or model metadata. | Must |

### Mapping (elaboration)

How hard mapping is depends on the input. A generated document whose claim locations are tagged in the file can be mapped exactly. An untagged human draft is the hardest problem here, because each claim must first be found in free text.

| ID | Requirement | Priority |
| --- | --- | --- |
| MAP-1 | Extract structured claims from source documents, including scanned and OCR'd ones. | Must |
| MAP-2 | Tag every claim produced by fuzzy interpretation (OCR, model extraction, normalization) as below Matched until checked. | Must |
| MAP-3 | Record the method and version that produced each claim. | Must |
| MAP-4 | Report a claim as Open when extraction is ambiguous, rather than guessing. | Must |
| MAP-5 | Normalize names, dates, amounts and references to canonical forms, using only the normalizations and derivations defined in the library (LIB-8), so the kernel can re-run each one. | Should |

### Kernel

| ID | Requirement | Priority |
| --- | --- | --- |
| K-1 | Accept only the claim IR, the document file and the library as input; it has no access to generator context. | Must |
| K-2 | Be deterministic: the same IR, file, sources, rules and library versions always give the same verdict. It reads document files directly and never uses a word processor to render or read them. | Must |
| K-3 | Re-fetch cited source spans itself and confirm each value claim matches them exactly or under a declared normalization; for a derived claim, re-run its derivation from the cited inputs. | Must |
| K-4 | Check schemas, cross-references, defined-term usage and encoded rules. | Must |
| K-5 | Mark any document with an Open claim or unmet obligation as a draft with open goals; only a document with none may become final. | Must |
| K-6 | Make no network or model calls; model judgments reach it only as recorded attestations. | Must |
| K-7 | Stay small: target a core a single engineer can audit in a week; anything else lives outside it. The document parser counts as trusted code and is kept minimal or cross-checked (K-8). | Must |
| K-8 | Support an independent second implementation, in a different language and with a different document parser, that must agree on a shared test corpus. | Should |
| K-9 | Read claims from the final document file itself, check that they match the IR, and bind the verdict to the file's content hash. A verdict never applies to any other file. | Must |
| K-10 | Check that all text outside claims is identical to the approved form version for the document type (LIB-7), after normalizations declared in the library. Report every difference as a claim needing sign-off. | Must |
| K-11 | Check presentation invariants declared in the library (LIB-9): fonts, casing, indentation, and text not replaced by images. | Should |
| K-12 | Check completeness: every obligation required by the document-type schema is present as a claim. A missing claim is an unmet obligation. | Must |
| K-13 | Treat a formula cell's cached value in a tabular source as computed by whatever last saved the file, not as a raw value. A claim citing it stops at Assumed unless it cites the input cells with a derivation the kernel re-runs (ADR 0004). | Must |
| K-14 | Accept exactly one trust root per bundle (ADR 0013), rely only on records its roster lists, report unrostered records, and check library approvals against its approver roster. The trust root is reported as a named assumption in every verdict and certificate. | Must |
| K-15 | Produce no prose. Lawyer-readable explanation (`explain`) lives outside the kernel, in the platform, and cannot change a verdict. | Must |

### Evidence certificates

| ID | Requirement | Priority |
| --- | --- | --- |
| EV-1 | Every passed claim has a certificate: its source spans or derivation, the rules applied, its check level and its sign-offs. | Must |
| EV-2 | Certificates can be re-checked later, offline, by the kernel alone from the bundle. The guarantee is relative to the trust root the certificate names (EV-5). | Must |
| EV-3 | A reviewer can open any claim in a document and see its certificate. | Must |
| EV-4 | A certificate names the content hash of the document file it certifies and the versions of every source, form, rule and sign-off it used. Any change to the file invalidates it. | Must |
| EV-5 | A certificate names the trust root it rests on: which authority vouched for the records and approvers, and when. A certificate whose trust root is `rehearsal` says so, and a rehearsal verdict can never make a real final. | Must |

### Rule and definitions library

The library is the spec in principle 11: what it says, the kernel enforces.

| ID | Requirement | Priority |
| --- | --- | --- |
| LIB-1 | Encode rules (structural, jurisdictional, practice) declaratively, separate from all code. | Must |
| LIB-2 | Version every rule, definition, form and mapping; record who changed it, when and why. | Must |
| LIB-3 | Generators and models may propose library changes. A change takes effect only after the approval in LIB-6, and both the proposal and the approval are logged. | Must |
| LIB-4 | Scope rules by jurisdiction, document type and effective date. | Should |
| LIB-5 | Keep a canonical set of defined terms and clause patterns reused across documents. | Should |
| LIB-6 | Require review and approval by a named lawyer before any change to a rule, form or mapping (which source field feeds which document slot) takes effect. Who may approve a namespace is set by the trust root (LIB-10), never by the package being approved. | Must |
| LIB-7 | Hold an approved form version (template) for each document type. Form revisions are versioned and approved like rules, and K-10 checks drafts against the version in force. | Must |
| LIB-8 | Express normalizations and derivations in a small, total language: no I/O, no unbounded loops, and a fixed set of operations (match, format, round, case, concatenate, arithmetic). Anything richer stays outside the kernel as a tactic that proposes a value. | Must |
| LIB-9 | Declare presentation invariants per document type (fonts, casing, indentation, required text rather than images). | Should |
| LIB-10 | Keep the approver roster (who may approve which package namespace, including `core`) outside every package, in the trust root a deployment's authority issues. A package may narrow its approvers; it cannot widen them. | Must |

### Producer conformance (generators and tactics)

These are requirements on producers, not on Mathlex. Mathlex owns no generator (ADR 0009). The producer SDK and the MCP tools enforce them at the interface: a bundle that breaks one is refused or has the offending content ignored.

| ID | Requirement | Priority |
| --- | --- | --- |
| GEN-1 | Producers output the claim IR plus the rendered document; the kernel checks the rendered file against the IR (K-9) rather than trusting the rendering. | Must |
| GEN-2 | Producers are swappable without any change to the kernel or library. | Must |
| GEN-3 | Package reusable strategies (playbooks) as tactics that propose claims, fixes or library changes, never verdicts. | Should |
| GEN-4 | On a kernel failure, a tactic may propose a repair, which is checked again from scratch. | Should |
| GEN-5 | Producers that control rendering tag the location of every claim in the rendered file, so mapping the output back to claims is exact. Any step that strips the tags for delivery is itself checked, and its output re-checked by text. Producers that do not control rendering (a model proposing claims over MCP) locate claims by path and span, and the kernel checks the location like any other. | Must |
| GEN-6 | A producer that acts as an authority (ADR 0013) issues the trust root for its own bundles from an authenticated decision log; otherwise it writes a rehearsal root. | Must |

### Dependencies and re-checking

| ID | Requirement | Priority |
| --- | --- | --- |
| DEP-1 | Maintain a dependency graph from sources, rules, forms, definitions, decisions and sign-offs to claims and documents. | Must |
| DEP-2 | When any node changes, mark every dependent claim stale and re-check only those. A newly answered open item or a new sign-off counts as a change, including for claims derived from it. | Must |
| DEP-3 | Answer "what depends on this?" for any source, rule, form, definition or sign-off. | Must |

### Failure reporting

| ID | Requirement | Priority |
| --- | --- | --- |
| ERR-1 | Every failure names the claim, the rule, the expected value, the found value and the source span. | Must |
| ERR-2 | Failures are grouped and sortable across a portfolio, by rule, document, severity and error class (see Evaluation). | Must |
| ERR-3 | Messages are written for lawyers, with technical detail one click away. | Should |

## Agent interface (MCP)

Mathlex is most likely to be used as tools a model calls, from a drafting system's assistant, a legal AI assistant, Claude or another host (ADR 0014). The model on the other side is a tactic: it proposes, the kernel checks. The interface must make the kernel's answer reach people intact, keep client documents out of places they may not go, and never let the model stand in for a lawyer.

| ID | Requirement | Priority |
| --- | --- | --- |
| MCP-1 | The MCP server has a local mode (`mathlex-mcp --stdio`) with `check`, `goals`, `certificate` and `explain` over local files, calling the kernel in-process, with no ledger, no state and a rehearsal trust root. It installs without a database. | Must |
| MCP-2 | The MCP server has a remote mode (`mathlex-mcp --http`) over streamable HTTP, stateless per request, with OAuth 2.1 against the deployment's identity provider and access scoped by matter. It rejects GET on the MCP endpoint. | Must |
| MCP-3 | No tool sets a check level, signs, or approves. Every proposal a tool accepts (claims, repairs, alignments, library changes) is checked by the kernel from scratch. | Must |
| MCP-4 | Tools take content hashes, never document bytes as arguments. Blobs reach the server through a blob endpoint or declared filesystem roots, and a tool that lacks a blob returns only the missing hashes. | Must |
| MCP-5 | Tool outputs are model-sized: goal lists, counts by check level and error class, and one certificate at a time, paged for document sets. A verdict is a resource, not a tool return. Each tool output is at most 50,000 characters of JSON and pages beyond that; a test holds every tool to it on the 56-document portfolio (M4 follow-up). | Must |
| MCP-6 | Every tool output carries the verdict hash and a resource URI for the verdict. A host that shows results to people renders the verdict or goal list from the server, not the model's paraphrase. Tool descriptions say so. | Must |
| MCP-7 | Document text in tool outputs (quotes, deviations, spans) is wrapped and labelled as data. Tool descriptions never ask the model to act on anything found inside a document. | Must |
| MCP-8 | A sign-off is created only by an authenticated person through a channel the authority controls. `propose_signoff` makes a pending record; the host is never trusted to say who confirmed it. | Must |
| MCP-9 | MCP hosts are approved per matter, like model endpoints (NF-5). A matter whose client terms forbid third-party AI allows no remote host; the local mode inside the firm still works. | Must |
| MCP-12 | Nothing MCP-shaped enters the kernel package. The MCP SDK is a platform dependency, and the M0 kernel guards fail on it. | Must |
| MCP-10 | Tool and resource schemas are versioned and published with the IR, bundle and verdict schemas (ADR 0012), and each tool output is reviewed for model operability: size, paging, names a model can pass back, and nothing a person would have to read as raw JSON. | Must |
| MCP-11 | The HTTP API and the MCP server share one service layer, so a host that uses either sees the same verdicts, goal lists and records. | Should |
| MCP-13 | A host can find a matter's sources by class without knowing a hash: each source with its media type, whether and by what it was superseded, and how many documents and claims rely on it. | Must |
| MCP-14 | Every answer about one verdict says its standing (current, stale, or replaced and by what), the bundle it checked, and where its as-of date came from: the bundle, the day of a re-check, or set ahead by an operator. | Must |
| MCP-15 | A host can read what became of a proposal it made: pending, confirmed or declined, and the record made. The person confirms exactly the record proposed; nothing about it changes at confirmation. | Must |
| MCP-16 | Changes explain themselves: each revoked record names its kind, the document it covered and the change that caused it, and goals that share a cause can be read as one group with a count. | Should |

## Model-assisted validation

Some checks are too complex for plain rules, so models may answer narrow questions, but their answers enter the kernel only as recorded, quote-checked attestations. Independence comes mainly from separating context; a different model family is a secondary help, because blind spots overlap less. A confirmed quote proves the words exist, not that they mean what the answer claims, so model-checked claims stop at Attested.

Client terms on AI vary: some require prior written approval for each AI tool, and some forbid third-party AI entirely. Every model check is therefore optional per matter, and the platform must remain useful with none.

| ID | Requirement | Priority |
| --- | --- | --- |
| MV-1 | Validator models start with a clean context: no generator prompts, reasoning, drafts beyond the span in question, or confidence scores. | Must |
| MV-2 | Questions are narrow and closed: "Does this clause cap liability? Yes or no, and quote the words." Never "Is this document correct?" | Must |
| MV-3 | Every answer includes a verbatim quote; the kernel deterministically confirms the quote exists in the cited source. | Must |
| MV-4 | An answer whose quote fails is treated as a failed check, not retried until it passes. | Must |
| MV-5 | Each attestation records the model, version, prompt template version and timestamp. | Must |
| MV-6 | Model-checked claims reach Attested, never Matched; rules state which checks accept Attested and which need a sign-off. | Must |
| MV-7 | Prefer a different model family from the generator for validation when quality is comparable and the matter's approved endpoints allow it (NF-5). | Should |
| MV-8 | For high-stakes checks, require agreement between two independent validators; disagreement becomes an Open item. | Should |
| MV-9 | Measure each validator question template against lawyer-labelled cases before use, and publish its miss and false-alarm rates. | Must |
| MV-10 | Every model-assisted check is optional per matter. With all of them switched off, the kernel still runs, and the affected claims stay Open for human review. | Must |

## Human review, sign-off and open items

Human judgment enters the system as named, dated sign-offs and assumptions, the way Lean records axioms, so every conclusion shows which human decisions it rests on.

| ID | Requirement | Priority |
| --- | --- | --- |
| HR-1 | Record each lawyer approval as a sign-off: who, when, what exactly was approved, and against which source and form versions. | Must |
| HR-2 | A sign-off is invalidated automatically when anything it depends on changes (DEP-2). | Must |
| HR-3 | Show every document's open items as a goal list: what remains, why, and what would close it. | Must |
| HR-4 | Drafts may circulate with Open items, clearly marked. No document becomes final with an Open item, unless a lawyer explicitly accepts it, which is recorded as a sign-off. An accepted item becomes Assumed with that sign-off as its evidence, so it stays visible in the document's assumption list. | Must |
| HR-5 | For any document, list every assumption and sign-off its conclusions depend on. | Must |
| HR-6 | Route reviewers to Open and Attested items first, ranked by risk, rather than to whole documents. | Should |
| HR-7 | Capture reviewer findings in a structured form so they become labelled data for evaluation. | Must |
| HR-8 | Every certificate rests on a named assumption that its sources are the current versions. A person signs it per document set, and it lapses when a source is superseded or a stated period passes. | Must |
| HR-9 | Every certificate rests on a named trust root: which authority vouched for the sign-offs, assumptions and attestations it relied on, and for the library approvers. Authenticity of a record is the authority's responsibility, and the kernel never claims it (ADR 0013). | Must |
| HR-10 | The ledger refuses a source-currency assumption on a source it knows is superseded, naming the replacement, and a goal opened by a supersede says to check again with the replacement. | Must |

## Non-functional requirements

The platform must be reproducible and auditable before it is fast, because its value is that any result can be defended later.

| ID | Requirement | Priority |
| --- | --- | --- |
| NF-1 | **Reproducibility.** Every output records the versions of kernel, IR schema, rules, forms, library, models and prompt templates; re-running with those versions gives the same verdict. Each recorded version is a content hash over a defined set of files, so changes that do not affect behaviour (repository metadata, lock files) do not change it. | Must |
| NF-2 | **Audit trail.** Every verdict, attestation, sign-off, proposal and library change is logged append-only. | Must |
| NF-3 | **Source integrity.** Sources and forms are stored immutably and referenced by content hash. | Must |
| NF-4 | **Kernel isolation.** The kernel runs without network access and with read-only access to sources, forms, rules and library. | Must |
| NF-5 | **Confidentiality.** Client documents stay within approved storage, and model endpoints and MCP hosts are approved per matter, with access controlled per matter. | Must |
| NF-6 | **Scale.** Validate portfolios of thousands of documents in batch, and re-check a changed dependency across them without a full re-run. | Must |
| NF-7 | **Explainability.** Any verdict can be explained to a lawyer from its certificate alone. | Must |
| NF-8 | **Kernel quality.** The kernel has full test coverage on its rules engine and is reviewed line by line on every change. | Should |

## Evaluation and testing

The system is trusted only as far as it is measured against lawyer-labelled ground truth, reviewed blind.

- **Regression suite.** Keep a growing corpus of known-good and known-bad documents, each failure seeded with the expected error. Run it on every change to the kernel, rules, forms, library, mapping or any model.
- **No client data.** The corpus is built only from public forms and synthetic deals. Defects are planted to match the error classes seen in real practice, but no client document, name or value enters the corpus.
- **Blind human review.** In pilots, reviewers work without seeing the validator's output, so they do not anchor on it. Their structured findings (HR-7) are compared with the validator's afterwards.
- **Seeded errors.** Inject known defects (wrong party, wrong reference, broken cross-reference, undefined term, altered form text, wrong font or casing) to measure what is caught.
- **Kernel agreement.** Where a second kernel implementation exists (K-8), both must agree on the full corpus.

**Error classes.** Every real and seeded defect is classed as one of: value vs source, spec or mapping, form text, presentation, or stale source. A low miss rate in one class says nothing about the others, and in practice many errors that reach lawyers are spec, presentation or stale-source errors rather than values that fail to match their source.

**Metrics, reported per rule, per check type and per error class:**

- Miss rate: real issues the validator passed.
- False-alarm rate: flags a reviewer judged unfounded.
- Open rate: share of claims left Open or Attested, which shows how thin the guarantees are.
- Reviewer time per document, with and without validator triage.

Once miss rates are acceptable and stable, reviewer hours shift from full review to Open and Attested items (HR-6).

## Phased delivery

Start narrow and highly structured, prove the kernel there, and widen only when the metrics hold. Each phase ends at a gate.

1. **Kernel and IR.** Define the claim IR, build the kernel with source re-fetching, file binding, form-text and schema checks and a first rule set, plus the regression harness and the local-mode MCP server (MCP-1). *Gate:* kernel passes and fails the seeded corpus exactly as expected, and a Claude Code session checks a corpus bundle through MCP.
2. **Validation-only pilot.**
   - **2a. Generated drafts.** Validate drafts from an existing generator that tags claim locations (the first producer, ADR 0009), so mapping is exact, using synthetic deals on public forms with planted defects in every error class. *Gate:* the kernel flags every planted defect, and miss and false-alarm rates are agreed with the supervising lawyers.
   - **2b. Human drafts.** Validate existing, human-drafted documents of the same structured type, run blind against human review. *Gate:* the same rates hold on human drafts.
3. **Model-assisted checks.** Add narrow, quote-checked model attestations for checks rules cannot express, on matters whose terms allow it. *Gate:* each question template measured (MV-9).
4. **Generation through the kernel.** Generators and tactics emit the IR natively, and every generated draft passes through the same kernel before it can become final. *Gate:* generated drafts meet the same pass rates as validated human drafts.
5. **Incremental re-checking and portfolio views.** Dependency-driven re-validation, sign-off invalidation, source-currency sign-offs and cross-document dashboards.
6. **Broaden.** New document types, jurisdictions and practice areas, each added as library, form and rule content rather than kernel code.

## Risks and open questions

The biggest risks are the mapping stage and the spec. If too much legal meaning stays fuzzy, most claims end up Attested or Open and the guarantees get thin. If the spec is wrong, the kernel certifies the wrong thing with full confidence.

**Risks**

| Risk | Mitigation |
| --- | --- |
| Legal meaning is ambiguous, so mapping leaves too much below Matched. | Start with structured document types; track Open rate as a headline metric. |
| The spec (schema, form, mapping, rules) is wrong, so the kernel certifies the wrong thing. | Named lawyer sign-off on every spec change (LIB-6); report misses by error class. |
| The kernel grows as rules are added. | Rules live in the library as data, in a small total language; kernel changes need separate review (K-7, LIB-8, NF-8). |
| What the kernel checked is not what was sent. | Read claims from the final file and bind verdicts to its hash; check delivery transforms (K-9, EV-4, GEN-5). |
| Form text or presentation errors go unchecked. | Form-text check against the approved form; declared presentation invariants (K-10, K-11, LIB-7, LIB-9). |
| Validator models agree with the generator for the same wrong reason. | Clean context, narrow questions, quote checks, optional second family (MV-1 to MV-8). |
| Client AI terms forbid or restrict models. | Model checks optional per matter; endpoints approved per matter (MV-10, NF-5). |
| Reviewers anchor on the validator once they see it. | Blind review during evaluation; show validator output only after the gate. |
| Source records are themselves wrong or are summaries, not originals. | Validate against original instruments where possible; mark summary-derived claims as Assumed. |
| A forged or unauthenticated sign-off in a bundle passes as real. | The kernel relies only on records the trust root's roster lists; the authority is named in every certificate; rehearsal verdicts cannot make a final (ADR 0013, K-14, EV-5). |
| A model host paraphrases a verdict wrongly, or acts on instructions hidden in a document. | Tool outputs carry the verdict hash and URI, hosts render the verdict itself, document text is labelled as data (MCP-6, MCP-7). |
| A spreadsheet's cached formula values are stale or absent. | Formula cells are reported as formula plus cached value; claims citing them stop at Assumed unless derived from inputs (K-13). |
| Sources are superseded but the new versions are never registered. | Source-currency sign-off per document set that lapses (HR-8). |
| Rule library drifts from current law. | Effective dates on rules, named owners, and review before changes take effect (LIB-4, LIB-6). |

**Open questions**

- [x] Which language or framework should the kernel be written in, given the second-implementation goal?
  *Decided 2026-12-09 (ADR 0002):* Python 3.13, standard library only, for the first kernel; Rust for the second, so the two share no parser.
- [x] Should rules be expressed in an existing policy language or a purpose-built one?
  *Decided 2026-12-09 (ADR 0005):* purpose-built, tiny and total: JSON expression trees over a fixed prelude. Rego, Cedar and CEL are built for authorization, not value derivation.
- [x] What exact normalizations may the kernel accept when matching a claim to a source span?
  *Decided 2026-12-09 (ADR 0006):* a closed list of five: whitespace, quotes, dashes, case_fold (never on form text) and line_breaks. Number and date formats are derivations, not normalizations.
- [ ] Which checks may ever pass on Attested alone, without a human sign-off?
  *Proposed:* initially none that change a party, amount, date or obligation. Attested may close presence and structure questions ("is there a liability cap clause?"), widened only on MV-9 measurements.
- [ ] Where do approved model endpoints and client data storage sit?
- [x] Which MCP hosts first, and which legal AI assistants can act as MCP clients at all?
  *Decided 2026-12-09 (D10):* Claude Code and Claude Desktop through the local mode in M1, the first producer's assistant through the remote mode in M4. Any other host's client support and terms are confirmed before M4; a host that cannot call tools receives goal lists and explanations as documents.
- [x] How does the kernel know a sign-off is genuine, and who approves `core`?
  *Decided 2026-12-09 (ADR 0013):* a trust root per bundle, issued by an authority (the ledger, or the first producer for its own bundles), lists the records and approvers the kernel may rely on. The kernel believes the root and names it in every certificate. Without an authority the verdict is marked rehearsal.
- [x] Is this a separate product, or the validate stage of an existing generator?
  *Decided 2026-12-09:* a separate product, **Mathlex**, in its own repository: a universal primitive for any producer, format and practice area, as Lean and Mathlib are for mathematics. The existing generator becomes its first producer (ADR 0009). See `docs/CHARTER.md`.

## Glossary

| Lean term | Platform term | Meaning here |
| --- | --- | --- |
| Kernel | Kernel | Small deterministic checker that alone decides pass or fail. |
| Elaborator | Mapping | Turns source text and drafts into the claim IR. |
| Core language | Claim IR | Typed, cited claims; with the document file, the only thing the kernel sees. |
| Theorem statement | Spec | The schema, approved form, mapping and rules a document must satisfy; signed off by a lawyer. |
| Proof term | Certificate | Evidence for a claim that can be re-checked later, bound to the document file's hash. |
| Type | Schema / clause type | Structural invariant a document must satisfy. |
| Goal | Obligation | Something a document must establish to become final. |
| `sorry` | Open item | A known gap that blocks a final until closed or signed off. |
| Axiom | Assumption / sign-off | A named input the kernel accepts without checking. |
| Tactic | Tactic / playbook | Untrusted routine that proposes claims, fixes or library changes. |
| Mathlib | Library | Versioned shared definitions, approved forms, clause patterns and rules. |
| Trusted axioms of the environment | Trust root | The one record per bundle the kernel believes without checking: which sign-offs, assumptions and attestations count, who may approve packages, and which authority says so. |
| (none) | Host | An application that runs a model and calls Mathlex over MCP: a drafting system, a legal AI assistant, Claude. Untrusted; approved per matter. |
| (none) | Authority | The system that issues trust roots and is responsible for the authenticity of the records on them: the ledger, or a producer with its own authenticated decision log. |

**Check levels:** Matched (the kernel matched the claim to its source, the approved form or a library rule; it means "matches", not "correct"), Attested (model answer with a confirmed quote), Assumed (accepted input, unchecked), Open (unresolved). **Sign-offs** (named lawyer approvals) are recorded separately and do not change a claim's check level.
