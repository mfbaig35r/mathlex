"""The JSON Schema subset validator (``kernel/spec/json-schema-subset.md``)."""

from __future__ import annotations

import pytest

from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.schema import Problem, UnsupportedSchemaError, Validator

COMMON: dict[str, Json] = {
    "$id": "urn:test:common",
    "$defs": {
        "hash": {"type": "string", "pattern": "^sha256:[0-9a-f]{64}$"},
        "small": {"type": "integer", "minimum": 0},
        "weird~name/here": {"const": "ok"},
    },
}

MAIN: dict[str, Json] = {
    "$id": "urn:test:main",
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "t",
    "description": "d",
    "$comment": "c",
    "type": "object",
    "additionalProperties": False,
    "required": ["version", "items"],
    "properties": {
        "version": {"const": "1"},
        "hash": {"$ref": "urn:test:common#/$defs/hash"},
        "count": {"$ref": "urn:test:common#/$defs/small"},
        "flag": {"type": "boolean"},
        "kind": {"enum": ["a", "b", 1]},
        "name": {"type": "string", "minLength": 1},
        "items": {
            "type": "array",
            "minItems": 1,
            "uniqueItems": True,
            "items": {"type": ["string", "integer"]},
        },
        "shape": {"oneOf": [{"$ref": "#/$defs/anchor"}, {"$ref": "#/$defs/span"}]},
        "opts": {"type": "object", "additionalProperties": {"type": "string"}},
        "escaped": {"$ref": "urn:test:common#/$defs/weird~0name~1here"},
        "maybe": {"type": ["string", "null"]},
    },
    "$defs": {
        "anchor": {
            "type": "object",
            "additionalProperties": False,
            "required": ["anchor"],
            "properties": {"anchor": {"type": "string"}},
        },
        "span": {
            "type": "object",
            "additionalProperties": False,
            "required": ["path"],
            "properties": {"path": {"type": "array"}},
        },
    },
}


@pytest.fixture(scope="module")
def validator() -> Validator:
    return Validator([COMMON, MAIN])


def _paths(problems: list[Problem]) -> list[str]:
    return sorted(p.path for p in problems)


def test_valid_instance(validator: Validator) -> None:
    instance: Json = {
        "version": "1",
        "hash": "sha256:" + "0" * 64,
        "count": 0,
        "flag": True,
        "kind": 1,
        "name": "x",
        "items": ["a", 1],
        "shape": {"anchor": "tag"},
        "opts": {"any": "thing"},
        "escaped": "ok",
        "maybe": None,
    }
    assert validator.validate("urn:test:main", instance) == []


def test_type_const_enum_pattern_lengths(validator: Validator) -> None:
    instance: Json = {
        "version": "2",
        "hash": "sha256:short",
        "count": -1,
        "flag": "yes",
        "kind": "c",
        "name": "",
        "items": [],
    }
    problems = validator.validate("urn:test:main", instance)
    assert _paths(problems) == [
        "/count",
        "/flag",
        "/hash",
        "/items",
        "/kind",
        "/name",
        "/version",
    ]


def test_booleans_are_not_integers(validator: Validator) -> None:
    assert _paths(
        validator.validate(
            "urn:test:main", {"version": "1", "items": ["x"], "count": True}
        )
    ) == ["/count"]
    # enum has 1 but not true
    assert _paths(
        validator.validate(
            "urn:test:main", {"version": "1", "items": ["x"], "kind": True}
        )
    ) == ["/kind"]


def test_required_and_additional_properties(validator: Validator) -> None:
    problems = validator.validate("urn:test:main", {"extra": 1})
    messages = sorted(str(p) for p in problems)
    assert messages == [
        "/: has unexpected property 'extra'",
        "/: is missing required property 'items'",
        "/: is missing required property 'version'",
    ]


def test_additional_properties_as_schema(validator: Validator) -> None:
    problems = validator.validate(
        "urn:test:main", {"version": "1", "items": ["x"], "opts": {"n": 1}}
    )
    assert _paths(problems) == ["/opts/n"]


