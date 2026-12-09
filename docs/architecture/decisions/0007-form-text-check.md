# 0007. The form-text check

Status: Accepted (2026-12-09, Fahad Baig)

## Context

Most of a negotiated agreement is the agreed form, not claims. Without a check
on that text, a passed document guarantees only its variable parts. In real
practice, defects that reach lawyers include form problems: the wrong form
version, text changed by hand, a rider dropped.

## Decision

- Each document type's library package holds the **approved form** and a
  **holes map**: the claims that are allowed to vary.
- The kernel requires the document's canonical text outside the claims to equal
  the form's canonical text outside the holes, **exactly**, in every part.
- The only permitted differences are the declared **allowances** (draft
  marking, removing an optional section whose section claim is false, repeated
  rows) and the declared normalizations (ADR 0006).
- Every other difference is a **form deviation**: reported with both texts and
  their location, Open until a lawyer signs it off.
- For **tagged documents** (the first producer), holes are content controls, so the check
  is a straight walk.
- For **untagged documents** (human drafts), an untrusted aligner proposes
  spans. The kernel checks the proposal exactly: holes in order, and the text
  between them equal to the form's. A bad alignment cannot pass, only fail.

## Consequences

- A new form revision is a new library version that needs approval (LIB-7).
  Drafts on an old form fail until they are moved.
- Form-text matching is the cheapest strong check in the system. It is built
  first, in M1.
