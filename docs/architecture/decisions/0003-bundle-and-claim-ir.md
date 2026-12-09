# 0003. Bundles and the claim IR

Status: Accepted (2026-12-09, Fahad Baig)

## Decision

- A **bundle** is `bundle.json` plus blobs named by SHA-256. It holds **one or
  more documents** (a document set) with their IRs, the resolved closure of
  library packages, the cited sources, sign-offs, assumptions and
  attestations, and exactly one **trust root** (ADR 0013). The kernel verifies
  every hash before reading anything (architecture §2).
- The **claim IR**, one per document, is JSON validated by
  `schemas/ir.v1.json`. It is the core language, independent of any producer.
  Its claim types are `value`, `derived`, `decided`, `assumed`, `attested`,
  `copied` and `embedded` (architecture §3).
- **Claim kinds** are namespaced and defined by library packages
  (`core.money.usd`, `us.ucc.collateral-description`). The IR names a kind, and
  the kernel looks up how it renders and compares.
- **Locations** use the abstract document model: an **anchor** (content-control
  tag, HTML id, bookmark) or a **block path plus character span**. They mean
  the same in every format.
- **Cross-document references:** a derivation or rule may cite
  `{"claim": "<document id>:<claim id>"}`, or `*:<claim id>` for every document
  in the set.
- **The IR carries evidence, never trust.** A check-level field, generator
  prompts, reasoning or confidence scores in the IR are schema errors (IR-3,
  IR-6).
- Forms, rules, obligations and presentation are **not** IR content. The kernel
  takes them from the library, so a producer cannot leave them out.
- **Canonical JSON** for every hashed object follows **RFC 8785 (JCS)**: UTF-8,
  keys sorted by UTF-16 code units, RFC 8785 string escaping, separators `,`
  and `:`, no trailing newline. Two deliberate departures, stated in
  `kernel/spec/canonical-json.md`: numbers other than JSON integers are
  **rejected**, with decimals carried as strings, and dates are ISO 8601
  strings. Citing the RFC gives the Rust kernel an existing conformance suite
  instead of a re-derived one.
- The IR, bundle, verdict and record schemas are versioned separately. A kernel
  lists the versions it accepts and refuses others.

## Consequences

- The first producer's generation plan maps onto the IR almost one for one.
  Its gaps are derivations (it keeps transforms in Python) and quotes (its
  origin text becomes the quote).
- Every schema change is reviewed against the producer list in architecture
  §11, so the IR does not drift towards one producer's shape.
