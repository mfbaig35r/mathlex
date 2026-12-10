# 0003. Bundles and the claim IR

Status: Accepted (2026-12-09, Fahad Baig). Amendment 1 Accepted 2026-12-09 by
Fahad Baig.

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

## Amendment 1: what M1 added to the published schemas (Accepted 2026-12-09)

Two changes were made to the schemas while building M1, each because the
kernel needed it and nothing in the design said otherwise. Both are published
interface (ADR 0012) and are recorded here so the ADR matches the schemas.

- **The manifest carries the package's content.** `manifest.v1.json` gains
  `types` (name, `definition` blob, optional `form`, `form_media_type` and
  `form_spec` blobs), `sets` (name, `definition` blob) and `policy` (a blob).
  A document type `name@version` is defined by the listed package with that
  version and a matching `types` entry; the bundle stage reads these blobs with
  the rest. An approval already signs the manifest hash, so it covers the type
  definitions too. The key is `definition`, not `schema`, because pydantic
  reserves `schema` on its models.
- **Repeating claims.** `claim_id` and `claim_ref` in `common.v1.json` accept
  an index segment: `unit[0].rent` is the first instance of a type's
  `unit[].rent`, which is how the schema-and-rules stage counts repeats
  (`kernel/spec/schema-rules.md` §1). The IR schema had never allowed the
  bracket; the corpus found the gap.

Also recorded: `error_class` gained `bundle` (failures before any claim is
checked) in PR 1.2 and `rule` (a library rule that does not hold) in PR 1.10,
making seven classes against the five the requirements name.

**Consequences.** `mathlex.ir` mirrors all three, and the two-way schema
agreement test holds. A producer that emitted `base.0.rent` or carried types
outside the manifest never existed, so nothing breaks; the universality
check (architecture §11) was applied: a non-docx producer and a non-finance
type use the same mechanisms, and the corpus's NDA is one.
