# Document-type schema, obligations and rules

Status: specified 2026-12-09 (M1 PR 1.10). Implements architecture §4 steps 6
and 7 and §7, K-4 and K-12. Reference implementation:
`mathlex_kernel.core.rules`. Vectors: `conformance/vectors/rules/cases.json`.

The library describes each document type with a **schema**: the claims a
document of that type has, their kinds, which are required and which may
repeat. It also gives **rules**: propositions in the derivation language that
a document, or a document set, must satisfy. The kernel applies both; it
defines neither.

## 1. The type schema

```json
{
  "claims": {
    "party_a": { "kind": "core.party.name", "required": true },
    "riders.tax_credit": { "kind": "core.flag" },
    "unit[].rent": { "kind": "core.money.usd", "repeat": { "min": 1, "max": 56 } }
  },
  "rules": [
    { "id": "example.closing-before-outside",
      "holds": { "op": "core.le", "args": [ { "claim": "closing_date" }, { "claim": "outside_date" } ] },
      "explain": "The closing date must not be after the outside date." }
  ]
}
```

- `claims` is keyed by claim id. A key of the form `base[]` or `base[].rest`
  is a **repeating** claim: IR claims `base[0]`, `base[1]`, … (`base[0].rest`,
  …) all belong to it. `kind` is required; `required` defaults to false;
  `repeat` gives `min` (default 0) and optional `max`, and applies only to
  repeating claims.
- `rules` is a list of `{id, holds, explain}`. `holds` is an expression of
  type bool; `explain` is the sentence a person sees when it fails. Any other
  key on a rule is library metadata (a playbook position's `tier`, for one):
  the kernel ignores it.

A malformed schema is a `ValueError` when read; library CI keeps that from
reaching the kernel.

## 2. Schema and obligations

Over a document's IR:

| Finding | Code | Class |
|---|---|---|
| a claim whose id (or repeating id) the type does not declare | `core.schema.unknown` | `spec_or_mapping` |
| a claim whose `kind` differs from the declared kind | `core.schema.kind` | `spec_or_mapping`, with expected and found |
| a required claim that is absent | `core.schema.obligation` | `spec_or_mapping`; the verdict turns it into an unmet obligation on the goal list (K-12) |
| a repeating claim present fewer than `min` or more than `max` times | `core.schema.repeat` | `spec_or_mapping`, with the bound expected and the count found |

## 3. Rules

A rule's `holds` runs with no quote and the document's scope (`claims.md`
§4): its own claims, `doc:id` and `*:id`. A set rule runs with a scope that
has no own claims, only `doc:id` and `*:id`.

In that scope, `*:id` is the empty list for every non-repeating claim id
that the type declares (for a set rule, that the type of any document in the
set declares) and no document has (ADR 0017). A rule says what an absent
optional claim means through it: `core.count` and `core.sum` of the empty
list are 0. Reading an absent claim directly still does not run.

| Finding | Code | Class |
|---|---|---|
| the expression does not check or evaluate | `core.rule.invalid` | `spec_or_mapping`, with the derivation error |
| the result is not `true` | `core.rule.false` | `rule`, with `explain` as the message, `true` expected and the rendered result found |

`rule` is a sixth error class beside the requirements' five: a rule failing
is neither a value disagreeing with its source nor a mapping error, it is the
document saying something the type forbids.

## 4. Set membership

A set type's definition may name its **members**: the document types a set
of that type holds, and how many of each (M3 PR 3.8).

```json
"members": {
  "us.example.commitment": { "min": 1, "max": 1 },
  "us.example.loan-agreement": { "min": 1 }
}
```

Keys are type names without versions (a bundle document's `type` up to its
`@`); each value is read as a claim's `repeat` is (§1: `min` defaults to 0,
`max` to no limit, `max` not below `min`). A set type that names no members
admits any documents.

| Finding | Code | Class |
|---|---|---|
| a document of a type the set does not name | `core.set.member` | `rule`, with the admitted types expected (comma-separated, sorted) and the type found; once per type |
| a named type held fewer than `min` or more than `max` times | `core.set.member` | `rule`, with the bound expected (`1`, `1 to 2`, `1 to any`) and the count found |

These are set failures (`verdict.md` §7): the set is a draft while any
stands. Per-member obligations, such as every agreement naming the
commitment's borrower, are set rules over `*:id` and `doc:id` (§3).

## 5. Vectors

`conformance/vectors/rules/cases.json`: each case has `claims` (IR claims, minimal: id,
kind, value), optional `others` (other documents' claims), a `schema`, and
`expected` failures as `{code, claim, rule, expected, found}` with absent
fields null, in order. The rules run with the schema's claims declared (§3).
A kernel passes when the failures match exactly.
