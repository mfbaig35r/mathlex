"""Canonical JSON: the specification's vectors, plus the Python-only edges."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from mathlex_kernel.core import canonical

VECTORS = Path(__file__).resolve().parents[2] / "conformance" / "vectors" / "canonical"
CASES: list[dict[str, Any]] = json.loads((VECTORS / "vectors.json").read_text("utf-8"))[
    "cases"
]
VALID = [c for c in CASES if "canonical" in c]
REJECTED = [c for c in CASES if "error" in c]


def _ids(cases: list[dict[str, Any]]) -> list[str]:
    return [c["name"] for c in cases]


# --------------------------------------------------------------------------
# Vectors
# --------------------------------------------------------------------------


def test_every_case_is_valid_or_rejected_not_both() -> None:
    for case in CASES:
        assert ("canonical" in case) != ("error" in case), case["name"]
        if "canonical" in case:
            assert case["sha256"].startswith("sha256:"), case["name"]


@pytest.mark.parametrize("case", VALID, ids=_ids(VALID))
def test_canonical_text(case: dict[str, Any]) -> None:
    got = canonical.canonicalize(case["input"])
    assert got.decode("utf-8") == case["canonical"]


@pytest.mark.parametrize("case", VALID, ids=_ids(VALID))
def test_content_address(case: dict[str, Any]) -> None:
    assert (
        canonical.content_address(canonical.canonicalize(case["input"]))
        == (case["sha256"])
    )


@pytest.mark.parametrize("case", VALID, ids=_ids(VALID))
def test_canonical_output_is_a_fixed_point(case: dict[str, Any]) -> None:
    once = canonical.canonicalize(case["input"])
    assert canonical.canonicalize(once) == once


@pytest.mark.parametrize("case", REJECTED, ids=_ids(REJECTED))
def test_rejected(case: dict[str, Any]) -> None:
    with pytest.raises(canonical.CanonicalError) as info:
        canonical.canonicalize(case["input"])
    assert info.value.code == case["error"]


# --------------------------------------------------------------------------
# In-memory values (Python-specific, not in the vectors)
# --------------------------------------------------------------------------


def test_address_of_matches_content_address_of_dumps() -> None:
    value = {"b": [1, "two", None], "a": True}
    assert canonical.address_of(value) == canonical.content_address(
        canonical.dumps(value)
    )
    assert canonical.dumps(value) == b'{"a":true,"b":[1,"two",null]}'


def test_tuples_encode_as_arrays() -> None:
    assert canonical.dumps((1, (2, 3))) == b"[1,[2,3]]"


def test_bytes_input_to_loads() -> None:
    assert canonical.loads(b'{"a": 1}') == {"a": 1}


def test_invalid_utf8_input_rejected() -> None:
    with pytest.raises(canonical.CanonicalError) as info:
        canonical.loads(b'"\xff"')
    assert info.value.code == "string"


@pytest.mark.parametrize(
    ("value", "code"),
    [
        (1.5, "type"),
        (Decimal("1.5"), "type"),
        (b"bytes", "type"),
        ({1: "non-string key"}, "type"),
        (2**53, "number"),
        (-(2**53), "number"),
        ("\ud800", "string"),
        ({"\udc00": 1}, "string"),
    ],
    ids=[
        "float",
        "Decimal",
        "bytes",
        "non-string key",
        "integer too large",
        "integer too small",
        "lone surrogate in string",
        "lone surrogate in key",
    ],
)
def test_dumps_rejects(value: object, code: str) -> None:
    with pytest.raises(canonical.CanonicalError) as info:
        canonical.dumps(value)
    assert info.value.code == code


def test_error_message_names_the_code() -> None:
    error = canonical.CanonicalError("number", "1.5 is not an integer")
    assert str(error) == "number: 1.5 is not an integer"
    assert isinstance(error, ValueError)
