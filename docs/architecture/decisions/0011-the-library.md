# 0011. The Mathlex Library

Status: Accepted (2026-12-09, Fahad Baig)

## Context

Mathlib is what makes Lean useful. It is one shared, versioned library that
defines things once, so that every proof builds on the same definitions. Legal
work defines the same things over and over (parties, money, business days,
defined terms, standard forms), and every document redefines them slightly
differently.

## Decision

- The library is a **separate repository**, `mfbaig35r/mathlex-library`,
  started in M3, with its own releases. It holds shared packages only, so
  client content never goes in it.
- **Packages** have dotted namespaces (`core`, `us.ucc`, `us.ny.real-property`,
  `us.freddie-mac.sbl`, `firm.<name>.<area>`). Each one declares its version,
  imports (exact versions), owners, jurisdiction, effective dates, status and
  approvals (architecture §7).
- **`core`** is the foundation: basic claim kinds and their renderings, common
  derivations, common rules, and calendars. Every package imports it.
- Packages provide **kinds, defined terms, document types, document-set types,
  forms, schemas, named derivations, rules (propositions), presentation
  invariants, calendars and question templates.** They cannot add primitive
  operations; only the kernel prelude defines those.
- **Approval:** a package version takes effect only once named lawyers sign
  off its manifest hash. **Who may approve a namespace is set by the trust
  root** (ADR 0013), outside any package, so a package cannot name its own
  approvers and `core` has approvers above it. A package may list owner roles
  that narrow the roster, never widen it. Approved versions are immutable.
- **Proposals:** anyone, including assistants and tactics, may propose a
  change, as a pull request in the library repository or a proposal record in
  the ledger. Approval is always a person.
- **Library CI:** every package lints, every import resolves, kinds and terms
  are unique in their namespace, and every document type ships **synthetic
  examples** (one known-good, plus known-bad ones per rule) that the kernel
  checks with the expected verdicts.
- **Private packages** (firm playbooks, negotiated forms, client templates) live in
  firm-controlled storage, import shared packages, and follow the same format
  and approval rules.

## Consequences

- Adding a practice area or jurisdiction is library work. If it seems to need
  kernel code, either a prelude operation is missing (a kernel ADR) or the
  design is wrong.
- The library's quality is measured like Mathlib's: coverage of document
  types, and examples that pass.
