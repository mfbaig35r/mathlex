# Kernel specification

The kernel's behaviour is specified here in prose and test vectors, not only
in code, so that a second kernel in another language can implement it
(ADR 0002, ADR 0012). A kernel behaviour the specification does not describe
is a bug. The specification changes in the same PR as the code.

| Document | Covers | Vectors |
|---|---|---|
| [canonical-json.md](canonical-json.md) | canonical JSON encoding and content addresses | `conformance/vectors/canonical/` |
| [json-schema-subset.md](json-schema-subset.md) | the JSON Schema subset the kernel validates with | (exercised by `conformance/vectors/bundle/`) |
| [bundle.md](bundle.md) | bundle layout and verification: blobs, roster, references, library closure, approvals | `conformance/vectors/bundle/` |
| [model.md](model.md) | the abstract document model: parts, blocks, canonical text, runs, anchors, paths, sheets, JSON form | `conformance/vectors/model/` |
| [prelude.md](prelude.md) | the derivation language: values, types, every prelude operation and its errors | `conformance/vectors/prelude/` |
| [claims.md](claims.md) | claim checks: location and shown text, normalizations, evidence by type, dependencies and cycles | `conformance/vectors/claims/` |
| [forms.md](forms.md) | the form-text check: holes, allowances, linearization, deviations | `conformance/vectors/forms/` |
| [schema-rules.md](schema-rules.md) | document-type schema: required claims, kinds, repeats; rules as boolean derivations over a document or a set | `conformance/vectors/rules/` |
| [records.md](records.md) | sign-offs, assumptions, attestations: in force, binding, policy, quotes, coverage, source currency | `conformance/vectors/records/` |
| [verdict.md](verdict.md) | levels, status, goals, certificates and the verdict; reading by media type; the library in the bundle | `conformance/vectors/verdict/` |
| [presentation.md](presentation.md) | presentation invariants: run properties per paragraph style, text-only places | `conformance/vectors/presentation/` |
| [opc.md](opc.md) | the shared zip-and-XML container of docx and xlsx: limits, DTD refusal, relationships | (exercised by both readers' vectors) |
| [readers/text.md](readers/text.md) | the text reader: UTF-8 plain text and Markdown | `conformance/vectors/readers/text/` |
| [readers/html.md](readers/html.md) | the html reader: visible text in blocks, tables, `id`s as anchors | `conformance/vectors/readers/html/` |
| [readers/docx.md](readers/docx.md) | the docx reader: parts, blocks, controls as anchors, fields, pictures, text boxes, refusals | `conformance/vectors/readers/docx/` |
| [readers/xlsx.md](readers/xlsx.md) | the xlsx reader: raw cells, formulas and cached values, shared strings, defined names | `conformance/vectors/readers/xlsx/` |

The vectors live in [`conformance/`](../../conformance/README.md), the
standard's conformance suite, with a README for a second kernel's author and
a runner for the end-to-end vectors. Vector files are JSON. Each holds a list
of named cases. A case gives an input and either the expected output or the
error code the kernel must raise. Both kernels run every vector in CI.
