# 0018. `core.min` and `core.max` take dates, and lists beside single values

Status: Accepted (2026-12-28, Fahad Baig), as recommended in M6's IR generality
review (R-1). It widens two prelude operations (`prelude.md` §3); no other
operation, schema or bundle format changes.

## Context

A playbook needs to compare a date a contract may leave out with one it always
states: "the end date, where one is stated, is not before the effective date". ADR
0017 made an optional claim readable as `*:id`, the list of its values, empty when
no document has it. But nothing could compare that list with a date:

- `core.le` takes two numbers or two dates, not a list;
- `core.min` and `core.max` took numbers only, and either several numbers or one
  list, never both;
- reading the optional claim directly does not run when it is absent.

So the rule could not be written, and the second producer's package left it out.

## Decision

`core.min` and `core.max` take one or more arguments, each a number, a date, or a
list of them, all of one type (an empty list fits either). Lists are flattened: the
result is the least or greatest of every value given. Nothing at all is `empty`, as
before.

The rule then reads

```
core.le(effective_date, core.min(*:end_date, effective_date))
```

which holds when no end date is stated (the minimum is the effective date) and
fails exactly when a stated end date is earlier.

Every expression that ran before runs the same: several numbers, or one list of
numbers, give the same result. Numbers and dates together are a `type` error.

## Alternatives considered

- **An `opts.empty` value for an empty list.** Options are plain JSON, not
  expressions, so the fallback could not be another claim's value, and this rule
  needs exactly that.
- **An operation that does not check the branch it does not take.** It would break
  "checking happens before evaluation" (`prelude.md` §2), which every vector relies
  on.
- **No change; make such dates required, or leave the rule out.** Playbooks are
  made of optional terms (M6's review, F2).

## Consequences

- `prelude.md` §3 says it, and six prelude vectors show dates, a list beside a
  single value, an empty list beside a date, numbers as before, and both type
  errors.
- No verdict changes: no committed vector or corpus case used `core.min` or
  `core.max` with dates or mixed arguments.
- A second kernel (M8) implements the same, and the vectors check it.
