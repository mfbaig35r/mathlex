# Corpus provenance

Every file under `corpus/` is listed here as **public** (a published form or
filing, with its source) or **synthetic** (invented for Mathlex, with the
builder that made it). A file that is not listed fails CI (`provenance` guard
in `kernel/tests/guards/`). No client document, name or value ever enters the
corpus (charter principle 9).

The first column is the path from the repository root. Keep the table sorted.

| Path | Kind | Source |
|---|---|---|
| `corpus/library/core/1.0.0/README.md` | synthetic | Draft `core` package note (M1 PR 1.13). |
| `corpus/library/core/1.0.0/package.json` | synthetic | Draft `core` package manifest source, hashed by `mathlex.bundles.load_library`. |
| `corpus/library/example/0.1.0/package.json` | synthetic | Demonstration package `example` 0.1.0: the plain-text mutual NDA type. |
| `corpus/library/example/0.1.0/policy.json` | synthetic | Who may sign what in `example` (records policy). |
| `corpus/library/example/0.1.0/types/nda/definition.json` | synthetic | `example.nda`: claims, obligations and three playbook rules. |
| `corpus/public/freddie-mac/loan_agreement_sbl.docx` | public | Freddie Mac Multifamily, `https://mf.freddiemac.com/docs/loan_agreement_sbl.docx`, downloaded 2026-12-09; sha256 `2c8b0937a35985e26897f0aa188a35ef2c7b08268dc3880683a532c10b036b60`. The published SBL Loan Agreement form, used as a real Word document for the docx reader. |
| `corpus/synthetic/nda/case.json` | synthetic | The NDA case: documents, sources and records to build into a bundle (`mathlex corpus run`). |
| `corpus/synthetic/nda/expected_verdict.json` | synthetic | The exact verdict the kernel emits for the NDA case; written by `mathlex corpus run --update`. |
| `corpus/synthetic/nda/ir.json` | synthetic | The NDA's claim IR, located by path and span (ADR 0009). |
| `corpus/synthetic/nda/nda.txt` | synthetic | Invented mutual NDA between two fictional companies. |
| `corpus/synthetic/nda/records.json` | synthetic | Records for the NDA case by name: a title sign-off, a source-currency assumption, one attestation. Files are named by `@file:` placeholders. |
| `corpus/synthetic/nda/term_sheet.txt` | synthetic | Invented term sheet the NDA's values are checked against. |
