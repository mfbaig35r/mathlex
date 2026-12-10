# OPC packages

Status: specified 2026-12-09 (M1 PR 1.5; moved out of `readers/docx.md` §1).
Reference implementation: `mathlex_kernel.core.opc`. Exercised by
`conformance/vectors/readers/docx/` and `conformance/vectors/readers/xlsx/`.

Word and Excel files are Open Packaging Conventions packages: a zip of XML
parts joined by relationship files. The docx and xlsx readers share one
implementation of the container, so its limits and refusals are specified,
implemented and audited once. Nothing here knows about documents or sheets.

## 1. The zip

- Not a zip: `not_zip`.
- More than 4,096 entries, more than 256 MiB declared uncompressed in total,
  or any part over 64 MiB declared: `too_large`. Reads stop at the declared
  size, so a lying header cannot expand past it.
- A part that cannot be read (encrypted, unsupported compression):
  `unsupported`.
- A part the package does not have: `missing_part`.

## 2. XML parts

- A part whose bytes contain `<!DOCTYPE` or `<!ENTITY` is refused before
  parsing: `dtd`. Entities are never expanded.
- Malformed XML: `xml`.
- Elements nested deeper than 256: `nesting`.

## 3. Relationships

- The relationships of part `<folder>/<name>` are in
  `<folder>/_rels/<name>.rels`; a part without that file has none.
- A relationship has an id, a type (the last segment of its type URI, such
  as `officeDocument`, `worksheet`, `image`) and a target. Internal targets
  resolve against the part's folder; a leading `/` is from the package root.
- The **main part** is the `officeDocument` relationship of the package
  (`_rels/.rels`). Missing: `missing_part`.
- A reference to a missing relationship id, or to an external target
  (`TargetMode="External"`): `relationship`.