def test_array_items_min_and_unique(validator: Validator) -> None:
    assert _paths(
        validator.validate("urn:test:main", {"version": "1", "items": [True]})
    ) == ["/items/0"]
    assert _paths(
        validator.validate("urn:test:main", {"version": "1", "items": ["a", "a"]})
    ) == ["/items"]
    assert _paths(
        validator.validate("urn:test:main", {"version": "1", "items": [1, True]})
    ) == ["/items/1"]


def test_one_of_must_match_exactly_one(validator: Validator) -> None:
    base: dict[str, Json] = {"version": "1", "items": ["x"]}
    assert validator.validate("urn:test:main", {**base, "shape": {"anchor": "a"}}) == []
    assert validator.validate("urn:test:main", {**base, "shape": {"path": []}}) == []
    none = validator.validate("urn:test:main", {**base, "shape": {"other": 1}})
    assert [str(p) for p in none] == ["/shape: matches 0 of 2 alternatives, not 1"]


def test_type_list_with_null(validator: Validator) -> None:
    assert (
        validator.validate(
            "urn:test:main", {"version": "1", "items": ["x"], "maybe": None}
        )
        == []
    )
    assert _paths(
        validator.validate(
            "urn:test:main", {"version": "1", "items": ["x"], "maybe": 1}
        )
    ) == ["/maybe"]


def test_pointer_escaping_in_refs_and_paths(validator: Validator) -> None:
    assert (
        validator.validate(
            "urn:test:main", {"version": "1", "items": ["x"], "escaped": "ok"}
        )
        == []
    )
    problems = validator.validate(
        "urn:test:main", {"version": "1", "items": ["x"], "escaped": "no"}
    )
    assert _paths(problems) == ["/escaped"]
    nested = Validator(
        [
            {
                "$id": "urn:test:n",
                "type": "object",
                "properties": {"a/b": {"type": "integer"}},
            }
        ]
    )
    assert _paths(nested.validate("urn:test:n", {"a/b": "x"})) == ["/a~1b"]


def test_problem_str_names_root_as_slash() -> None:
    assert str(Problem("", "bad")) == "/: bad"
    assert str(Problem("/a", "bad")) == "/a: bad"


@pytest.mark.parametrize(
    ("schema", "fragment"),
    [
        ({"$id": "urn:x", "type": "number"}, "unsupported type"),
        ({"$id": "urn:x", "type": ["string", "number"]}, "unsupported type"),
        ({"$id": "urn:x", "allOf": []}, "unsupported keyword"),
        (
            {"$id": "urn:x", "properties": {"a": {"format": "date"}}},
            "/properties/a/format",
        ),
        ({"$id": "urn:x", "items": {"maximum": 3}}, "/items/maximum"),
        ({"$id": "urn:x", "oneOf": [{"not": {}}]}, "/oneOf/0/not"),
        (
            {"$id": "urn:x", "additionalProperties": {"anyOf": []}},
            "/additionalProperties/anyOf",
        ),
        ({"$id": "urn:x", "$defs": {"d": 5}}, "must be an object"),
        ({"$id": "urn:x", "$ref": "#/$defs/missing"}, "does not resolve"),
        ({"$id": "urn:x", "$ref": "urn:elsewhere#/$defs/x"}, "does not resolve"),
        ({"$id": "urn:x", "$ref": "#/$id"}, "does not resolve"),
        ({"type": "string"}, r"needs a string \$id"),
        ("not a schema", r"needs a string \$id"),
    ],
    ids=[
        "number type",
        "number in type list",
        "allOf",
        "format inside properties",
        "maximum inside items",
        "not inside oneOf",
        "anyOf inside additionalProperties",
        "non-object definition",
        "missing local ref",
        "missing document ref",
        "ref to a non-object",
        "no $id",
        "not an object",
    ],
)
def test_schemas_outside_the_subset_are_refused(schema: Json, fragment: str) -> None:
    with pytest.raises(UnsupportedSchemaError, match=fragment):
        Validator([schema])


def test_ref_through_a_non_object_node_is_refused() -> None:
    with pytest.raises(UnsupportedSchemaError, match="does not resolve"):
        Validator([{"$id": "urn:x", "required": ["a"], "$ref": "#/required/0"}])
