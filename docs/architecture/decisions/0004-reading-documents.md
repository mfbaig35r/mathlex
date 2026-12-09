# 0004. Readers and the abstract document model

Status: Accepted (2026-12-09, Fahad Baig)

## Decision

- The core kernel sees only the **abstract document model** (architecture §5):
  parts, blocks, canonical text, runs with presentation properties, anchors,
  numbering, and sheets of raw cells.
- Each format has its own **reader** in `mathlex_kernel.readers`, with a
  written specification in `kernel/spec/readers/<format>.md`, test vectors and
  its own size budget (ADR 0001). Both kernels implement every reader in the
  specification.
- **Safety:** readers refuse DTDs and entity declarations, and enforce limits
  on archive entries, uncompressed size and nesting depth.
- **Readers in the plan:**
  - `docx` (M1). Body, headers, footers, notes, content controls as anchors,
    tables, field results, embedded objects by hash. Styles and numbering are
    added in M3. Refused: tracked changes, comments inside claims, altChunk.
  - `xlsx` (M1). Raw values only: shared and inline strings, numbers,
    booleans. Never cached display text. A **formula cell** is reported as its
    formula text plus its cached value, and the cached value is marked as
    such: it was computed by whatever last saved the file, and it is stale or
    absent when a file was written by a library or edited without
    recalculation. A claim citing a formula cell's cached value stops at
    **Assumed** unless it cites the input cells with a derivation (K-13). The
    workbook's 1900 or 1904 date system is reported so date serials can be
    derived.
  - `text` (M1). UTF-8 plain text and Markdown: paragraphs by blank line,
    headings as anchors.
  - `html` (M6). Block elements, ids as anchors. No scripts and no CSS beyond
    a declared presentation subset.
- **PDFs and scans** are never read by the kernel. An elaborator produces a
  **text layer**, registered as its own source with its method and version.
  Claims citing a text layer stop at **Assumed** unless a sign-off confirms the
  layer for the spans cited (decision D5).
- **Never Word or any renderer.** Page numbers are not claims.
- Tracked changes in human drafts are decided in M5 (decision D5). Until then
  they are refused, not misread.

## Consequences

- Readers are most of the trusted code. That is the main reason for the second
  kernel (ADR 0002): two independent readers per format must agree.
- The docx reader's canonical text is the hardest specification in the
  system. Word writes identical visible text in many XML shapes: split runs,
  `w:noBreakHyphen` and `w:softHyphen` as elements rather than characters,
  `w:sym`, `w:tab`, field results, hyperlinks, note references and
  `w:lastRenderedPageBreak`. `kernel/spec/readers/docx.md` maps every one of
  them to canonical text before the reader is written, and the budget note in
  ADR 0001 applies.
