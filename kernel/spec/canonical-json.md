# Canonical JSON and content addresses

Status: specified 2026-12-09 (M0 PR 0.4). Implements ADR 0003.
Reference implementation: `mathlex_kernel.core.canonical`.
Vectors: `conformance/vectors/canonical/vectors.json`.

Every hashed object in Mathlex (IR, bundle, verdict, records, library
manifests) is encoded as canonical JSON, and its **content address** is the
SHA-256 of those bytes. Two kernels must produce identical bytes for identical
values, so this document leaves nothing to the implementation.

## 1. Basis: RFC 8785

Canonical JSON is **RFC 8785 (JSON Canonicalization Scheme, JCS)** with the
departures in §2. Where this document is silent, RFC 8785 applies.

From RFC 8785, restated so nothing is implied:

- **Encoding.** UTF-8, no byte-order mark, no trailing newline.
- **Whitespace.** None. The only separators are `,` between members or
  elements and `:` between a name and its value.
- **Object member order.** Members are sorted by their **names as sequences
  of UTF-16 code units**, compared numerically, shortest-prefix first. This
  is not code-point order: a character above U+FFFF (two code units, the
  first in D800 to DBFF) sorts before any character in E000 to FFFF.
- **Strings.** `"` becomes `\"` and `\` becomes `\\`. The five control
  characters backspace, tab, line feed, form feed and carriage return use
  their short escapes `\b`, `\t`, `\n`, `\f`, `\r`. Every other code point
  below U+0020 is written `\u` followed by four **lowercase** hex digits. No
  other character is escaped: `/`, U+007F and all non-ASCII characters are
  written literally as UTF-8. Strings are not Unicode-normalized; U+00E9 and
  `e` followed by U+0301 are different strings with different addresses.
- **Literals.** `true`, `false`, `null`.
- **Arrays.** Elements in the order given.

## 2. Departures from RFC 8785

1. **Numbers are safe integers only.** A number is accepted only if it is an
   integer with magnitude at most 2^53 − 1 (9007199254740991). It is written
   as its shortest decimal form with no sign for zero, so `-0` becomes `0`.
   Any other number (a fraction, an exponent form, a larger magnitude) is
   rejected with error `number`. Decimals, money, percentages and anything
   else fractional travel as **strings** (`"1250000.00"`), and the derivation
   language gives them meaning. RFC 8785's floating-point serialization is
   therefore never used.
2. **Dates are strings** in ISO 8601 form. Canonical JSON does not interpret
   them; a schema does.

## 3. Strict parsing

The kernel parses JSON text strictly before re-encoding it. The text is
rejected with the error code shown:

| Input | Error |
|---|---|
| not valid UTF-8 | `string` |
| not well-formed JSON, or `NaN`, `Infinity`, `-Infinity` | `syntax` |
| a number that is not a safe integer (§2.1) | `number` |
| an object with the same member name twice | `duplicate_key` |
| a string containing a lone surrogate (such as `"\ud800"`) | `string` |

A value built in memory (not parsed) is rejected with `type` when it is not
null, a boolean, a safe integer, a string, an array or an object with string
names. Booleans are never integers: `true` is `true`, never `1`.

## 4. Content addresses

The content address of bytes is the string `sha256:` followed by the SHA-256
digest of those bytes as 64 lowercase hexadecimal digits. The content address
of a value is the content address of its canonical JSON bytes.

```
address({"a": 1})  =  "sha256:" + hex(sha256(b'{"a":1}'))
```

## 5. Vectors

`conformance/vectors/canonical/vectors.json` holds a list of cases. Each case has a
`name` and an `input`, which is JSON **text** (a string, exactly as a
producer might send it). A valid case gives `canonical`, the expected
canonical text, and `sha256`, its content address. A rejected case gives
`error`, the code from §3. A kernel passes when, for every case, strictly
parsing and re-encoding `input` yields `canonical` and its address equals
`sha256`, or raises exactly `error`.

The vectors cover: key order including the UTF-16 rule, every escape, literal
non-ASCII, no normalization, integers at the safe boundary, `-0`, nesting,
whitespace removal, empty containers, and every error code.
