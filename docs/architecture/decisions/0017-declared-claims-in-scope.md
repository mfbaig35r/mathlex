# 0017. A declared claim no document has is an empty list to `*:id`

Status: Accepted (2026-12-23, Fahad Baig), as drafted, for M6 PR 6.2. It
changes what a scope holds (`claims.md` §4); no operation, schema or bundle
format changes.

## Context

A type may declare a claim that is not required: a term a document states
only sometimes. Playbooks are made of such terms. On the Common Paper Mutual
NDA's Cover Page, the Term of Confidentiality is either a number of years or
"In perpetuity", and the MNDA Term either expires after a number of years or
continues until terminated. A position such as "confidentiality is at most
3 years" speaks about the years where the document states them; where it
states perpetuity, another position ("never in perpetuity") speaks instead.

No rule can say that today.

- Reading the claim directly (`{"claim": "confidentiality_years"}`) is a
  `core.rule.invalid` failure (`spec_or_mapping`) when the document does not
  have it: the rule "does not run".
- `core.if` evaluates both branches (`prelude.md` §3), so it cannot guard a
  read.
- `*:id`, the list of that id's values across the bundle, exists only when
  some document has the claim. When none does, the reference is not in scope
  and the rule does not run either.

So a perpetual NDA, which the playbook should judge on one walk-away
position, also reports three rules that do not run; and an NDA that continues
until terminated, which every position accepts, cannot be final-eligible.
A second producer's adapter would meet the same wall with any optional term.

## Decision

In a document's scope, which its rules and its claims' derivations share,
`*:id` is the **empty list** for every non-repeating claim id the document's
type declares that no document in the bundle has. In a set's scope, which its
rules see, the same holds for every non-repeating claim id that the type of
any document in the set declares.

- Nothing else changes. A direct reference to an absent claim still does not
  run: a rule that reads one value means that value must be there, and its
  absence is a mapping problem, as before.
- Repeating declarations (`base[]`, `base[].rest`) add nothing: their ids are
  `base[0]`, `base[1]` and so on, and a rule reads them as it does today.
- The existing operations already work on the list: `core.count` gives 0,
  `core.sum` gives 0, `core.all_equal` is true. A rule says what absence means
  by choosing one, for example "the stated years, summed, are at most 3": true
  when no years are stated, and a separate rule for the alternative.

## Alternatives considered

- **A presence operation,** asking whether a claim exists without reading it.
  More expressive, but a new prelude operation, with checking rules of its own
  (its argument is a claim id, not a value), for what the existing list
  operations already express once the list exists.
- **No change; record the gap for the IR generality review (M6 PR 6.5).** The
  playbook would then misjudge perpetual and open-ended agreements, and every
  producer with optional terms would work around the kernel.
- **Make every optional claim read as a default value.** A default would be
  the kernel deciding what absence means; the rule should.

## Consequences

- `claims.md` §4 and `schema-rules.md` §3 say it; three rule vectors show an
  absent declared claim as an empty list, a present one in the list, and a
  direct read of an absent claim still failing, and a fourth shows that a
  repeating declaration adds nothing.
- Verdicts change only for bundles whose rules referenced `*:id` for a
  declared claim no document had: such a rule no longer fails as
  `core.rule.invalid`, and runs. No committed vector or corpus case does.
- A second kernel (M8) implements the same scope, and the vectors check it.
