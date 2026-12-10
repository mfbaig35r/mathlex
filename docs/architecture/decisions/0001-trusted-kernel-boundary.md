# 0001. The trusted kernel boundary

Status: Accepted (2026-12-09, Fahad Baig). Amendment 1 (core budget 4,000)
Accepted 2026-12-09 by Fahad Baig.

## Context

Lean is trustworthy because its whole library rests on a small kernel that one
person can audit (the de Bruijn criterion), and that kernel knows no
mathematics. The first producer (ADR 0009) today checks drafts by regenerating
them with the same engine. That proves the engine agrees with itself, not that
the draft matches its evidence, and the engine is about 10,000 lines.

## Decision

- The kernel is a separate package, `mathlex-kernel`, whose whole interface is
  `check(bundle) -> verdict`. `explain(verdict) -> text` lives **outside** the
  kernel, in the platform (`mathlex.explain`): it produces prose for lawyers,
  cannot change a verdict, and will keep growing, so it must not spend the
  kernel's budget or review attention.
- It has two layers:
  - **core** (`mathlex_kernel.core`): claims, evidence, derivations, forms,
    rules, sign-off binding, check levels and verdicts, over the abstract
    document model. No file formats and no legal vocabulary.
  - **readers** (`mathlex_kernel.readers.<format>`): each one turns one format
    into the abstract document model. Readers never import each other or the
    checks in core.
- It is **pure**: no network, database, clock (the bundle carries `as_of`),
  environment variables or randomness, and no file access except reading the
  bundle.
- It uses **only the Python standard library**. CI fails on any other import.
- **Size budgets**, counted as Python lines excluding tests, blank lines and
  comments: **core 4,000 (Amendment 1; 2,500 as first accepted); docx reader
  900; xlsx reader 300; text reader 150; html reader 600** (M6). CI reports every count on every PR and fails above a
  budget. Raising a budget needs an ADR.
- A bundle's **trusted base** is the core plus the readers it uses, and the
  verdict records which readers ran.
- **100% branch coverage**, and every kernel PR is titled `kernel: …` and
  reviewed line by line.
- **No legal vocabulary.** CI scans kernel code for a list of practice words.
  Kinds, terms and rules belong to library packages.

## Consequences

- Things that are large but untrusted stay outside the kernel, and the kernel
  only checks what they produce. Examples: aligning a human draft to its form,
  OCR, finding claims in free text.
- Excel display formats are not reproduced. The kernel reads raw cell values,
  and display rounding is an explicit derivation.
- A new format means a new reader with its own specification, budget and
  review, never a change to core.
- The docx budget of 900 covers the **M1 subset** (ADR 0004). Numbering and
  style resolution in M3 walk the inheritance chain from document defaults
  through table, paragraph and character styles to direct formatting, plus
  abstract numbering and level overrides, and are expected to need a raise.
  That raise is taken by ADR at M3, with the counts in hand, never by
  compressing code to fit. Dense code in the most trusted, most bug-prone
  component is worse than a larger budget.
- The 2,500-line core is achievable only with `explain` outside it. A rough
  tally of the M1 pieces lands between 2,300 and 2,800 lines, so the budget is
  reviewed against the real count at the M1 exit.

## Amendment 1: the core budget (Accepted 2026-12-09)

**What happened.** The core budget of 2,500 lines was set before any kernel
code existed and accepted as D9 on the same day. The review that preceded it
said the figure was tight and that the real count would be reviewed at the
M1 exit. After M1 PR 1.7 the count is 2,044 with five kernel stages still to
write, so the budget will be exceeded inside M1. This amendment is taken now,
with the counts in hand, rather than by compressing code to fit.

**The counts after PR 1.7**, in counted lines:

| Module | Lines | What it is |
|---|---|---|
| `core/prelude.py` | 638 | every derivation operation and its type rule (ADR 0005) |
| `core/bundle.py` | 359 | bundle loading and verification |
| `core/model.py` | 300 | the abstract document model, paths, JSON form |
| `core/schema.py` | 229 | the JSON Schema subset validator |
| `core/derive.py` | 158 | the derivation engine |
| `core/canonical.py` | 127 | canonical JSON and content addresses |
| `core/opc.py` | 116 | the OPC container shared by docx and xlsx |
| `core/values.py` | 73 | derivation values and types |
| `core/failures.py` | 32 | ERR-1 records |
| glue | 12 | package and entry point |
| **total** | **2,044** | |

**What remains in M1**, estimated from the plans in `docs/roadmap/M1.md`:
claim checks about 350; forms about 300; schema, obligations and rules about
150; records about 200; levels, status, verdict and certificates about 300.
That is about 1,300 more, landing near 3,350 at the M1 exit. M3 adds defined
terms, cross-references, presentation invariants and document-set rules,
estimated at a further 300, so about 3,650.

**Decision.** The core budget becomes **4,000 lines**. That covers M1 and the
M3 additions with roughly ten percent headroom, so this is one decision rather
than two. 4,000 lines of plain Python is about a hundred pages: still a kernel
one engineer can audit in a week, which is the test the de Bruijn criterion
sets. For comparison, Lean 4's kernel is several thousand lines of C++.

**What does not change.** Everything else in this ADR: standard library only,
purity, layering, 100% branch coverage, no legal vocabulary, the reader
budgets, and the rule that a budget is raised by ADR and never by compressing
code. The largest module, the prelude, is large because it is table-driven
and readable; making it smaller would make it worse.

**Alternatives.** Raise to 3,500 now and revisit at M3 (two decisions instead
of one). Move the formatting operations (money words, ordinals, date
patterns) out of the kernel into library data (rejected: ADR 0005 keeps every
operation in the kernel so two kernels implement one specification).
