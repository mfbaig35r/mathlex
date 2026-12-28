# The derivation language and its prelude

Status: part 1 specified 2026-12-09 (M1 PR 1.6): values, arithmetic, logic,
text. Part 2 specified 2026-12-09 (M1 PR 1.7): money, numbers, dates,
choices. Implements
ADR 0005 and architecture §8. Reference implementation:
`mathlex_kernel.core.derive`. Vectors: `conformance/vectors/prelude/`.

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
`text_range`, `empty`, `parse` (text that is not the number or date it should
be) and `domain` (a value outside what the operation is defined for).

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
| `core.min`, `core.max` | 1 or more numbers or dates, and lists of them, all of one type (ADR 0018) | the least / greatest of every value given, each list's items counted one by one; nothing at all is `empty` |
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

## 7. Money and numbers

These operations take a **number or a text**. A text is parsed as a number:
optional parentheses or a leading minus for negative, an optional `$`, `€`
or `£`, digits with optional grouping commas, an optional fraction. Anything
else is `parse`. Operations that need a whole number give `domain` for a
fraction.

| Operation | Arguments and options | Result |
|---|---|---|
| `core.money` | 1 number or text; `opts.symbol` text (default `$`), `opts.cents` bool (default true) | the amount rounded half-even to cents (or whole units when `cents` is false), digits grouped in threes with commas, the symbol before the digits and a leading `-` for negatives: `-$1,234.57`, `$1,234` |
| `core.money_words` | 1 number or text; `opts.unit` text (default `Dollars`) | the amount rounded half-even to cents, as `<Integer Words> <unit> and <cents>/100` with every word capitalised, including after hyphens: `One Thousand Two Hundred Thirty-Four Dollars and 56/100`; negative is `domain` |
| `core.integer_words` | 1 whole number or text | American English words, lower case, no `and`, hyphenated tens: `one hundred twenty-three million four hundred fifty-six thousand seven hundred eighty-nine`; scales to quadrillion; `0` is `zero`; negative or ≥ 10^18 is `domain` |
| `core.ordinal` | 1 whole number ≥ 1 or text; `opts.words` bool (default false) | `1st`, `2nd`, `3rd`, `4th`, `11th`, `12th`, `13th`, `21st`, `111th`; with `words`, the integer words with the last word made ordinal: `first`, `second`, `third`, `fifth`, `eighth`, `ninth`, `twelfth`, `twentieth`, `twenty-first`, `one hundredth`; 0 or less is `domain` |
| `core.percent` | 1 number or text, a fraction; `opts.places` integer ≥ 0 (default 2), `opts.mode` | the fraction times 100, rounded to `places` by `mode`, with `%`: `0.0525` → `5.25%` |
| `core.integer` | 1 number or text | the whole number it denotes, as a number with no scale: `"1,250,000"` → `1250000`; a fraction is `domain` |
| `core.number` | 1 number or text; `opts.percent` bool (default false) | the number it denotes, decimals kept: `"$4,250,000.00"` → `4250000.00`, `"(1,234.50)"` → `-1234.50`; with `percent`, a text must end in `%` and gives the fraction it denotes: `"5.25%"` → `0.0525`, `"5.25"` is `parse`; a number is returned as it is |

## 8. Dates

Dates are calendar dates. Patterns are a closed set; adding one is a kernel
change. Month names are English and matched without regard to case when
parsing.

| Pattern | Form | Parse | Format |
|---|---|---|---|
| `iso` | `2026-12-09` | yes (default) | yes (default) |
| `us` | `12/9/2026`, one or two digits for month and day | yes | yes, no padding |
| `us_padded` | `12/09/2026` | no | yes |
| `long` | `December 9, 2026` | yes | yes |
| `day_month_long` | `9 December 2026` | yes | yes |
| `legal` | `the 9th day of December, 2026` | no | yes |

| Operation | Arguments and options | Result |
|---|---|---|
| `core.parse_date` | 1 text; `opts.pattern` | the date; surrounding ASCII whitespace is ignored; text that does not match, or names a day that does not exist, is `parse` |
| `core.date_format` | 1 date; `opts.pattern` | the text |
| `core.add_days` | a date and a whole number | the date that many days later (earlier when negative) |
| `core.add_months` | a date and a whole number; `opts.end_of_month` `clamp` (default) or `preserve` | the same day of the month that many months later, clamped to the target month's last day when it has fewer days; with `preserve`, a date that is the last day of its month lands on the last day of the target month (`2026-02-28` + 1 → `2026-03-31`) |
| `core.add_business_days` | a date and a whole number; `opts.calendar` list of ISO dates (holidays, default none), `opts.weekend` list of `mon`..`sun` (default `sat`, `sun`) | the date reached by stepping one day at a time, counting only days that are neither weekend nor holiday, for the absolute count, forward or backward; 0 is the date itself whatever day it is; more than 36,500 is `domain` |
| `core.day_count` | two dates; `opts.convention` `actual` (default) or `30/360` | `actual`: the signed number of days from the first to the second; `30/360`: with d1 = min(day1, 30) and d2 = min(day2, 30) when d1 is 30 (else day2), the value 360 × Δyears + 30 × Δmonths + (d2 − d1) |

