# 0006. The closed list of normalizations

Status: Accepted (2026-12-09, Fahad Baig)

## Decision

When the kernel compares a quote with its source span, or form text with the
approved form, it may apply only these normalizations, and only where the
library declares them for that claim kind or form:

| Id | Effect |
|---|---|
| `whitespace` | collapse runs of spaces, tabs and non-breaking spaces to one space; trim ends |
| `quotes` | curly single and double quotes ↔ straight |
| `dashes` | non-breaking hyphen, soft hyphen removed, en dash ↔ hyphen only where declared |
| `case_fold` | compare case-insensitively (never applied to form text) |
| `line_breaks` | a manual line break ↔ a space |

Anything else, such as number formats, dates, upper-casing for display or
rounding, is a **derivation** (ADR 0005), so it is visible in the certificate.

## Consequences

- A certificate always lists the normalizations it used. A lawyer can see
  "matched after straightening quotes" rather than a silent fuzzy match.
- Widening the list is a kernel change with its own ADR.
