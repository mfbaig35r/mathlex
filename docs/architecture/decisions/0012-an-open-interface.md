# 0012. An open interface (and, later, maybe open source)

Status: Accepted (2026-12-09, Fahad Baig). Licensing is decision D1, Fahad's call.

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
