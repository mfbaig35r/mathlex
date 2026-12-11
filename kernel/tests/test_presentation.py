"""Presentation invariants (presentation.md)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from mathlex_kernel.core import model, presentation
from mathlex_kernel.core.canonical import Json

VECTORS = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "conformance"
        / "vectors"
        / "presentation"
        / "cases.json"
    ).read_text("utf-8")
)
CASES: list[dict[str, Any]] = VECTORS["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector(case: dict[str, Any]) -> None:
    document = model.from_json(case["document"])
    spec = presentation.Spec.from_json(case["spec"])
    failures = presentation.check(document, spec)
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
    assert all(f.error_class == "presentation" for f in failures)


@pytest.mark.parametrize(
    ("data", "fragment"),
    [
        ([], "must be an object"),
        ({"styles": []}, "styles must be an object"),
        ({"styles": {"Title": {"colour": "red"}}}, "may require only"),
        ({"styles": {"Title": "bold"}}, "may require only"),
        ({"styles": {"Title": {"size": 14}}}, "wrong type"),
        ({"styles": {"Title": {"bold": "yes"}}}, "wrong type"),
        ({"text_only": "tag:x"}, "list of anchor names"),
        ({"text_only": [1]}, "list of anchor names"),
        ({"form": "size"}, "form may name only"),
        ({"form": ["colour"]}, "form may name only"),
    ],
)
def test_malformed_specs_are_refused(data: Json, fragment: str) -> None:
    with pytest.raises(ValueError, match=fragment):
        presentation.Spec.from_json(data)


def test_form_names_the_kept_properties() -> None:
    spec = presentation.Spec.from_json({"form": ["size", "font"]})
    assert spec.form == ("size", "font")
    assert presentation.Spec.from_json({}).form == ()


def test_empty_spec_checks_nothing() -> None:
    document = model.from_json(CASES[1]["document"])
    assert presentation.check(document, presentation.Spec()) == []
    assert presentation.Spec.from_json({}) == presentation.Spec()
