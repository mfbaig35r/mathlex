# 0005. The derivation language

Status: Accepted (2026-12-09, Fahad Baig)

## Context

Many claims exactly match no source span: a deposit at 125% of repair costs,
whole-dollar rounding, names upper-cased for a signature block, joined lists.
To check them, the kernel must re-run the derivation, so the derivation
language is part of the trusted base. The first producer keeps transforms as
Python functions and rules in its own expression language, neither of which
the kernel can run.

## Decision

- Derivations are **JSON expression trees**: `{"op": …, "args": […], "opts": {…}}`,
  plus the leaves `quote`, `claim`, `number`, `text`, `bool` and `date`. There
  is no text syntax, so the only parser is the `json` module.
- The language is **total**: no loops, recursion, variables, user functions,
  I/O, clock or locale. Every operation terminates and is defined for every
  input of its declared types, or fails with a named error.
- **Exact arithmetic:** `decimal.Decimal` with a fixed context. Division
  declares its scale, and rounding declares its mode (half-up or half-even) and
  place.
- A **fixed prelude** of `core.*` operations (architecture §8). It covers every
  transform and rule the first producer uses, plus the date arithmetic other
  practice areas need: day counts, adding months with an end-of-month rule, and adding
  business days on a library calendar. Each operation is specified in
  `kernel/spec/prelude.md` with test vectors. Adding or changing an operation
  is a kernel change, and the prelude is versioned with the kernel.
- **Library packages compose, never extend.** A package can name a derivation
  built from prelude operations, and claims and rules can cite it, but it
  cannot add a primitive. Calendars are library data, read by
  `core.add_business_days`.
- **Rules use the same language.** A rule is a derivation of type bool that
  must evaluate to true.
- Type checking happens before evaluation. A derivation that does not type-check
  makes its claim fail. It does not make the bundle fail.
- **Case operations are defined over a closed character range.** `upper`,
  `lower` and `title` are defined for ASCII and the Latin-1 Supplement only,
  using simple one-to-one mappings. Any other character makes the operation
  fail with a named error, and full mappings (such as ß to SS) are never
  applied. Unicode case tables differ between Python versions and Rust, and
  byte-for-byte agreement between the two kernels (K-8) cannot rest on them.
  Widening the range is a prelude change with its own vectors.

## Alternatives rejected

- **Existing policy languages (Rego, Cedar, CEL).** They are built for
  authorization, not value derivation, and their engines would add far more
  trusted code than the prelude.
- **Python expressions.** They cannot be made total or safe within the budget.

## Consequences

- The first producer's adapter translates its transforms and rules into
  prelude trees.
  Any transform it cannot translate leaves that claim `assumed`, flagged, until
  the prelude covers it.
