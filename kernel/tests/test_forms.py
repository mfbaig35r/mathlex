"""The form-text check (forms.md): vectors in the model's JSON form, plus spec parsing edges."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mathlex_kernel.core import forms, model
from mathlex_kernel.core.canonical import Json

VECTORS = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "conformance"
        / "vectors"
        / "forms"
        / "cases.json"
    ).read_text("utf-8")
)
SHARED = VECTORS["shared"]
CASES: list[dict[str, Any]] = VECTORS["cases"]


def _resolve(value: Any) -> Any:
    return SHARED[value] if isinstance(value, str) else value


def _failures(case: dict[str, Any]) -> list[Any]:
    document = model.from_json(_resolve(case["document"]))
    form = model.from_json(_resolve(case["form"]))
    spec = forms.FormSpec.from_json(_resolve(case["spec"]))
    return forms.check_form(
        document, form, spec, case["locations"], case["values"], case.get("keep", [])
    )


def _run(case: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for f in _failures(case):
        at = f.at
        out.append(
            {
                "code": f.code,
                "expected": f.expected,
                "found": f.found,
                "path": at["path"] if isinstance(at, dict) else None,
            }
        )
    return out


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector(case: dict[str, Any]) -> None:
    assert _run(case) == case["expected"]


def test_all_form_failures_are_form_text_class() -> None:
    # The kept looks are the one presentation finding the form check makes (forms.md §3).
    for case in CASES:
        for failure in _failures(case):
            if failure.code == "core.presentation.form":
                assert failure.error_class == "presentation"
                continue
            assert failure.error_class == "form_text"
            assert failure.code.startswith("core.form.")


@pytest.mark.parametrize(
    ("data", "fragment"),
    [
        ([], "form spec must be an object"),
        ({"holes": []}, "holes must be an object"),
        ({"draft_marking": {}}, "draft_marking must be a list"),
        ({"draft_marking": [1]}, "marking must be an object"),
        ({"normalize": ["shout"]}, "unknown normalization"),
        ({"optional_sections": 1}, "optional_sections must be an object"),
        ({"repeated_rows": "x"}, "repeated_rows must be a list"),
    ],
)
def test_malformed_specs_are_refused(data: Any, fragment: str) -> None:
    with pytest.raises(ValueError, match=fragment):
        forms.FormSpec.from_json(data)


def test_empty_spec_compares_whole_documents() -> None:
    spec = forms.FormSpec.from_json({})
    assert spec == forms.FormSpec()
    document = model.from_json(_resolve("FORM"))
    assert forms.check_form(document, document, spec, {}, {}) == []


def test_repeated_rows_need_tables_on_both_sides() -> None:
    form = model.from_json(_resolve("FORM"))
    document = model.Document(
        "t", (model.Part("body", (model.Paragraph("x", (model.Run("x"),)),)),)
    )
    spec = forms.FormSpec(repeated_rows=frozenset({"tag:unit_row"}))
    failures = forms.check_form(document, form, spec, {}, {})
    assert "core.form.deviation" in [f.code for f in failures]


def test_marking_restricted_to_a_part() -> None:
    marking = forms.FormSpec(draft_marking=(forms.Marking("DRAFT", "header:1"),))
    body_draft = model.Document(
        "t", (model.Part("body", (model.Paragraph("DRAFT", (model.Run("DRAFT"),)),)),)
    )
    empty = model.Document("t", (model.Part("body", ()),))
    found = forms.check_form(body_draft, empty, marking, {}, {})
    assert [f.code for f in found] == ["core.form.deviation"]
    anywhere = forms.FormSpec(draft_marking=(forms.Marking("DRAFT"),))
    assert forms.check_form(body_draft, empty, anywhere, {}, {}) == []


def test_extra_part_holding_only_markings_is_allowed() -> None:
    spec = forms.FormSpec(draft_marking=(forms.Marking("DRAFT"),))
    document = model.Document(
        "t",
        (
            model.Part("body", ()),
            model.Part("header:1", (model.Paragraph("DRAFT", (model.Run("DRAFT"),)),)),
        ),
    )
    form = model.Document("t", (model.Part("body", ()),))
    assert forms.check_form(document, form, spec, {}, {}) == []


def test_repeated_row_anchor_outside_a_table_is_ignored() -> None:
    """A repeat anchor on a paragraph marks no instances; the span is still a hole."""
    form = model.from_json(_resolve("FORM"))
    spec = forms.FormSpec(
        holes={"tag:party_a": "party_a"}, repeated_rows=frozenset({"tag:party_a"})
    )
    locations: dict[str, dict[str, Json]] = {"party_a": {"anchor": "tag:party_a"}}
    assert forms.check_form(form, form, spec, locations, {}) == []


def test_a_hole_whose_claim_is_unlocated_is_reported() -> None:
    """A governing flag may be unlocated; a hole's claim may not."""
    case = next(c for c in CASES if c["name"] == "anchored document walks hole to hole")
    document = model.from_json(_resolve(case["document"]))
    form = model.from_json(_resolve(case["form"]))
    spec = forms.FormSpec.from_json(_resolve(case["spec"]))
    locations = {**case["locations"], "party_a": None}
    failures = forms.check_form(document, form, spec, locations, case["values"])
    assert any(
        f.code == "core.form.hole" and "no located claim 'party_a'" in f.message
        for f in failures
    )
