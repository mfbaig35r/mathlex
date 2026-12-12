"""Defined terms and cross-references (terms.md)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from mathlex_kernel.core import model, terms
from mathlex_kernel.core.canonical import Json

VECTORS = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "conformance"
        / "vectors"
        / "terms"
        / "cases.json"
    ).read_text("utf-8")
)
CASES: list[dict[str, Any]] = VECTORS["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector(case: dict[str, Any]) -> None:
    document = model.from_json(case["document"])
    spec = terms.Spec.from_json(
        case["spec"]["terms"],
        case["spec"]["references"],
        case["spec"].get("external_references"),
    )
    failures = terms.check(document, spec)
    got = [
        {
            "code": f.code,
            "expected": f.expected,
            "found": f.found,
            "path": None if f.at is None else cast(dict[str, Json], f.at)["path"],
        }
        for f in failures
    ]
    assert got == case["expected"]
    assert all(f.error_class == "rule" for f in failures)


@pytest.mark.parametrize(
    ("terms_blob", "references_blob", "fragment"),
    [
        ([], [], "keyed by term"),
        ({"Agreement": "quoted"}, [], "only a definition anchor"),
        ({"Agreement": {"where": "tag:x"}}, [], "only a definition anchor"),
        ({"Agreement": {"definition": 1}}, [], "must be an anchor name"),
        ({}, "Section", "list of words"),
        ({}, [1], "list of words"),
        ({}, [""], "list of words"),
    ],
)
def test_malformed_specs_are_refused(
    terms_blob: Json, references_blob: Json, fragment: str
) -> None:
    with pytest.raises(ValueError, match=fragment):
        terms.Spec.from_json(terms_blob, references_blob)


@pytest.mark.parametrize("external", ["Section 1", [1], [""]])
def test_malformed_external_references_are_refused(external: Json) -> None:
    with pytest.raises(ValueError, match="external_references"):
        terms.Spec.from_json({}, ["Section"], external)


def test_an_empty_spec_is_the_default() -> None:
    assert terms.Spec.from_json({}, []) == terms.Spec()
