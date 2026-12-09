# Kernel specification

The kernel's behaviour is specified here in prose and test vectors, not only
in code, so that a second kernel in another language can implement it
(ADR 0002, ADR 0012). A kernel behaviour the specification does not describe
is a bug. The specification changes in the same PR as the code.

| Document | Covers | Vectors |
|---|---|---|
| [canonical-json.md](canonical-json.md) | canonical JSON encoding and content addresses | `vectors/canonical/` |

Vector files are JSON. Each holds a list of named cases. A case gives an
input and either the expected output or the error code the kernel must raise.
Both kernels run every vector in CI.
