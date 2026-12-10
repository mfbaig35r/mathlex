# The derivation language and its prelude

Status: part 1 specified 2026-12-09 (M1 PR 1.6): values, arithmetic, logic,
text. Part 2 (money, numbers, dates, choices) follows in PR 1.7. Implements
ADR 0005 and architecture §8. Reference implementation:
`mathlex_kernel.core.derive`. Vectors: `vectors/prelude/`.

Derivations are how the kernel re-computes a claim's value from its evidence
and from other claims, and how rules are written. The language is **total**:
every expression either type-checks and evaluates to a value, or fails with a
named error. There are no loops, recursion, variables, I/O, clock or locale.
Library packages compose these operations into named derivations; only the
kernel defines operations, and adding one is a kernel change with vectors.

## 1. Values and types

| Type | Values | JSON form (vectors, scopes) |
|---|---|---|
| `number` | exact decimals | `{"number": "1250000.00"}` |
| `text` | Unicode strings | `{"text": "…"}` |
| `bool` | true, false | `{"bool": true}` |
| `date` | calendar dates | `{"date": "2026-12-09"}` |
| `list:<T>` | lists of one type | `{"list": [ … ]}` |

A number keeps its scale: `1.50` is not written `1.5`. Two numbers are
**equal** when they have the same value (`1.50` equals `1.5`). Text is
compared exactly. An empty list has type `list:any`, which fits any list type.

**Rendering** a value as text (used by `format`, and by the kernel when it
compares a derived value with what a document shows): numbers in plain
notation with their scale (`format(d, "f")` in Python terms: no exponent),
booleans as `true` / `false`, dates as ISO 8601, text as itself. Lists have
no text form.

## 2. Expressions

An expression is a JSON object: either a **leaf** with exactly one key, or an
**operation** with `op`, `args` and optional `opts`.

| Leaf | Type | Meaning |
|---|---|---|
| `{"quote": true}` | text | the evidence quote of the claim being checked; an error (`quote`) when there is none in scope |
| `{"claim": "<ref>"}` | the claim's type | another claim's value: `id` in this document, `doc:id` in another, `*:id` across a set (a list); unknown: error `claim` |
| `{"number": "<decimal>"}` | number | a literal; must match `^-?(0|[1-9][0-9]*)(\.[0-9]+)?$`, else `number` |
| `{"text": "…"}` | text | a literal |
| `{"bool": true}` | bool | a literal |
| `{"date": "YYYY-MM-DD"}` | date | a literal; must be a real calendar date, else `date` |

An operation: `{"op": "core.add", "args": [e1, e2], "opts": {…}}`. Any other
shape is `syntax`. An unknown `op` is `unknown_op`. The wrong number of
arguments is `arity`. Arguments of the wrong type are `type`. A missing or
malformed option is `option`.

**Checking happens before evaluation.** Every argument is checked (depth
first, left to right) and every error names a JSON pointer into the
expression (`/args/1/args/0`). An expression that does not check never
evaluates, so evaluation errors are only `division_by_zero`, `overflow`,
`text_range` and `empty`.

## 3. Arithmetic

Decimal arithmetic in one fixed context: 34 significant digits, half-even
rounding, with overflow, invalid operation and division by zero as errors
(`overflow`, `division_by_zero`).

| Operation | Arguments | Result |
|---|---|---|
| `core.add` | 2 or more numbers | their exact sum |
| `core.sub` | 2 numbers | `a − b`, exact |
| `core.mul` | 2 or more numbers | their exact product |
| `core.div` | 2 numbers; `opts.scale` integer ≥ 0, `opts.mode` `half_even` (default) or `half_up` | the quotient computed to 34 significant digits, then rounded to `scale` decimal places by `mode` |
| `core.round` | 1 number; `opts.place` integer (negative rounds to tens, hundreds), `opts.mode` as above | the number rounded to `place` decimal places |
| `core.min`, `core.max` | 1 or more numbers, or one `list:number` | the least / greatest; an empty list is `empty` |
| `core.sum` | 1 or more numbers, or one `list:number` | their sum; an empty list is `0` |

Results keep the scale arithmetic gives them: `1.5 + 1.5` is `3.0`,
`2 × 1.25` is `2.50`.

## 4. Logic

| Operation | Arguments | Result |
|---|---|---|
| `core.eq` | 2 values of the same type | equality as in §1; lists elementwise |
| `core.lt`, `core.le` | 2 numbers or 2 dates | ordering |
| `core.and`, `core.or` | 2 or more bools | conjunction / disjunction (all arguments are evaluated) |
| `core.not` | 1 bool | negation |
| `core.if` | a bool and two values of one type | the second when true, else the third (both are evaluated) |
| `core.all_equal` | 1 list | true when every element equals the first; an empty or one-element list is true |
| `core.count` | 1 list | its length as a number |

## 5. Text

| Operation | Arguments | Result |
|---|---|---|
| `core.upper`, `core.lower` | 1 text | case-mapped within the closed range (§6) |
| `core.title` | 1 text | lower-cased, then the first character of every word upper-cased when it is a letter; a word is a maximal run of letters and ASCII digits (§6), so `3rd` stays `3rd` and `o'neil` becomes `O'Neil` |
| `core.trim` | 1 text | with U+0020, U+0009, U+000A and U+000D removed from both ends; no other whitespace |
| `core.concat` | 1 or more texts | joined with nothing between |
| `core.join` | one `list:text`; `opts.sep` text (required), `opts.final` text (optional) | joined with `sep`, except that the last two elements are joined with `final` when given and there are at least two |
| `core.lines` | one `list:text` | joined with `\n` |
| `core.format` | any number of non-list values; `opts.pattern` text with `{name}` holes, `opts.names` one name per argument | the pattern with each hole replaced by the rendering (§1) of the argument of that name; the set of holes must equal the set of names, else `option` |

## 6. The case-mapped range

`upper`, `lower` and `title` are defined only for code points U+0000 to
U+00FF. Any character above U+00FF makes the operation fail with
`text_range`. Within the range, the mapping is one-to-one:

- `a`–`z` ↔ `A`–`Z`;
- U+00E0–U+00FE except U+00F7 (÷) ↔ U+00C0–U+00DE except U+00D7 (×);
- every other character maps to itself. In particular `ß` (U+00DF), `ÿ`
  (U+00FF) and `µ` (U+00B5) never change, because their Unicode mappings
  leave the range or are not one-to-one.

A **letter**, for `title`, is any character that one of these mappings
touches, plus `ß` and `ÿ`. A **word** is a maximal run of letters and ASCII
digits; anything else (apostrophes, spaces, hyphens, punctuation) ends a
word. Only a word's first character is upper-cased, and only if it is a
letter.

## 7. Vectors

`vectors/prelude/part1.json` holds cases with a `name`, an `expression`, an
optional `scope` (`quote` text and `claims` as a map of reference to typed
value), and either `result` (a typed value) or `error` (a code). Error cases
may also give `path`, the JSON pointer the error must name. A kernel passes
when checking and evaluating each expression gives exactly the result or
exactly the error.
