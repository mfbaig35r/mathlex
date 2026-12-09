# 0002. Languages for the kernels and the platform

Status: Accepted (2026-12-09, Fahad Baig)

## Decision

- **Reference kernel: Python 3.13, standard library only.** The first
  producer, its corpus tooling and its tests are Python, and the kernel is
  called in-process from its validate stage.
- **Second kernel (K-8): Rust**, in `kernel-rs/`, in M8. A different
  language with different XML, zip and decimal libraries means the two kernels
  do not share parser bugs. It is built as a CLI that reads the same bundle and
  writes the same canonical verdict JSON. CI runs both on the whole corpus and
  fails on any difference, byte for byte.
- **Platform: Python 3.13**, with the stack the first producer already uses:
  FastAPI, SQLAlchemy and Alembic on PostgreSQL, Pydantic, and the official
  `mcp` SDK. Shared habits and code review across the two codebases matter
  more than novelty.

## Why not one language

A second implementation only finds bugs if it fails differently. Writing it in
the same language would tempt sharing code, which defeats the purpose.

## Consequences

- The kernel's behaviour must be specified in prose and test vectors
  (`kernel/spec/`), not only in code, so the Rust kernel has something to
  implement. The spec is written alongside the Python kernel from M1.
