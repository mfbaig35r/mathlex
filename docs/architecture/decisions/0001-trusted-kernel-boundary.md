# 0001. The trusted kernel boundary

Status: Accepted (2026-12-09, Fahad Baig). Amendment 1 (core budget 4,000)
Accepted 2026-12-09 by Fahad Baig. Amendment 2 (core budget 4,500) Accepted
2026-12-09 by Fahad Baig at the M1 exit review. Amendment 3 (core 5,500, docx 1,400)
Accepted 2026-12-11 by Fahad Baig in M3 PR 3.4.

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
  comments: **core 5,500 (Amendment 3; 4,500 under Amendment 2; 4,000 under
  Amendment 1; 2,500 as first accepted); docx reader 1,400 (Amendment 3; 900
  as first accepted); xlsx reader 300; text reader 150; html reader 600**
  (M6). CI reports every count on every PR and fails above a budget. Raising
  a budget needs an ADR.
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

**What remains in M1**, estimated from the M1 plan:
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

## Amendment 2: the core budget at the M1 exit (Accepted 2026-12-09)

**What happened.** Amendment 1 estimated the M1 exit count at about 3,350 and
set 4,000 to cover M1 and M3 with headroom. The real count at the M1 exit is
**4,000 exactly**, reached only after three one-line helpers were inlined to
stay under. The estimate was wrong in three places: the verdict stage took
518 lines against 300 (readers by media type, the library resolved from the
manifest, caps, accepted open items, the set verdict); records took 412
against 200 (binding to every hash, policy, quotes, coverage, source
currency, deviation and open-item acceptance); rules took 185 against 150.
The stages that were estimated from existing specifications (claims, forms)
came in close.

**The counts at the M1 exit**, in counted lines:

| Module | Lines | What it is |
|---|---|---|
| `core/prelude.py` | 638 | every derivation operation and its type rule (ADR 0005) |
| `core/verdict.py` | 518 | levels, status, goals, certificates, the set, the verdict |
| `core/records.py` | 412 | records in force, binding, policy, quotes, coverage, source currency |
| `core/claims.py` | 411 | location, shown text, evidence by type, normalizations, cycles |
| `core/forms.py` | 390 | the form-text check |
| `core/bundle.py` | 378 | bundle loading and verification, library blobs, approvals |
| `core/model.py` | 300 | the abstract document model, paths, JSON form |
| `core/schema.py` | 229 | the JSON Schema subset validator |
| `core/rules.py` | 185 | type schema, obligations, rules |
| `core/derive.py` | 158 | the derivation engine |
| `core/canonical.py` | 127 | canonical JSON and content addresses |
| `core/opc.py` | 116 | the OPC container shared by docx and xlsx |
| `core/values.py` | 73 | derivation values and types |
| `core/failures.py` | 33 | ERR-1 records |
| glue | 32 | package, `check`, entry point |
| **total** | **4,000** | |

**What still has to land in core.** A `capped_by` field on certificates, so a
claim capped at Assumed says why (about 15 lines; found by the first live MCP
session). The presentation step (K-11, architecture §4 step 8), estimated at
300 in Amendment 1 and not yet written. Together about 4,300.

**Decision.** The core budget becomes **4,500 lines**: the two known
additions with roughly 200 lines of headroom. The figure has now been reset
twice, both times with the count in hand. The lesson is that the budget is a
reporting device, not the guarantee: the guarantee that the kernel stays
small enough to trust is that a second, independent kernel (M8) must agree
with it on the whole corpus, and 4,500 lines of table-driven Python is still a
kernel one engineer can audit in a week.

**What does not change.** Everything in Amendment 1's "what does not change",
and the rule that the budget is raised by ADR and never by compressing code.

## Amendment 3: the M3 budgets (Accepted 2026-12-11)

The M3 plan (`docs/roadmap/M3.md`, agreed 2026-12-11) said the raise this ADR
named on 2026-12-09 for numbering and style resolution would be taken by
amendment in the first PR that crosses a budget, with the counts in hand.
Fahad agreed on 2026-12-11 to extend the kernel where it is justified.

**The counts.** After PR 3.1 (numbering) and PR 3.2 (style resolution) the
docx reader stands at 800 of 900: the two readers' property helpers are one
module, and resolution needed 163 lines rather than the 250 estimated. After
PR 3.4 (defined terms and cross-references, 64 counted lines in `core/terms.py`,
a paragraph walker in `core/model.py` shared with presentation, and the
verdict's wiring) the core stands at **4,548 of 4,500**. PR 3.8 (document
sets, about 150) follows in M3.

**Decision.** Core **5,500**; docx reader **1,400**. The headroom is
deliberate, as in Amendments 1 and 2: the figures are what M3's remaining
plan projects plus room for what the M3 exit review finds, and dense code in
the most trusted component is worse than a larger budget. The xlsx, text and
html budgets are unchanged. CI enforces the new figures from this PR.

**What spends it, and what does not.** Terms and cross-references are
document-level propositions the library declares and the kernel evaluates,
the same shape as presentation invariants; they belong in core. Nothing in
3.4 is a report, a renderer or prose, which stay outside the kernel (K-15).
