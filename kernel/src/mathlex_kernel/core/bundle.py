"""Loading and verifying a bundle (architecture section 4, step 1; ``kernel/spec/bundle.md``).

This module is the kernel's only I/O. It reads ``bundle.json``, the blobs it
names, and the published schemas embedded in the package. Everything
downstream receives bytes and parsed JSON from a :class:`Verified` bundle and
never touches a file. Every rejection is a :class:`Failure`; no exception
escapes :func:`load`.
"""

from __future__ import annotations

import functools
from collections.abc import Iterable
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import cast

from mathlex_kernel.core import canonical
from mathlex_kernel.core.canonical import CanonicalError, Json
from mathlex_kernel.core.failures import Failure
from mathlex_kernel.core.schema import Validator

PREFIX = "sha256:"
SUPPORTED_BUNDLE_VERSIONS = frozenset({"1"})

SCHEMA_FILES = (
    "common.v1.json",
    "ir.v1.json",
    "bundle.v1.json",
    "records.v1.json",
    "trust-root.v1.json",
    "manifest.v1.json",
    "verdict.v1.json",
)
SCHEMA = {
    "bundle": "urn:mathlex:schemas:bundle:1",
    "ir": "urn:mathlex:schemas:ir:1",
    "records": "urn:mathlex:schemas:records:1",
    "trust_root": "urn:mathlex:schemas:trust-root:1",
    "manifest": "urn:mathlex:schemas:manifest:1",
}

RECORD_LISTS = ("signoffs", "assumptions", "attestations", "revocations")
RECORD_KINDS = ("signoff", "assumption", "attestation", "revocation")
#: Failure codes that report something and let loading continue.
NON_FATAL = frozenset({"core.bundle.unrostered_record"})

Obj = dict[str, Json]


@dataclass(frozen=True)
class Verified:
    """A bundle that passed verification: all the rest of the kernel ever sees."""

    hash: str
    bundle: Obj
    blobs: dict[str, bytes]
    irs: dict[str, Obj]
    records: dict[str, Obj]
    unrostered: tuple[str, ...]
    manifests: dict[str, Obj]
    trust_root: Obj
    approvals: dict[str, str]

    @property
    def rehearsal(self) -> bool:
        """A rehearsal root, or one whose authority has published no statement of what
        it warrants: a rehearsal in all but name (ADR 0015, bundle.md §2)."""
        authority = cast(Obj, self.trust_root["authority"])
        return authority["kind"] == "rehearsal" or "statement" not in authority


@dataclass(frozen=True)
class LoadResult:
    bundle: Verified | None
    failures: tuple[Failure, ...]


@functools.cache
def schemas() -> Validator:
    """The published schemas, as embedded in this kernel."""
    folder = resources.files("mathlex_kernel") / "schemas"
    return Validator(
        canonical.loads(folder.joinpath(name).read_bytes()) for name in SCHEMA_FILES
    )


def namespace_matches(pattern: str, package: str) -> bool:
    """``*`` matches everything; ``a.b.*`` matches ``a.b`` and anything under it; else exact."""
    if pattern == "*":
        return True
    if pattern.endswith(".*"):
        base = pattern[:-2]
        return package == base or package.startswith(base + ".")
    return package == pattern


