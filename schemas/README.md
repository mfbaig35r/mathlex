# Published schemas

The JSON Schemas (draft 2020-12) for every object Mathlex exchanges or hashes.
They are the interface: a producer in any language emits documents that
validate here, and the kernel accepts nothing else (ADR 0003, ADR 0012).

| File | Object | Version field |
|---|---|---|
| `common.v1.json` | shared definitions: hashes, names, locations, expressions, evidence | (none) |
| `ir.v1.json` | the claim IR, one per document (architecture §3) | `"ir": "1"` |
| `bundle.v1.json` | `bundle.json`, everything one check needs (architecture §2) | `"mathlex_bundle": "1"` |
| `records.v1.json` | sign-off, assumption, attestation, revocation (architecture §9) | `"signoff"`, `"assumption"`, `"attestation"`, `"revocation": "1"` |
| `trust-root.v1.json` | the one record the kernel believes (ADR 0013) | `"trust_root": "1"` |
| `manifest.v1.json` | a library package manifest: identity and imports (M1 minimum; content joins in M3) | `"manifest": "1"` |
| `verdict.v1.json` | the kernel's output for one bundle (architecture §4) | `"verdict": "1"` |

The MCP tools' schemas are published in `mcp/tools.v1.json` (MCP-10): every tool of
the local server (`mathlex-mcp --stdio`) and the remote one (the service's `/mcp`),
with its description and input and output schemas, as the servers derive them. A
test keeps the file equal to what the servers offer; regenerate it with
`uv run mathlex-service tool-schemas > schemas/mcp/tools.v1.json`. It sits in a
folder of its own so the kernel's embedded copies never include it (MCP-12).

The blind review's findings are published in `review/review-findings.v1.json`
(M5, HR-7): what a lawyer found in a draft without seeing any verdict, matched
afterwards to answer keys and verdicts by the quoted text. The kernel never reads
them, so they too sit in a folder of their own. Its `confidence` is the reviewer's,
never a model's.

Schemas are identified by URN (`urn:mathlex:schemas:<name>:<version>`) and
reference each other by URN, so they resolve offline from this directory.

Rules every schema follows:

- `additionalProperties: false` everywhere. An IR cannot carry a check level,
  a prompt, reasoning or a confidence score, under any name (IR-3, IR-6).
- Instances are canonical JSON when hashed (`kernel/spec/canonical-json.md`):
  numbers are safe integers only, so money, percentages and decimals are
  strings, and dates and timestamps are strings.
- A version field names the object and its major version. A kernel lists the
  versions it accepts and refuses others. Changing a schema in a way an
  existing valid instance would fail is a new version.

The kernel carries byte-identical copies at `kernel/src/mathlex_kernel/schemas/` and validates every bundle against them with its own subset validator (`kernel/spec/json-schema-subset.md`); a guard keeps the copies in sync.

The Pydantic models in `platform/src/mathlex/ir/` mirror these schemas. A
test proves they agree in both directions: every field here is a model field
and vice versa, and every fixture validates both ways and round-trips to the
same canonical bytes.
