# 0010. Model-assisted checks are optional

Status: Accepted (2026-12-09, Fahad Baig)

## Context

Some checks are beyond deterministic rules ("does this clause cap
liability?"). Clients' terms on AI differ: some need prior written approval for
each tool, and some forbid third-party AI entirely.

## Decision

- Model checks are **off by default** and switched on **per matter**, naming
  approved endpoints. With none switched on, every affected claim stays Open
  for a person.
- Questions come from **library question templates**: narrow, closed, with a
  required verbatim quote. A template is used only after it has been measured
  against lawyer-labelled cases, and its miss and false-alarm rates are
  published with it (MV-9).
- Validators run with a **clean context**: the template, the cited span and
  nothing from the generator (MV-1).
- A failed quote is a **failed check**, never retried until it passes (MV-4).
- **Two validators** (different families where approved) for templates the
  library marks high-stakes. Disagreement makes the claim Open (MV-8).
- Attestations carry model, version, template version and time (MV-5), and
  never rise above Attested.
- Which provider adapters are built first is decided at M7 (decision D6), once
  the firm's approved endpoints are known.

## Consequences

- Mathlex itself calls a model only in `mathlex.attest`. The kernel never does.
