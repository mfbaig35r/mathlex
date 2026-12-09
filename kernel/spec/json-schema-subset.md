# The JSON Schema subset

Status: specified 2026-12-09 (M1 PR 1.2). Reference implementation:
`mathlex_kernel.core.schema`.

The kernel validates every JSON object in a bundle against the **published
schemas** in `schemas/`, the same files producers validate against. It does
not contain a second description of the IR or the bundle. To do that with no
third-party code, the kernel implements the subset of JSON Schema 2020-12 the
published schemas use, and refuses any schema that steps outside it. A kernel
that ignored an unknown keyword would accept what the schema rejects.

## 1. Keywords

A schema document may use only these keywords. Anything else is an error when
the schemas are loaded, before any bundle is read.

| Keyword | Applies to | Meaning (as in JSON Schema 2020-12) |
|---|---|---|
| `$schema`, `$id`, `$comment`, `title`, `description` | any | ignored for validation; `$id` identifies the document |
| `$defs` | any | named subschemas |
| `$ref` | any | a reference, local (`#/$defs/x`) or by document `$id` (`urn:…#/$defs/x`); applied together with the other keywords beside it |
| `type` | any | a type name or list of names from §2 |
| `const` | any | the instance equals the constant (§3) |
| `enum` | any | the instance equals one of the options (§3) |
| `pattern` | strings | the regular expression finds a match anywhere (`re.search`); schemas anchor with `^` and `$` |
| `minLength` | strings | length in code points |
| `minimum` | integers | inclusive lower bound |
| `properties`, `required` | objects | named members; required names must be present |
| `additionalProperties` | objects | `false` forbids members not in `properties`; a schema validates each such member |
| `items`, `minItems`, `uniqueItems` | arrays | every element validates; minimum length; no two elements equal (§3) |
| `oneOf` | any | exactly one alternative validates |

Keywords not applicable to the instance's type are vacuous, as in JSON Schema.

## 2. Types

`object`, `array`, `string`, `integer`, `boolean`, `null`. There is no
`number`: canonical JSON has no non-integer numbers. A boolean is never an
integer and an integer is never a boolean.

## 3. Equality

`const`, `enum` and `uniqueItems` compare values by their canonical JSON
(`canonical-json.md`), so `true` differs from `1`, and object member order
does not matter.

## 4. References

A `$ref` is `<document id>#<json pointer>`, where the document id may be
empty (the current document). Pointers use RFC 6901 escaping (`~0`, `~1`).
Every reference in every loaded document must resolve when the documents are
loaded; an unresolvable reference is an error then, never at validation time.

## 5. Problems

Validation returns a list of problems, each a JSON pointer into the instance
and a message. The list is empty when the instance is valid. The kernel turns
each problem into one `core.bundle.schema` failure. Messages are for people;
the pointer is the stable part.

## 6. Embedded copies

The kernel package carries a copy of every file in `schemas/` at
`mathlex_kernel/schemas/`. A repository guard fails if any copy differs from
the published file by a single byte.