def load(root: Path) -> LoadResult:
    """Read and verify the bundle at ``root``. Never raises."""
    bundle_path = root / "bundle.json"
    if not bundle_path.is_file():
        return LoadResult(None, (_fail("missing_bundle", "bundle.json is missing"),))
    raw = bundle_path.read_bytes()
    try:
        parsed = canonical.loads(raw)
    except CanonicalError as error:
        return LoadResult(None, (_fail("syntax", f"bundle.json: {error}"),))
    version = parsed.get("mathlex_bundle") if isinstance(parsed, dict) else None
    if version not in SUPPORTED_BUNDLE_VERSIONS:
        return LoadResult(
            None,
            (
                _fail(
                    "unsupported_version",
                    f"bundle.json version {version!r} is not supported",
                    found=str(version),
                    expected=", ".join(sorted(SUPPORTED_BUNDLE_VERSIONS)),
                ),
            ),
        )
    problems = schemas().validate(SCHEMA["bundle"], parsed)
    if problems:
        return LoadResult(
            None,
            tuple(_fail("schema", f"bundle.json {problem}") for problem in problems),
        )
    bundle = cast(Obj, parsed)

    roles = _referenced(bundle)
    blobs, failures = _read_blobs(root, roles)
    if failures:
        return LoadResult(None, tuple(failures))

    trust_root = _parse(
        blobs, cast(str, bundle["trust_root"]), "trust_root", "trust root", failures
    )
    irs: dict[str, Obj] = {}
    for document in cast(list[Obj], bundle["documents"]):
        ir = _parse(
            blobs,
            cast(str, document["ir"]),
            "ir",
            f"IR of document {document['id']!r}",
            failures,
        )
        if ir is not None:
            irs[cast(str, document["id"])] = ir
    manifests: dict[str, Obj] = {}
    for entry in cast(list[Obj], bundle["library"]):
        name = f"manifest of {entry['package']}@{entry['version']}"
        manifest = _parse(
            blobs, cast(str, entry["manifest"]), "manifest", name, failures
        )
        if manifest is not None:
            manifests[cast(str, entry["package"])] = manifest
    library_blobs, failures_library = _read_blobs(root, _library_roles(manifests))
    blobs.update(library_blobs)
    failures.extend(failures_library)
    all_records: dict[str, Obj] = {}
    for address in _record_addresses(bundle):
        record = _parse(blobs, address, "records", roles[address], failures)
        if record is not None:
            all_records[address] = record
    if failures or trust_root is None:
        return LoadResult(None, tuple(failures))

    roster = set(cast(list[str], trust_root["records"]))
    unrostered = tuple(a for a in _record_addresses(bundle) if a not in roster)
    failures.extend(
        _fail(
            "unrostered_record",
            f"{roles[address]} {address} is not on the trust root's roster; it is ignored",
            found=address,
        )
        for address in unrostered
    )
    records = {a: r for a, r in all_records.items() if a in roster}

    sources = {
        cast(str, source["hash"]) for source in cast(list[Obj], bundle["sources"])
    }
    kinds = {address: _record_kind(record) for address, record in all_records.items()}
    for document_id, ir in irs.items():
        failures.extend(_check_references(document_id, ir, sources, kinds))
    failures.extend(_check_closure(cast(list[Obj], bundle["library"]), manifests))
    if any(failure.code not in NON_FATAL for failure in failures):
        return LoadResult(None, tuple(failures))

    verified = Verified(
        hash=canonical.address_of(bundle),
        bundle=bundle,
        blobs=blobs,
        irs=irs,
        records=records,
        unrostered=unrostered,
        manifests=manifests,
        trust_root=trust_root,
        approvals=_approved(bundle, records, manifests, trust_root),
    )
    return LoadResult(verified, tuple(failures))


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------


def _fail(
    code: str,
    message: str,
    *,
    claim: str | None = None,
    expected: str | None = None,
    found: str | None = None,
) -> Failure:
    return Failure(
        code=f"core.bundle.{code}",
        error_class="bundle",
        message=message,
        claim=claim,
        expected=expected,
        found=found,
    )


def _record_addresses(bundle: Obj) -> list[str]:
    out: list[str] = []
    for key in RECORD_LISTS:
        out.extend(cast(list[str], bundle.get(key, [])))
    return out


def _referenced(bundle: Obj) -> dict[str, str]:
    """Every blob the bundle names, with the role it plays, in bundle order."""
    roles: dict[str, str] = {}
    for document in cast(list[Obj], bundle["documents"]):
        roles.setdefault(
            cast(str, document["file"]), f"file of document {document['id']!r}"
        )
        roles.setdefault(
            cast(str, document["ir"]), f"IR of document {document['id']!r}"
        )
    for entry in cast(list[Obj], bundle["library"]):
        roles.setdefault(
            cast(str, entry["manifest"]),
            f"manifest of {entry['package']}@{entry['version']}",
        )
    for source in cast(list[Obj], bundle["sources"]):
        roles.setdefault(
            cast(str, source["hash"]), f"source of class {source['class']!r}"
        )
    for key in RECORD_LISTS:
        for address in cast(list[str], bundle.get(key, [])):
            roles.setdefault(address, f"{key[:-1]} record")
    roles.setdefault(cast(str, bundle["trust_root"]), "trust root")
    return roles


def _library_roles(manifests: dict[str, Obj]) -> dict[str, str]:
    """The type, set, form, policy, derivations, data and kinds blobs the manifests
    name."""
    roles: dict[str, str] = {}
    for package, manifest in manifests.items():
        for entry in cast(list[Obj], manifest.get("types", [])):
            for key in ("definition", "form", "form_spec"):
                if key in entry:
                    roles.setdefault(
                        cast(str, entry[key]), f"{key} of type {entry['name']}"
                    )
        for entry in cast(list[Obj], manifest.get("sets", [])):
            roles.setdefault(
                cast(str, entry["definition"]), f"definition of set {entry['name']}"
            )
        for key in ("policy", "derivations", "data", "kinds"):
            if key in manifest:
                roles.setdefault(cast(str, manifest[key]), f"{key} of {package}")
    return roles


def _read_blobs(
    root: Path, roles: dict[str, str]
) -> tuple[dict[str, bytes], list[Failure]]:
    blobs: dict[str, bytes] = {}
    failures: list[Failure] = []
    for address, role in roles.items():
        path = root / "blobs" / address[len(PREFIX) :]
        if not path.is_file():
            failures.append(
                _fail("missing_blob", f"{role} {address} has no blob", found=address)
            )
            continue
        data = path.read_bytes()
        actual = canonical.content_address(data)
        if actual != address:
            failures.append(
                _fail(
                    "hash_mismatch",
                    f"{role} {address} hashes to {actual}",
                    expected=address,
                    found=actual,
                )
            )
            continue
        blobs[address] = data
    return blobs, failures


