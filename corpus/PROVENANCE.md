# Corpus provenance

Every file under `corpus/` is listed here as **public** (a published form or
filing, with its source) or **synthetic** (invented for Mathlex, with the
builder that made it). A file that is not listed fails CI (`provenance` guard
in `kernel/tests/guards/`). No client document, name or value ever enters the
corpus (charter principle 9).

The first column is the path from the repository root. Keep the table sorted.

| Path | Kind | Source |
|---|---|---|
| `corpus/public/freddie-mac/loan_agreement_sbl.docx` | public | Freddie Mac Multifamily, `https://mf.freddiemac.com/docs/loan_agreement_sbl.docx`, downloaded 2026-12-09; sha256 `2c8b0937a35985e26897f0aa188a35ef2c7b08268dc3880683a532c10b036b60`. The published SBL Loan Agreement form, used as a real Word document for the docx reader. |
