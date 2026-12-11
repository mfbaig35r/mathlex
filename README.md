# Mathlex

A universal kernel for checking legal documents against their evidence, on
the model of the Lean theorem prover and its Mathlib library.

Untrusted machinery proposes: drafting systems, people, tactics and models. A
small deterministic kernel disposes. It checks every claim in a document, and
the approved form text around them, against the sources, a shared versioned
library and recorded human sign-offs. Then it says what is matched, what rests
on whose sign-off, and what is still open.

The kernel knows no law, no file format and no producer. Practice knowledge
lives in library packages, formats in small readers, and producers emit a
published claim IR.

## The thesis

Mathlex is meant to be a trust primitive that legal platforms embed, not an
application that competes with them. An open specification, a deterministic
kernel and portable certificates make a verdict worth the same whichever
platform produced the document. The kernel here is the reference
implementation of that specification, not the specification itself: a second
kernel written from `kernel/spec/` must produce the same bytes, and
`conformance/` is how it proves that. The library should grow into a
composable body of lawyer-governed, executable legal knowledge, as Mathlib did
for mathematics. The charter (`docs/CHARTER.md` §4) states the thesis together
with the four things it asks for that the artefact does not yet give.

## What is here

| Path | What it is |
|---|---|
| `kernel/` | The reference kernel, `mathlex-kernel`: `check(bundle) -> verdict`. Python 3.13, standard library only, pure, 100% branch coverage, under line budgets enforced in CI. Its specification is `kernel/spec/`. |
| `schemas/` | The published JSON schemas: bundle, claim IR, records, library packages, verdict. A schema change is a standards change with a version bump. |
| `conformance/` | The vectors every specification is checked against, and a runner that scores any kernel, written in anything, against them. |
| `corpus/` | Synthetic cases with their expected verdicts: generated NDAs and leases, and three invented deals on public forms exported by the first producer with their compiled packages. No case derives from a real document, deal or client; `corpus/PROVENANCE.md` lists every file. |
| `docs/` | The charter, requirements, architecture, roadmap and architecture decision records. |

Not here: the platform around the kernel (explanation, the command line, the
MCP server, the bundle writer, library lint, the defect planter and the gate
report), library governance tooling, and any firm's packages. Those stay
private.

## Running the kernel

```
uv sync
uv run mathlex-check conformance/vectors/verdict/clean
```

`mathlex-check` takes one bundle directory (`kernel/spec/bundle.md`) and prints
the verdict as canonical JSON. Exit status 0 means the bundle checked and the
verdict says what level each claim reached, 1 that the bundle did not load, 2
bad usage. The end-to-end vectors under `conformance/vectors/verdict/` are
ready-made bundles with the exact verdict expected beside each:

```
uv run python conformance/run.py --kernel "uv run mathlex-check" conformance/vectors/verdict
```

The corpus is larger and one step further back: each case under `corpus/`
holds a document, its sources, its claim IR and its records as a producer
emits them, with the expected verdict beside them. Assembling a case into a
bundle is the platform's job (`mathlex corpus run`, not published); a second
platform assembles it the same way from `kernel/spec/bundle.md` and compares.

## Running the conformance suite against another kernel

Each specification in `kernel/spec/` names the vector family that checks it
under `conformance/vectors/`. Stage vectors are plain JSON a second kernel
feeds its own harness; end-to-end vectors are whole bundles with the exact
verdict bytes expected. The runner takes any command:

```
python conformance/run.py --kernel "./target/release/mathlex-check" conformance/vectors/verdict
```

A kernel conforms when it passes every vector byte for byte. Where the
specification is silent and two kernels could reasonably differ, the
specification is wrong: fix it first, then the vectors, then the kernels.
`conformance/README.md` has the layout and the rules.

## What a verdict is, and is not

A verdict is a certificate per claim: **Matched** (the claim's value is in the
source at the place named), **Attested** (a person's attestation covers it),
**Assumed** (a named assumption or sign-off stands in for evidence) or **Open**
(nothing covers it, with the goal that would close it). It is issued under a
trust root that names the authority whose records the kernel believed. The
only authority that exists in this repository is `rehearsal`, which warrants
nothing and says so in every verdict.

Mathlex the project warrants the specification and the reference kernel's
conformance to it, and nothing else. It does not operate an authority, issue
trust roots, or warrant the people, records, packages or documents behind any
verdict. What an authority warrants, and how a host decides which authorities
to recognise, is `docs/architecture/decisions/0015-the-authority.md`. The
kernel checks that a document satisfies a rule a lawyer wrote; whether the
rule is right is the lawyer's, and the library's governance is by named
approvers, revocation and provenance, not by the checker.

## Status

Milestone 2 is complete: the first producer's adapter exports three invented
deals on public forms, and the gate over that corpus reports no false alarms
on clean cases and no planted defect missed (`docs/ROADMAP.md`). The
specification is at version 0.2 of its schemas and may still change; from
publication on, every schema change is a versioned standards change.

## Licence and name

Apache-2.0 (`LICENSE`). "Mathlex" names the specification and the
implementations that pass `conformance/`; a kernel that does not pass it may
not be called Mathlex (`NOTICE`).
