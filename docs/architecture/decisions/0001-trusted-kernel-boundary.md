# 0001. The trusted kernel boundary

Status: Accepted (2026-12-09, Fahad Baig)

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
  comments: **core 2,500; docx reader 900; xlsx reader 300; text reader 150;
  html reader 600** (M6). CI reports every count on every PR and fails above a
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
