"""Document-type schema, obligations and rules (schema-rules.md)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mathlex_kernel.core import claims, rules
from mathlex_kernel.core.canonical import Json

VECTORS = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "conformance"
        / "vectors"
        / "rules"
        / "cases.json"
    ).read_text("utf-8")
)
CASES: list[dict[str, Any]] = VECTORS["cases"]


def _run(case: dict[str, Any]) -> list[dict[str, Any]]:
    ir: dict[str, Json] = {"claims": case["claims"]}
    irs: dict[str, dict[str, Json]] = {"doc": ir}
    for name, others in case.get("others", {}).items():
        irs[name] = {"claims": others}
    schema = rules.TypeSchema.from_json(case["schema"])
    failures = rules.check_schema(ir, schema) + rules.check_rules(
        schema.rules, claims.scope_values(irs, "doc", declared=schema.claims)
    )
    return [
        {
            "code": f.code,
            "claim": f.claim,
            "rule": f.rule,
            "expected": f.expected,
            "found": f.found,
        }
        for f in failures
    ]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector(case: dict[str, Any]) -> None:
    assert _run(case) == case["expected"]


def test_classes_and_messages() -> None:
    case = next(c for c in CASES if c["name"].startswith("a rule that is false"))
    ir: dict[str, Json] = {"claims": case["claims"]}
    schema = rules.TypeSchema.from_json(case["schema"])
    failures = rules.check_rules(schema.rules, claims.scope_values({"doc": ir}, "doc"))
    by_rule = {f.rule: f for f in failures}
    assert by_rule["example.closing-before-outside"].error_class == "rule"
    assert (
        by_rule["example.closing-before-outside"].message
        == "The closing date must not be after the outside date."
    )
    assert (
        by_rule["example.not-a-bool"].message
        == "rule 'example.not-a-bool' does not hold"
    )
    assert by_rule["example.broken"].error_class == "spec_or_mapping"
    assert "does not run" in by_rule["example.broken"].message


def test_set_rules_run_without_own_claims() -> None:
    irs: dict[str, dict[str, Json]] = {
        "a": {"claims": [{"id": "x", "value": 1}]},
        "b": {"claims": [{"id": "x", "value": 1}]},
    }
    scope = claims.scope_values(irs, "")
    assert "x" not in scope
    rule = rules.Rule(
        "example.same", {"op": "core.all_equal", "args": [{"claim": "*:x"}]}
    )
    assert rules.check_rules((rule,), scope) == []


@pytest.mark.parametrize(
    ("data", "fragment"),
    [
        ([], "type schema must be an object"),
        ({"claims": []}, "claims must be an object"),
        ({"claims": {"a": 1}}, "claim 'a' must be an object"),
        ({"claims": {"a": {}}}, "needs a kind"),
        (
            {"claims": {"a": {"kind": "k", "required": "yes"}}},
            "needs a kind and a boolean required",
        ),
        (
            {"claims": {"a[]": {"kind": "k", "repeat": 3}}},
            "repeat of 'a\\[\\]' must be an object",
        ),
        (
            {"claims": {"a[]": {"kind": "k", "repeat": {"min": "1"}}}},
            "integer min and max",
        ),
        (
            {"claims": {"a[]": {"kind": "k", "repeat": {"min": 2, "max": 1}}}},
            "integer min and max",
        ),
        (
            {"claims": {"a[]": {"kind": "k", "repeat": {"min": True}}}},
            "integer min and max",
        ),
        ({"rules": {}}, "rules must be a list"),
        ({"rules": [1]}, "rule must be an object"),
        ({"rules": [{"id": "x"}]}, "needs an id and a holds"),
    ],
)
def test_malformed_schemas_are_refused(data: Json, fragment: str) -> None:
    with pytest.raises(ValueError, match=fragment):
        rules.TypeSchema.from_json(data)


def test_set_members() -> None:
    """schema-rules.md §4: types outside the set, too few, too many; none named admits all."""
    schema = rules.TypeSchema.from_json(
        {
            "members": {
                "us.example.commitment": {"min": 1, "max": 1},
                "us.example.agreement": {"min": 1},
            }
        }
    )
    assert schema.members == {
        "us.example.commitment": (1, 1),
        "us.example.agreement": (1, None),
    }
    ok = ["us.example.commitment", "us.example.agreement", "us.example.agreement"]
    assert rules.check_members(schema.members, ok) == []
    found = rules.check_members(
        schema.members,
        ["us.example.commitment", "us.example.commitment", "us.example.rider"],
    )
    assert [(f.code, f.expected, f.found) for f in found] == [
        (
            "core.set.member",
            "us.example.agreement, us.example.commitment",
            "us.example.rider",
        ),
        ("core.set.member", "1", "2"),
        ("core.set.member", "1 to any", "0"),
    ]
    assert all(f.error_class == "rule" for f in found)
    assert rules.check_members({}, ["anything"]) == []
    with pytest.raises(ValueError, match="members must be an object"):
        rules.TypeSchema.from_json({"members": []})
    with pytest.raises(ValueError, match="integer min and max"):
        rules.TypeSchema.from_json({"members": {"x": {"min": 2, "max": 1}}})


def test_repeat_defaults() -> None:
    schema = rules.TypeSchema.from_json(
        {"claims": {"a[]": {"kind": "k", "repeat": {}}}}
    )
    assert schema.claims["a[]"].repeat == (0, None)
    assert rules.check_schema({"claims": []}, schema) == []
