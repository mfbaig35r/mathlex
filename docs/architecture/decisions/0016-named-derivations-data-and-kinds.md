# 0016. Named derivations, library data and kinds

Status: Accepted (2026-12-13, Fahad Baig), as drafted, with the four
questions at the end answered as recommended. Drafted for M3 PR 3.3, where
`core` v1 needs it. It specifies what ADR 0005 already decided and never gave
a format; it does not change ADR 0005's text.

## Context

Three things the accepted design promises have no format.

- **Named derivations.** ADR 0005: "A package can name a derivation built from
  prelude operations, and claims and rules can cite it." Architecture §8 says
  the same. But a manifest carries only `types`, `sets`, `policy`, `owners`
  and (with PR 3.6) scope, and an expression has no way to cite anything by
  name. Every package that needs money in words, a date in the legal pattern
  or a closing date five business days after another writes the whole tree
  out again, in every claim and rule that uses it.
- **Library data.** ADR 0005: "Calendars are library data, read by
  `core.add_business_days`." Today a calendar can only be written inline, as
  a list of dates in the operation's `opts`, in every expression that uses
  it. And it cannot even be written there in a bundle: the published schema
  allows only scalars in `opts` (`common.v1.json`), while the kernel and the
  prelude vectors accept the list. A bundle whose derivation passes a
  calendar fails schema validation.
- **Kinds and their renderings.** `claims.md` §1: a claim's shown text must
  equal its value "as its kind renders it: the renderer is supplied by the
  library". The kernel has the hook (`KindRenderer`) and only the default
  renderer; no package can define a kind or say how one renders.

So `core` v1, as M3 PR 3.3 describes it (the basic kinds and their renderings,
the common named derivations, the common rules, the US federal holiday
calendar), cannot be written. Neither can anything after it that wants to
reuse `core` instead of restating it.

The constraint is ADR 0005's: the language is total, with "no loops,
recursion, variables, user functions". Whatever names a derivation must keep
every evaluation finite and every result the same in both kernels (K-8).

## Decision

### 1. Names are expanded before anything is checked

A named derivation is a **template**, not a function. Before an expression
is type-checked, the kernel replaces every citation of a name with the named
body, its parameters substituted by the citation's arguments, until no
citation is left. What is type-checked and evaluated is an ordinary prelude
tree. The evaluated language still has no variables and no user functions,
so ADR 0005's totality argument is untouched; this ADR adds a rewriting step
in front of it, and that step is what must be shown to terminate.

Two new leaves:

```json
{"use": {"package": "core", "name": "money-in-words"},
 "args": {"amount": {"claim": "loan_amount"}}}

{"param": "amount"}
```

- `use` cites a named derivation by its **package and local name**, never by
  a dotted prefix, so no namespace overlap can make a name ambiguous. `args`
  gives an expression for every parameter, and only those (else
  `args`).
- `param` may appear only inside a named derivation's body, and only for a
  parameter it declares (else `param`).
- A package may `use` names from itself and from the packages it imports,
  transitively, and from no other (else `unknown_name`). Imports
  are at exact versions, so a citation means one body.

### 2. Expansion terminates, and is bounded

- **No cycles.** Within the names visible to a package, the graph of which
  body uses which name must be acyclic. A cycle is refused when the package
  is loaded (`core.verdict.library`), so no expansion ever starts on one. The
  graph is finite (a bundle lists finitely many packages, each finitely many
  names), so with no cycle every expansion ends.
- **A size bound.** An acyclic graph can still expand exponentially (a body
  that uses another twice, which uses another twice, ...). The expanded tree
  of any one expression may hold at most **10,000 nodes**; beyond that the
  expression fails with `too_large`, and a claim fails with
  `core.claim.derivation` as any derivation error does today. The new
  errors (`unknown_name`, `args`, `param`, `too_large`) join the checking
  errors of `prelude.md` §2 (`syntax`, `unknown_op`, `arity`, ...): they are
  found before evaluation, at a JSON pointer, like the rest. The bound is a
  fixed number in the specification, the same in both kernels.
- **Order is fixed**: depth-first, arguments in the order the body cites
  them, so two kernels build the same tree and report the same first error.

### 3. Named data

A package may also name **data**: a JSON value with a declared type. The
first and only type is `dates`, a list of ISO dates (a holiday calendar).

