# 0012. An open interface (and, later, maybe open source)

Status: Accepted (2026-12-09, Fahad Baig). Amendment 1 (D1: publication)
Accepted 2026-12-10 by Fahad Baig.

## Context

A universal primitive is only universal if others can produce for it and
check its verdicts. Lean's trust comes partly from the fact that anyone can
read its kernel and write another checker.

## Decision

- From M1, the **specifications are written to be published**: IR, bundle,
  verdict, record and trust-root schemas; the prelude; the reader
  specifications; canonical JSON; and the **MCP tool and resource schemas**
  (ADR 0014), because for most hosts the tools are the interface. They are
  versioned, and each one stands alone without the Python code.
- Whether the kernel, the specifications and the shared library are **open
  source** is decision D1, to take before any external use. Recommendation:
  publish the specifications and the kernel (Apache-2.0) once M8's second
  kernel agrees on the corpus, so outside parties can audit what decides pass
  or fail. Keep the platform proprietary, and keep the shared library private
  until its governance has been tested. Client packages are never published.

## Consequences

- Specification text gets the same review as kernel code. A kernel behaviour
  the specification does not describe is a bug.

## Amendment 1: D1 decided (Accepted 2026-12-10)

Fahad decided D1 on 2026-12-10: the standard is published, when the M2 gate
passes. What is published is the kernel and its specifications, the schemas,
the conformance suite, the synthetic corpus with the `core` and public-form
packages, and the charter, requirements, architecture and ADRs, in a public
`mfbaig35r/mathlex` under **Apache-2.0** with a trademark notice reserving the
name for conforming implementations. This repository becomes
`mathlex-platform` and stays private with the platform (explain, CLI, MCP
server, bundle writer, lint, planter, gate report, ledger, API) and library
governance; firm packages are never published. The plan and the pre-publication
checklist are kept with the platform.

**Why not now.** M1 changed two published schemas; after publication each such
change is a change to a public standard. The IR meets a real producer in M2,
so publication follows the M2 gate. **Why Apache-2.0.** It lets a platform
embed the kernel and never contribute back, which is the thesis (charter §4);
Lean 4 and Mathlib made the same choice. **The pushback Fahad heard:** while
private, nobody outside reviews the specification, and a standard nobody has
read is not yet one.
