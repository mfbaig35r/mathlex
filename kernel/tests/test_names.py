"""Kinds a package defines (ADR 0016; claims.md §1): how they are read, refused and used."""

from __future__ import annotations

from decimal import Decimal

import pytest

from mathlex_kernel.core import claims
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.names import Kind, Names, NamesError
from mathlex_kernel.readers import text as text_reader

Obj = dict[str, Json]
SEE = {"example": frozenset({"example"})}
DIGITS: Obj = {
    "params": ["value"],
    "body": {
        "op": "core.format",
        "args": [{"param": "value"}],
        "opts": {"pattern": "{n}", "names": ["n"]},
    },
}


def _names(kinds: Obj, derivations: Obj | None = None) -> Names:
    return Names.read(
        "example",
        SEE,
        {"example": {"digits": DIGITS, **(derivations or {})}},
        {},
        {"example": kinds},
    )


def test_a_kind_is_read_with_its_type_and_renderer() -> None:
    names = _names({"example.years": {"type": "number", "render": "digits"}})
    assert names.kinds == {"example.years": Kind("number", ("example", "digits"))}
    assert _names({"example.flag": {"type": "bool"}}).kinds == {
        "example.flag": Kind("bool")
    }


@pytest.mark.parametrize(
    ("kinds", "message"),
    [
        ({"other.years": {"type": "number"}}, "namespace"),
        ({"example.years": {"type": "decimal"}}, "namespace, with a type"),
        ({"example.years": {"type": "number", "shown": "x"}}, "with a type"),
        ({"example.years": {"type": "number", "render": 3}}, "names a derivation"),
        ({"example.years": {"type": "number", "render": "nothing"}}, "derivation"),
        ({"example.years": {"type": "number", "render": "two"}}, "one parameter"),
        ({"example.years": "number"}, "named entries"),
    ],
)
def test_a_malformed_kind_is_refused(kinds: Obj, message: str) -> None:
    two: Obj = {"two": {"params": ["a", "b"], "body": {"param": "a"}}}
    with pytest.raises(NamesError, match=message):
        _names(kinds, two)


def test_a_kind_two_packages_define_is_refused() -> None:
    with pytest.raises(NamesError, match="defined twice"):
        Names.read(
            "example.loans",
            {"example.loans": frozenset({"example", "example.loans"})},
            {},
            {},
            {
                "example": {"example.loans.years": {"type": "number"}},
                "example.loans": {"example.loans.years": {"type": "number"}},
            },
        )


def test_values_read_as_their_kind_or_as_written() -> None:
    names = _names(
        {
            "example.years": {"type": "number"},
            "example.flag": {"type": "bool"},
            "example.on": {"type": "date"},
        }
    )
    assert claims.read_value("example.years", 3, names) == Decimal(3)
    assert claims.read_value("example.years", "3.50", names) == Decimal("3.50")
    assert claims.read_value("example.flag", True, names) is True
    assert claims.read_value("example.other", "3", names) == "3"
    assert claims.read_value("example.years", "3", None) == "3"
    plain = _names({"example.years": {"type": "number"}})
    assert claims._render("example.years", 3, plain, claims.default_renderer) == "3"


def test_a_value_that_does_not_read_keeps_its_written_form_in_scope() -> None:
    """The claim itself fails (core.claim.value); what others see is unchanged."""
    names = _names(
        {"example.on": {"type": "date"}, "example.years": {"type": "number"}}
    )
    ir: Obj = {
        "claims": [
            {"id": "on", "kind": "example.on", "value": "3"},
            {"id": "years", "kind": "example.years", "value": "3"},
        ]
    }
    scope = claims.scope_values({"doc": ir}, "doc", names)
    assert scope["on"] == "3"
    assert scope["years"] == Decimal(3)
    assert scope["*:years"] == [Decimal(3)]


def test_a_renderer_that_gives_no_text_is_a_derivation_failure() -> None:
    twice: Obj = {
        "params": ["value"],
        "body": {"op": "core.add", "args": [{"param": "value"}, {"param": "value"}]},
    }
    names = _names(
        {"example.years": {"type": "number", "render": "twice"}}, {"twice": twice}
    )
    outcome = claims.Outcome("years", "decided", "example.years", 3)
    claims._check_shown(
        {"at": {"path": ["body", "p", 0]}},
        text_reader.read(b"3"),
        lambda kind, value: claims._render(kind, value, names, claims.default_renderer),
        outcome,
        frozenset(),
    )
    assert [f.code for f in outcome.failures] == ["core.claim.derivation"]
    assert "gives no text" in outcome.failures[0].message