## 9. Choices

| Operation | Arguments and options | Result |
|---|---|---|
| `core.option` | 1 text; `opts.choices` non-empty list of texts | the text, when it is one of the choices; else `domain` |
| `core.yes_no` | 1 bool; `opts.yes` text (default `Yes`), `opts.no` text (default `No`) | the chosen word |
| `core.present` | 1 text | true when the text is not empty after trimming ASCII whitespace |
| `core.absent` | 1 text | the opposite |

## 10. Named derivations and data

ADR 0016. A library package may name **derivations** and **data**, and an
expression may cite them. Citations are replaced before anything is checked
(**expansion**), so §2 to §9 only ever see ordinary trees.

**Definitions.** A package's `derivations` blob is an object of named
entries, each `{"params": [...], "body": expression}` with distinct,
non-empty parameter names. Its `data` blob is an object of named entries,
each `{"type": "dates", "value": [...]}`, every value an ISO calendar date.
A malformed blob is refused when the package's names are read, as is a set
of derivations that cite each other in a cycle (one citing itself
included). Names are local to their package: `money-in-words` in `core` is
cited as `{"package": "core", "name": "money-in-words"}`.

**Visibility.** An expression of a document type, set type or rule may cite
the names of the package that defines it and of the packages that package
imports, transitively. A named body may cite the names its own package can
see, not those of whoever cites it.

**Expansion.** Depth first, left to right:

| Expression | Becomes |
|---|---|
| `{"use": {"package", "name"}, "args": {param: expression}}` | each argument expanded where it is written, in the order the definition lists its parameters; then the definition's body expanded with each `{"param": p}` replaced by argument `p` |
| `{"param": p}` | the argument bound to `p` by the citation whose body this is |
| an operation | itself, with its arguments expanded and each option written `{"data": {"package", "name"}}` replaced by that datum's list of dates |
| any other leaf | itself |

Errors, found before evaluation like those of §2, each at a JSON pointer:

| Code | When |
|---|---|
| `unknown_name` | a citation names a package the citing package cannot see, or a name that package does not define |
| `args` | a `use` has a key other than `use` and `args`, or its arguments are not exactly the definition's parameters |
| `param` | a `param` outside a named body, naming a parameter its body does not declare, or with another key |
| `too_large` | the expansion would hold more than **10,000 nodes** |
| `syntax` | a `use` or `data` reference that is not exactly a package and a name, or a `data` option with another key |

A `use` is read in this order: its reference (`syntax`, then
`unknown_name`), its keys and arguments (`args`), each argument, the body.
A node is a leaf or an operation of the expanded tree, and the count is
checked as expansion proceeds. An argument's nodes count while it is
expanded; once the body begins they count again only where its parameter is
substituted, once per occurrence, so an argument the body never uses adds
nothing to the result (an error inside it is still an error). Pointers
inside a named body continue from the citation's own pointer, and pointers
after expansion point into the expanded tree. An expression with no citation expands to itself, so
every earlier vector and verdict is unchanged.

Data are cited as option values: every option written as a `data` citation
is replaced by its list of dates, and the operation's own option check then
judges it, so only an option that takes a list of dates
(`core.add_business_days`'s `calendar`) accepts one; anywhere else it is
`option`. A `data` citation in place of an expression is no expression
(`syntax`).

## 11. Vectors

`conformance/vectors/prelude/part1.json` (sections 3 to 6), `part2.json` (sections 7
to 9) and `part3.json` (section 10, each case adding `names`: the citing
`package`, the packages each one may `see`, and each package's
`derivations` and `data`) hold cases with a `name`, an `expression`, an optional `scope` (`quote`
text and `claims` as a map of reference to typed value), and either `result`
(a typed value) or `error` (a code). Error cases may also give `path`, the
JSON pointer the error must name. A kernel passes when checking and
evaluating each expression gives exactly the result or exactly the error.
Every prelude operation appears in at least one case.
