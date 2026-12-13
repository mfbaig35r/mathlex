"""The derivation language, part 1 (prelude.md): the vectors, plus Python-side edges."""

from __future__ import annotations

import datetime
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from mathlex_kernel.core import derive, prelude
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.names import Names, NamesError

VECTOR_FILES = sorted(
    (Path(__file__).resolve().parents[2] / "conformance" / "vectors" / "prelude").glob(
        "part*.json"
    )
)
CASES: list[dict[str, Any]] = [
    case
    for path in VECTOR_FILES
    for case in json.loads(path.read_text("utf-8"))["cases"]
]


def _names(case: dict[str, Any]) -> Names | None:
    """prelude.md section 10: the names a case's expression may cite."""
    if "names" not in case:
        return None
    names = case["names"]
    return Names.read(
        names["package"],
        {package: frozenset(seen) for package, seen in names["see"].items()},
        names["derivations"],
        names["data"],
    )


def _scope(case: dict[str, Any]) -> derive.Scope:
    scope = case.get("scope", {})
    claims = {
        ref: derive.value_from_json(value)
        for ref, value in scope.get("claims", {}).items()
    }
    return derive.Scope(scope.get("quote"), claims, _names(case))


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector(case: dict[str, Any]) -> None:
    if case.get("refused"):
        with pytest.raises(NamesError):
            _names(case)
        return
    scope = _scope(case)
    if "error" in case:
        with pytest.raises(derive.DeriveError) as info:
            derive.run(case["expression"], scope)
        assert info.value.code == case["error"]
        if "path" in case:
            assert info.value.path == case["path"]
        return
    expanded = derive.expand(case["expression"], scope.names)
    declared = derive.check(expanded, scope)
    value = derive.evaluate(expanded, scope)
    assert derive.value_to_json(value) == case["result"]
    assert derive.type_of(value) == declared or (
        declared.startswith("list:") and value == []
    )


def test_every_case_is_a_result_an_error_or_refused_names() -> None:
    for case in CASES:
        outcomes = [key for key in ("result", "error", "refused") if key in case]
        assert len(outcomes) == 1, case["name"]


def test_vector_files_exist() -> None:
    assert [p.name for p in VECTOR_FILES] == ["part1.json", "part2.json", "part3.json"]


def test_every_prelude_operation_has_a_vector() -> None:
    used: set[str] = set()

    def walk(expression: Json) -> None:
        if isinstance(expression, dict):
            if "op" in expression and isinstance(expression["op"], str):
                used.add(expression["op"])
            for child in expression.values():
                walk(child)
        elif isinstance(expression, list):
            for child in expression:
                walk(child)

    for case in CASES:
        walk(case.get("expression"))
    assert set(derive.OPERATIONS) <= used, sorted(set(derive.OPERATIONS) - used)


# --------------------------------------------------------------------------
# Edges the vectors cannot express
# --------------------------------------------------------------------------


def test_type_of_and_render() -> None:
    assert derive.type_of(Decimal("1.0")) == "number"
    assert derive.type_of(True) == "bool"
    assert derive.type_of("x") == "text"
    assert derive.type_of(datetime.date(2026, 12, 9)) == "date"
    assert derive.type_of([Decimal(1)]) == "list:number"
    assert derive.type_of([]) == "list:any"
    assert derive.render(Decimal("1.50")) == "1.50"
    assert derive.render(False) == "false"
    with pytest.raises(derive.DeriveError, match="list has no text form"):
        derive.render([Decimal(1)])


@pytest.mark.parametrize(
    "data",
    [
        {"number": "1", "text": "x"},
        [],
        {"number": 1},
        {"number": "1."},
        {"text": 1},
        {"bool": "yes"},
        {"list": "x"},
        {"other": 1},
    ],
)
def test_value_from_json_rejects_malformed(data: Json) -> None:
    with pytest.raises(derive.DeriveError):
        derive.value_from_json(data)


def test_value_json_round_trip() -> None:
    value: derive.Value = [Decimal("1.50"), [True, "x"], datetime.date(2026, 1, 2)]
    assert derive.value_from_json(derive.value_to_json(value)) == value


def test_evaluate_without_check_still_names_unknown_operations() -> None:
    with pytest.raises(derive.DeriveError) as info:
        derive.evaluate({"op": "core.nope", "args": []}, derive.Scope())
    assert info.value.code == "unknown_op"


def test_ordering_helper_refuses_other_types() -> None:
    with pytest.raises(derive.DeriveError, match="only numbers and dates"):
        prelude._ordered("a", "b", strict=True)


def test_error_message_names_code_and_path() -> None:
    error = derive.DeriveError("type", "wrong", "/args/1")
    assert str(error) == "type at /args/1: wrong"
    assert str(derive.DeriveError("syntax", "bad")) == "syntax at /: bad"


def test_scope_lookup() -> None:
    scope = derive.Scope("q", {"a": Decimal(1)})
    assert scope.claim("a", "") == Decimal(1)
    with pytest.raises(derive.DeriveError) as info:
        scope.claim("b", "/x")
    assert info.value.code == "claim"
    assert info.value.path == "/x"