```json
{"data": {"package": "core", "name": "us-federal-holidays"}}
```

A `data` citation is allowed exactly where the prelude takes a value of that
type from `opts`: today, `core.add_business_days`'s `calendar`. It is
replaced by the value during expansion, with the same visibility rule as
`use`. The published schema then allows a `data` citation in `opts`, which
also closes the inline-list mismatch above: a calendar is cited, not
written out.

### 4. Kinds

A package may define **kinds** in its own namespace (a kind's name starts
with its package's name and a dot). A kind declares:

- its value **type** (`text`, `number`, `bool`, `date`): a claim of that kind
  has its IR value read as that type, and a value that does not read is
  `core.claim.value`;
- optionally a **renderer**: a named derivation of that package with one
  parameter, `value`, returning text. The claim's shown text must equal its
  value rendered this way (`claims.md` §1).

A kind is looked up among the package that defines the document type and
its imports. Two packages in that closure defining the same kind is
`core.verdict.library`. **A kind nobody defines keeps today's default
rendering**, so every claim in every existing bundle checks exactly as it
does now.

### 5. Where they live

The manifest gains three optional blob fields, as `policy` is a blob today:

- `derivations`: `{name: {"params": [...], "body": expression}}`;
- `data`: `{name: {"type": "dates", "value": [...]}}`;
- `kinds`: `{kind: {"type": ..., "render": name}}`.

Every approval signs them with the rest of the manifest. The spec review
report prints each named derivation, data entry and kind in words, as it
prints rules today, so an approver reads what a name means once, where it is
defined.

## Alternatives considered

- **Each common derivation as a prelude operation.** Money in words already
  is one; business-day arithmetic is one. But "the closing date is five
  business days after the commitment date, on the federal calendar" is
  composition, not a primitive, and adding each such phrase to the kernel
  grows the trusted base and puts legal vocabulary in it (ADR 0001).
- **Real functions**, evaluated with a call stack. They would need their own
  termination argument at run time, a recursion check during evaluation, and
  more trusted code in both kernels. Expansion moves all of that to one
  rewriting step that ends before evaluation starts.
- **Producers inline everything** (today). It works. But `core` v1 cannot exist, each package
  restates the same trees, and an approver reviews the same logic once per
  package instead of once.
- **Calendars in the kernel.** Holiday calendars change yearly and differ by
  jurisdiction; they are content, and content belongs to the library.

## Consequences

- **`core` v1 becomes writable** (M3 PR 3.3): the basic kinds with
  renderers, the common named derivations, the common rules and the federal
  holiday calendar, each with a synthetic example. It ships as a new
  version of `core`; packages that import `core` 1.0.0 are unaffected until
  they move, and moving is the package's own versioned, approved change.
- **No existing verdict changes.** A bundle with no `use`, `data` or kind
  definitions is checked byte-for-byte as before; the corpus and conformance
  vectors are the proof, and must not move in the PR that implements this.
- **Kernel work**, each part a kernel PR with its specification and vectors:
  the expansion step and its errors (`prelude.md`), kind lookup and
  rendering (`claims.md`), the three manifest fields and their load-time
  checks (`bundle.md`, `manifest.v1.json`, `common.v1.json`). Estimated at
  150 to 250 core lines, inside the 5,500 budget (4,613 today). Both kernels
  must implement the same expansion order and bound (K-8).
- **Platform work**: lint checks names, parameters, cycles and kinds when a
  package is authored; the spec review report prints them; the bundle
  writer carries the three blobs.
- **The first producer** may cite `core` names instead of inlining trees.
  Nothing obliges it to; its current output keeps checking unchanged.

## Questions for Fahad, and his answers (2026-12-13: all as recommended)

1. **Expansion, not functions** (§1). The recommendation; it keeps ADR
   0005's "no user functions" true of everything that is evaluated.
2. **The size bound** (§2): 10,000 expanded nodes per expression. The
   largest expression in the corpus today has 48 nodes; the number is a
   guard, and changing it later is a specification change.
3. **Data types** (§3): `dates` only, until something else is needed.
4. **Should ADR 0005 also gain a one-line amendment** pointing here? It
   would put 0005 back to Proposed until accepted again. The recommendation
   is no: this ADR specifies what 0005 decided, and changes none of it.
