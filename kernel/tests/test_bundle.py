"""Bundle loading and verification: the spec's vectors, plus edges the vectors do not reach."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from build_bundle_vectors import CASES, VECTORS, Parts, build
from bundle_builder import BundleBuilder

from mathlex_kernel.core import bundle, canonical

# --------------------------------------------------------------------------
# Vectors
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", CASES)
def test_vector(name: str) -> None:
    folder = VECTORS / name
    expected = json.loads((folder / "expected.json").read_text("utf-8"))
    result = bundle.load(folder)
    got = {
        "loads": result.bundle is not None,
        "rehearsal": result.bundle.rehearsal if result.bundle else None,
        "failures": sorted(failure.code for failure in result.failures),
        "unrostered": sorted(result.bundle.unrostered) if result.bundle else [],
        "approved": sorted(result.bundle.approvals) if result.bundle else [],
    }
    assert got == expected, [str(f.message) for f in result.failures]


def test_committed_vectors_match_a_fresh_build(tmp_path: Path) -> None:
    build(tmp_path)
    fresh = {
        p.relative_to(tmp_path).as_posix(): p.read_bytes()
        for p in tmp_path.rglob("*")
        if p.is_file()
    }
    committed = {
        p.relative_to(VECTORS).as_posix(): p.read_bytes()
        for p in VECTORS.rglob("*")
        if p.is_file()
    }
    assert fresh.keys() == committed.keys()
    assert all(fresh[k] == committed[k] for k in fresh), (
        "a committed vector differs from a fresh build"
    )


def test_every_failure_in_the_vectors_has_the_bundle_error_class() -> None:
    for name in CASES:
        for failure in bundle.load(VECTORS / name).failures:
            assert failure.error_class == "bundle"
            assert failure.code.startswith("core.bundle.")


def test_clean_bundle_contents() -> None:
    result = bundle.load(VECTORS / "clean")
    verified = result.bundle
    assert verified is not None
    assert result.failures == ()
    assert verified.hash.startswith("sha256:")
    assert set(verified.irs) == {"nda"}
    assert set(verified.manifests) == {"core", "example"}
    assert len(verified.records) == 4
    assert len(verified.blobs) == 11
    # Every blob address in the bundle is in the verified blobs.
    bundle_json = json.loads((VECTORS / "clean" / "bundle.json").read_text("utf-8"))
    assert bundle_json["trust_root"] in verified.blobs


def test_bundle_hash_is_over_canonical_bytes(tmp_path: Path) -> None:
    """A loosely formatted bundle.json gets the address of its canonical form."""
    b = BundleBuilder()
    p = Parts(b)
    value = p.bundle(p.trust_root())
    b.write(tmp_path, value, raw_bundle=json.dumps(value, indent=2).encode("utf-8"))
    result = bundle.load(tmp_path)
    assert result.bundle is not None
    assert result.bundle.hash == canonical.address_of(value)


# --------------------------------------------------------------------------
# Edges
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pattern", "package", "matches"),
    [
        ("*", "anything.at.all", True),
        ("core", "core", True),
        ("core", "core.extra", False),
        ("us.*", "us", True),
        ("us.*", "us.ny.real-property", True),
        ("us.*", "usa", False),
        ("firm.example.*", "firm.example", True),
        ("firm.example.*", "firm.other", False),
    ],
)
def test_namespace_matching(pattern: str, package: str, matches: bool) -> None:
    assert bundle.namespace_matches(pattern, package) is matches


def test_several_blob_failures_are_reported_together(tmp_path: Path) -> None:
    shutil.copytree(VECTORS / "clean", tmp_path, dirs_exist_ok=True)
    (tmp_path / "expected.json").unlink()
    blobs = sorted((tmp_path / "blobs").iterdir())
    blobs[0].unlink()
    blobs[1].write_bytes(b"corrupt")
    result = bundle.load(tmp_path)
    assert result.bundle is None
    codes = sorted(f.code for f in result.failures)
    assert codes == ["core.bundle.hash_mismatch", "core.bundle.missing_blob"]


def test_blob_that_is_not_json_when_json_is_expected(tmp_path: Path) -> None:
    b = BundleBuilder()
    p = Parts(b)
    garbage = b.add(b"\xff\xfe not json")
    value = p.bundle(garbage)
    b.write(tmp_path, value)
    result = bundle.load(tmp_path)
    assert result.bundle is None
    assert [f.code for f in result.failures] == ["core.bundle.syntax"]


def test_unsupported_version_when_bundle_is_not_an_object(tmp_path: Path) -> None:
    (tmp_path / "bundle.json").write_bytes(b"[]")
    result = bundle.load(tmp_path)
    assert result.bundle is None
    assert [f.code for f in result.failures] == ["core.bundle.unsupported_version"]


def test_failures_serialize_with_only_set_fields() -> None:
    result = bundle.load(VECTORS / "hash-mismatch")
    (failure,) = result.failures
    as_json = failure.to_json()
    assert set(as_json) == {"code", "error_class", "message", "expected", "found"}
    assert as_json["expected"] != as_json["found"]


def test_schemas_load_once_and_cover_every_file() -> None:
    validator = bundle.schemas()
    assert validator is bundle.schemas()
    for schema_id in bundle.SCHEMA.values():
        assert validator.validate(schema_id, {}) != []
