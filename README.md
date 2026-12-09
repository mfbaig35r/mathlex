# Mathlex

A universal kernel for checking legal documents against their evidence, on
the model of the Lean theorem prover and its Mathlib library.

Untrusted machinery proposes: drafting systems, people, tactics and models. A
small deterministic kernel disposes. It checks every claim in a document, and
the agreed form text around them, against the sources, a shared versioned
library and recorded human sign-offs. Then it says what is matched, what rests
on whose sign-off, and what is still open.

The kernel knows no law, no file format and no producer. Practice knowledge
lives in library packages, formats in small readers, and producers emit a
published claim IR.

**Status:** planning. Start with the [charter](docs/CHARTER.md), the
[requirements](docs/REQUIREMENTS.md), the
[architecture](docs/architecture/ARCHITECTURE.md) and the
[roadmap](docs/ROADMAP.md).