def _parse(
    blobs: dict[str, bytes],
    address: str,
    schema: str,
    role: str,
    failures: list[Failure],
) -> Obj | None:
    """A JSON blob: canonical bytes that validate against the named schema."""
    data = blobs[address]
    try:
        value = canonical.loads(data)
    except CanonicalError as error:
        failures.append(_fail("syntax", f"{role} {address}: {error}"))
        return None
    if canonical.dumps(value) != data:
        failures.append(
            _fail("not_canonical", f"{role} {address} is not canonical JSON")
        )
        return None
    problems = schemas().validate(SCHEMA[schema], value)
    if problems:
        failures.extend(
            _fail("schema", f"{role} {address} {problem}") for problem in problems
        )
        return None
    return cast(Obj, value)


def _record_kind(record: Obj) -> str:
    return next(kind for kind in RECORD_KINDS if kind in record)


def _check_references(
    document_id: str, ir: Obj, sources: set[str], kinds: dict[str, str]
) -> Iterable[Failure]:
    """Every source and record a claim cites is in the bundle, and of the right kind."""
    for claim in cast(list[Obj], ir["claims"]):
        claim_id = cast(str, claim["id"])
        evidence = cast(Obj, claim["evidence"])
        source = evidence.get("source")
        if source is not None and source not in sources:
            yield _fail(
                "reference",
                f"claim {claim_id!r} of document {document_id!r} cites source {source}, "
                "which the bundle does not list",
                claim=claim_id,
                found=cast(str, source),
            )
        for kind in ("signoff", "assumption", "attestation"):
            address = evidence.get(kind)
            if address is None:
                continue
            if kinds.get(cast(str, address)) != kind:
                yield _fail(
                    "reference",
                    f"claim {claim_id!r} of document {document_id!r} cites {address} as a "
                    f"{kind}, which the bundle does not carry as one",
                    claim=claim_id,
                    found=cast(str, address),
                )


def _check_closure(library: list[Obj], manifests: dict[str, Obj]) -> Iterable[Failure]:
    """Each manifest is the package the bundle says, and every import is listed exactly."""
    listed: dict[tuple[str, str], str] = {}
    seen: set[str] = set()
    for entry in library:
        package, version = cast(str, entry["package"]), cast(str, entry["version"])
        if package in seen:
            yield _fail(
                "library_closure", f"package {package!r} is listed more than once"
            )
        seen.add(package)
        listed[(package, version)] = cast(str, entry["manifest"])
    for entry in library:
        package, version = cast(str, entry["package"]), cast(str, entry["version"])
        manifest = manifests[package]
        if (manifest["package"], manifest["version"]) != (package, version):
            yield _fail(
                "manifest_mismatch",
                f"the bundle lists {package}@{version} but its manifest says "
                f"{manifest['package']}@{manifest['version']}",
                expected=f"{package}@{version}",
                found=f"{manifest['package']}@{manifest['version']}",
            )
        for imported in cast(list[Obj], manifest["imports"]):
            key = (cast(str, imported["package"]), cast(str, imported["version"]))
            if listed.get(key) != imported["manifest"]:
                yield _fail(
                    "library_closure",
                    f"{package}@{version} imports {key[0]}@{key[1]} with manifest "
                    f"{imported['manifest']}, which the bundle does not list",
                    expected=cast(str, imported["manifest"]),
                    found=listed.get(key),
                )


def _approved(
    bundle: Obj, records: dict[str, Obj], manifests: dict[str, Obj], trust_root: Obj
) -> dict[str, str]:
    """Each package with an in-force approval by someone the trust root allows, and that sign-off."""
    as_of = cast(str, bundle["as_of"])
    revoked = {
        cast(str, record["revokes"])
        for record in records.values()
        if "revocation" in record
    }
    approvers = cast(list[Obj], trust_root["approvers"])
    approved: dict[str, str] = {}
    for entry in cast(list[Obj], bundle["library"]):
        package = cast(str, entry["package"])
        target = (package, entry["version"], entry["manifest"])
        owners = manifests[package].get("owners")
        for address, record in records.items():
            if "signoff" not in record or address in revoked:
                continue
            covers = cast(Obj, record["covers"])
            if covers["kind"] != "package":
                continue
            if (covers["package"], covers["version"], covers["manifest"]) != target:
                continue
            valid_until = record.get("valid_until")
            if valid_until is not None and cast(str, valid_until) < as_of:
                continue
            if _allowed(approvers, package, record, cast(list[Obj] | None, owners)):
                approved[package] = address
                break
    return approved


def _allowed(
    approvers: list[Obj], package: str, record: Obj, owners: list[Obj] | None
) -> bool:
    by, role = record["by"], record["role"]
    if owners is not None and not any(
        o["by"] == by and o["role"] == role for o in owners
    ):
        return False
    return any(
        namespace_matches(cast(str, a["namespace"]), package)
        and a["by"] == by
        and a["role"] == role
        for a in approvers
    )
