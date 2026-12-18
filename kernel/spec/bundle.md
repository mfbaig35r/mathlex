# Bundles: layout and verification

Status: specified 2026-12-09 (M1 PR 1.2). Implements architecture §2 and §4
step 1, ADR 0003 and ADR 0013. Reference implementation:
`mathlex_kernel.core.bundle`. Vectors: `conformance/vectors/bundle/`.

## 1. Layout

A bundle is a directory:

```
<bundle>/
  bundle.json          the manifest, schema urn:mathlex:schemas:bundle:1
  blobs/<hex>          one file per blob, named by the 64 hex digits of its address
```

Blob file names carry no `sha256:` prefix, because `:` is not a legal file
name character everywhere. A blob's address is the content address of its
bytes exactly as stored (`canonical-json.md` §4).

**JSON blobs** (IRs, records, the trust root, manifests, type schemas, form
specs, policies) must be stored as
**canonical JSON bytes**. The kernel checks this: a JSON blob whose bytes
differ from the canonical encoding of what they parse to is rejected, so one
value has one address.

`bundle.json` itself need not be canonical. Its address, reported in the
verdict, is the content address of its **canonical** encoding.

## 2. Verification

Verification runs in this order and stops at the first stage that produces a
fatal failure. Every failure has `error_class` `bundle` and a code below.
Nothing raises.

1. **bundle.json exists** and parses as strict JSON (`canonical-json.md` §3).
2. **Version.** `mathlex_bundle` is a version this kernel supports (`"1"`).
3. **Schema.** `bundle.json` validates against the bundle schema.
4. **Blobs.** Every address `bundle.json` names (document files and IRs,
   library manifests, sources, every record, the trust root) has a blob
   whose bytes hash to that address. All missing or mismatched blobs are
   reported together.
5. **JSON blobs** parse strictly, are canonical, and validate against their
   schema: IRs against `ir`, manifests against `manifest`, records against
   `records`, the trust root against `trust-root`. All problems are reported
   together.
6. **Roster.** A record the bundle lists that is not in the trust root's
   `records` is reported as `unrostered_record` and **ignored**: it takes no
   part in anything that follows. This is not fatal (ADR 0013).
7. **References.** In every IR, every `evidence.source` names a hash in
   `bundle.sources`, and every `evidence.signoff`, `.assumption` or
   `.attestation` names a record the bundle carries **of that kind**. A
   reference to an unrostered record is not a failure here; the claim will
   stay Open later.
8. **Library closure.** No package is listed twice. Each listed package's
   manifest says the same package and version. Every import of every
   manifest is listed in `bundle.library` at that exact version and manifest
   address.
9. **Approvals.** For each listed package, the kernel looks for a rostered
   sign-off whose `covers` is `kind: package` with the same package, version
   and manifest, that is in force (§3), by a person and role the trust root's
   approver roster allows for that package (§4), narrowed by the manifest's
   `owners` when present. Packages with no such sign-off are **unapproved**.
   This is not a failure: what depends on an unapproved package is capped at
   Assumed (architecture §4 step 1).

A document entry may name a **view** of a draft with tracked changes (D5,
`docx.md` §8): `accepted` (the default) or `original`. The same file may be
listed twice, once per view, as two documents with their own ids, IRs and
records. The kernel reads the entry with the reader registered for
`<media type>#<view>`.

A source may be a **text layer** (ADR 0004, D5): text an elaborator made of a
PDF or a scan, which the kernel never reads. Its entry carries `layer`: the
original's hash (`of`) and the `method` that made it (engine, version,
settings). The kernel reads the layer like any source of its media type, and
claims citing it are capped at Assumed unless a sign-off confirms the layer at
their locators (`verdict.md` §3).

A trust root's `authority` cites, by address, the authority's published
**statement** of what it warrants (`authority-statement.v1.json`, ADR 0015).
The kernel carries it into the verdict and checks nothing about its content.
**A root whose authority cites no statement is a rehearsal** whatever its
kind: the verdict's `rehearsal` is true and it can never make a real final,
as ADR 0015 says a host should treat it ("a rehearsal in all but name"). This
is how the statement is required for every kind but `rehearsal` at M4's
close; the schema keeps it optional, so no v1 instance becomes invalid.

A manifest may also say where and when its rules apply: `jurisdiction`
(ISO 3166 codes), `effective_from` and `effective_to` (LIB-4, M3 PR 3.6).
They are validated with the manifest and signed with it by every approval,
and the kernel reads nothing else from them: it checks a document against the
package versions its bundle lists, and choosing those versions is the
producer's and the library's work.

The result is either a verified bundle (bundle, blobs, IRs by document id,
rostered records, unrostered addresses, manifests by package, trust root,
approved packages) with any non-fatal failures, or no bundle and the fatal
failures.

## 3. In force

A sign-off is in force on `bundle.as_of` when no rostered revocation names
its address and either it has no `valid_until` or `valid_until` is not
before `as_of`. Dates compare as ISO 8601 strings. Binding checks against
the hashes a sign-off carries belong to the records stage (M1 PR 1.11).

## 4. Namespaces

An approver roster entry names a namespace:

| Pattern | Matches |
|---|---|
| `*` | every package |
| `a.b.*` | `a.b` and every package under it (`a.b.c`, `a.b.c.d`) |
| `a.b` | exactly `a.b` |

An approver matches when the namespace matches and both `by` and `role`
equal the sign-off's.

## 5. Failure codes

| Code | Fatal | When |
|---|---|---|
| `core.bundle.missing_bundle` | yes | no `bundle.json` |
| `core.bundle.syntax` | yes | `bundle.json` or a JSON blob is not strict JSON |
| `core.bundle.unsupported_version` | yes | `mathlex_bundle` is not a supported version |
| `core.bundle.schema` | yes | `bundle.json` or a JSON blob fails its schema (one per problem) |
| `core.bundle.missing_blob` | yes | a named address has no blob |
| `core.bundle.hash_mismatch` | yes | a blob's bytes hash to a different address |
| `core.bundle.not_canonical` | yes | a JSON blob's bytes are not canonical |
| `core.bundle.unrostered_record` | no | a listed record is not on the roster; it is ignored |
| `core.bundle.reference` | yes | a claim cites a source or record the bundle does not carry as such |
| `core.bundle.library_closure` | yes | a package is listed twice, or an import is not listed exactly |
| `core.bundle.manifest_mismatch` | yes | a manifest names a different package or version than the bundle |

## 6. Vectors

`conformance/vectors/bundle/<case>/` is a bundle directory plus `expected.json`:

```json
{ "loads": true, "rehearsal": false, "failures": ["core.bundle.unrostered_record"],
  "unrostered": ["sha256:…"], "approved": ["core", "example"] }
```

`failures` is the sorted list of codes, with repeats. When `loads` is false,
`rehearsal` is null and `unrostered` and `approved` are empty. A kernel passes
when loading every case gives exactly these values. The vectors are generated
by `kernel/tests/build_bundle_vectors.py`, and a test fails if the committed
files differ from a fresh build.
