"""Claim checks (claims.md): the text-based vectors, plus edges that need other readers."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest

from mathlex_kernel.core import claims, model
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.values import Value
from mathlex_kernel.readers import text

VECTORS = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "conformance"
        / "vectors"
        / "claims"
        / "cases.json"
    ).read_text("utf-8")
)
CASES: list[dict[str, Any]] = VECTORS["cases"]


def _address(name: str) -> str:
    return "sha256:" + name.encode().hex().ljust(64, "0")[:64]


def _run_case(case: dict[str, Any]) -> list[claims.Outcome]:
    document = text.read(case["document"].encode("utf-8"))
    sources = {
        _address(n): text.read(t.encode("utf-8")) for n, t in case["sources"].items()
    }
    ir_claims = copy.deepcopy(case["claims"])
    for claim in ir_claims:
        evidence = claim["evidence"]
        if "source" in evidence:
            evidence["source"] = _address(evidence["source"])
    irs: dict[str, dict[str, Json]] = {"doc": {"claims": ir_claims}}
    for name, others in case.get("others", {}).items():
        irs[name] = {"claims": [{"id": o["id"], "value": o["value"]} for o in others]}
    scope = claims.scope_values(irs, "doc")
    structural = frozenset(case.get("structural", []))
    return claims.check_document(
        irs["doc"], document, sources, scope, structural=structural
    )


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector(case: dict[str, Any]) -> None:
    outcomes = {o.claim: o for o in _run_case(case)}
    assert set(outcomes) == set(case["expected"])
    for claim_id, expected in case["expected"].items():
        outcome = outcomes[claim_id]
        got = {
            "failures": sorted(f.code for f in outcome.failures),
            "depends_on": outcome.depends_on,
            "normalizations": outcome.normalizations,
            "cap": outcome.cap,
        }
        assert got == expected, [f.message for f in outcome.failures]


def test_failures_carry_claim_and_class() -> None:
    case = next(c for c in CASES if c["name"] == "document shows something else")
    (outcome,) = _run_case(case)
    codes = {f.code: f for f in outcome.failures}
    assert codes["core.claim.shown"].claim == "amount"
    assert codes["core.claim.shown"].error_class == "spec_or_mapping"
    assert codes["core.claim.shown"].expected == "$4,250,000.01"
    assert codes["core.claim.shown"].found == "$4,250,000.00"
    assert codes["core.claim.value"].error_class == "value_vs_source"


# --------------------------------------------------------------------------
# Sheets, tables and objects: documents built directly
# --------------------------------------------------------------------------


def _sheet_source() -> model.Document:
    return model.Document(
        "xlsx",
        (),
        (),
        (
            model.Sheet(
                "Terms",
                {
                    "B4": model.CellValue("4250000"),
                    "C4": model.CellValue("36", "B4*0"),
                    "D4": model.CellValue(None),
                    "E4": model.CellValue(True),
                },
            ),
        ),
    )


def _claim(
    value: Json, locator: Json, quote: str, at: Json | None = None
) -> dict[str, Json]:
    return {
        "id": "amount",
        "type": "value",
        "kind": "core.text",
        "at": at or {"path": ["body", "p", 0]},
        "value": value,
        "evidence": {
            "source": "sha256:" + "a" * 64,
            "locator": locator,
            "quote": quote,
        },
    }


def _check(claim: dict[str, Json], shown: str) -> claims.Outcome:
    document = text.read(shown.encode())
    sources = {"sha256:" + "a" * 64: _sheet_source()}
    ir: dict[str, Json] = {"claims": [claim]}
    (outcome,) = claims.check_document(
        ir, document, sources, claims.scope_values({"d": ir}, "d")
    )
    return outcome


def test_raw_cell_value_is_matched() -> None:
    outcome = _check(
        _claim("4250000", {"path": ["sheet", "Terms", "B4"]}, "4250000"), "4250000"
    )
    assert outcome.failures == []
    assert outcome.cap is None


def test_formula_cell_caps_at_assumed() -> None:
    outcome = _check(_claim("36", {"path": ["sheet", "Terms", "C4"]}, "36"), "36")
    assert outcome.failures == []
    assert outcome.cap == "Assumed"


def test_empty_and_boolean_cells_render() -> None:
    empty = _claim(
        "",
        {"path": ["sheet", "Terms", "D4"]},
        "",
        at={"path": ["body", "p", 0], "start": 0, "end": 0},
    )
    assert _check(empty, "x").failures == []
    assert (
        _check(
            _claim("true", {"path": ["sheet", "Terms", "E4"]}, "true"), "true"
        ).failures
        == []
    )


def test_span_into_a_cell_is_refused() -> None:
    outcome = _check(
        _claim("42", {"path": ["sheet", "Terms", "B4"], "start": 0, "end": 2}, "42"),
        "42",
    )
    assert [f.code for f in outcome.failures] == ["core.claim.source"]


def test_shown_text_of_tables_and_sections() -> None:
    paragraph = model.Paragraph("a", (model.Run("a"),))
    table = model.Table(
        (model.Row((model.Cell((paragraph,)), model.Cell((paragraph,)))),)
    )
    section = model.Section("tag:x", (paragraph, table))
    assert claims.shown_text(table) == "a\ta"
    assert claims.shown_text(section) == "a\na\ta"
    assert claims.shown_text(model.Part("body", (section,))) == "a\na\ta"


def test_copied_table_structure_ignores_run_properties() -> None:
    bold = model.Paragraph("a", (model.Run("a", bold=True),))
    plain = model.Paragraph("a", (model.Run("a"),))
    here = model.Document(
        "t", (model.Part("body", (model.Table((model.Row((model.Cell((bold,)),)),)),)),)
    )
    there = model.Document(
        "t",
        (model.Part("body", (model.Table((model.Row((model.Cell((plain,)),)),)),)),),
    )
    claim: dict[str, Json] = {
        "id": "t",
        "type": "copied",
        "kind": "core.block",
        "at": {"path": ["body", "table", 0]},
        "evidence": {
            "source": "sha256:" + "b" * 64,
            "locator": {"path": ["body", "table", 0]},
        },
    }
    (outcome,) = claims.check_document(
        {"claims": [claim]}, here, {"sha256:" + "b" * 64: there}, {}
    )
    assert outcome.failures == []
    row_claim: dict[str, Json] = {
        "id": "r",
        "type": "copied",
        "kind": "core.block",
        "at": {"path": ["body", "table", 0, "row", 0]},
        "evidence": {
            "source": "sha256:" + "b" * 64,
            "locator": {"path": ["body", "table", 0, "row", 0]},
        },
    }
    (row_outcome,) = claims.check_document(
        {"claims": [row_claim]}, here, {"sha256:" + "b" * 64: there}, {}
    )
    assert row_outcome.failures == []


def test_embedded_objects_compared_by_hash() -> None:
    mark = "\ufffc"
    mine = model.Paragraph(mark, (model.Run(mark),), objects=("sha256:" + "1" * 64,))
    same = model.Paragraph(mark, (model.Run(mark),), objects=("sha256:" + "1" * 64,))
    other = model.Paragraph(mark, (model.Run(mark),), objects=("sha256:" + "2" * 64,))
    here = model.Document("t", (model.Part("body", (mine,)),))
    source = model.Document("t", (model.Part("body", (same, other)),))

    def embedded(claim_id: str, index: int) -> dict[str, Json]:
        return {
            "id": claim_id,
            "type": "embedded",
            "kind": "core.picture",
            "at": {"path": ["body", "p", 0]},
            "evidence": {
                "source": "sha256:" + "c" * 64,
                "object": {"path": ["body", "p", index]},
            },
        }

    ir: dict[str, Json] = {"claims": [embedded("logo", 0), embedded("logo2", 1)]}
    outcomes = claims.check_document(ir, here, {"sha256:" + "c" * 64: source}, {})
    assert outcomes[0].failures == []
    assert [f.code for f in outcomes[1].failures] == ["core.claim.embedded"]
    assert outcomes[1].failures[0].expected == "sha256:" + "2" * 64


def test_an_embedded_object_in_a_tagged_block_is_located_by_the_block() -> None:
    """A section or cell holding exactly one paragraph stands for that paragraph; a block
    holding two paragraphs does not (M2, from the first producer's picture slots)."""
    mark = "\ufffc"
    picture = model.Paragraph(mark, (model.Run(mark),), objects=("sha256:" + "1" * 64,))
    block = model.Section("tag:chart", (picture,))
    two = model.Section(
        "tag:two", (picture, model.Paragraph("note", (model.Run("note"),)))
    )
    here = model.Document(
        "t",
        (model.Part("body", (block, two)),),
        anchors=(
            model.Anchor("tag:chart", ("body", "section", 0)),
            model.Anchor("tag:two", ("body", "section", 1)),
        ),
    )
    source = model.Document("t", (model.Part("body", (picture,)),))
    address = "sha256:" + "c" * 64

    def embedded(claim_id: str, anchor: str) -> dict[str, Json]:
        return {
            "id": claim_id,
            "type": "embedded",
            "kind": "core.picture",
            "at": {"anchor": anchor},
            "evidence": {"source": address, "object": {"path": ["body", "p", 0]}},
        }

    ir: dict[str, Json] = {
        "claims": [embedded("chart", "tag:chart"), embedded("two", "tag:two")]
    }
    outcomes = claims.check_document(ir, here, {address: source}, {})
    assert outcomes[0].failures == []
    assert [f.code for f in outcomes[1].failures] == ["core.claim.embedded"]
    assert (outcomes[1].failures[0].expected, outcomes[1].failures[0].found) == (
        "1",
        "0",
    )


def test_copied_or_embedded_with_missing_own_location_reports_only_location() -> None:
    document = text.read(b"x")
    source = text.read(b"x")
    claim: dict[str, Json] = {
        "id": "c",
        "type": "copied",
        "kind": "core.block",
        "at": {"path": ["body", "p", 9]},
        "evidence": {
            "source": "sha256:" + "d" * 64,
            "locator": {"path": ["body", "p", 0]},
        },
    }
    (outcome,) = claims.check_document(
        {"claims": [claim]}, document, {"sha256:" + "d" * 64: source}, {}
    )
    assert [f.code for f in outcome.failures] == ["core.claim.location"]


def test_scope_values_types_and_set_lists() -> None:
    irs: dict[str, dict[str, Json]] = {
        "a": {
            "claims": [
                {"id": "n", "value": 3},
                {"id": "f", "value": True},
                {"id": "t", "value": "x"},
                {"id": "none", "type": "copied"},
            ]
        },
        "b": {"claims": [{"id": "n", "value": 4}]},
    }
    scope = claims.scope_values(irs, "a")
    assert scope["n"] == Decimal(3)
    assert scope["f"] is True
    assert scope["t"] == "x"
    assert scope["b:n"] == Decimal(4)
    assert scope["*:n"] == [Decimal(3), Decimal(4)]
    assert "none" not in scope


def test_normalize_order_and_defaults() -> None:
    assert claims.normalize("A\u2013B\n  C", []) == "A\u2013B\n  C"
    assert (
        claims.normalize(
            "A\u2013B\n  C", ["dashes", "line_breaks", "whitespace", "case_fold"]
        )
        == "a-b c"
    )
    assert claims.normalize("\u2018x\u2019", ["quotes"]) == "'x'"


def test_derivation_producing_a_list_is_a_value_failure() -> None:
    document = text.read(b"x")
    claim: dict[str, Json] = {
        "id": "l",
        "type": "derived",
        "kind": "core.text",
        "at": {"path": ["body", "p", 0]},
        "value": "x",
        "evidence": {"derivation": {"claim": "*:p"}},
    }
    scope = cast(dict[str, Value], {"*:p": ["x"]})
    (outcome,) = claims.check_document({"claims": [claim]}, document, {}, scope)
    assert [f.code for f in outcome.failures] == ["core.claim.value"]
    assert outcome.failures[0].found == "a list"


def test_diamond_dependencies_are_not_cycles() -> None:
    document = text.read(b"1\n\n1\n\n1\n\n2")

    def derived(
        claim_id: str, index: int, value: int, expression: Json
    ) -> dict[str, Json]:
        return {
            "id": claim_id,
            "type": "derived",
            "kind": "core.integer",
            "at": {"path": ["body", "p", index]},
            "value": value,
            "evidence": {"derivation": expression},
        }

    ir: dict[str, Json] = {
        "claims": [
            derived("a", 0, 1, {"claim": "d"}),
            derived("b", 1, 1, {"claim": "d"}),
            derived(
                "c", 2, 1, {"op": "core.min", "args": [{"claim": "a"}, {"claim": "b"}]}
            ),
            {
                "id": "d",
                "type": "value",
                "kind": "core.integer",
                "at": {"path": ["body", "p", 3]},
                "value": 2,
                "evidence": {
                    "source": "sha256:" + "e" * 64,
                    "locator": {"path": ["body", "p", 0]},
                    "quote": "2",
                },
            },
        ]
    }
    outcomes = claims.check_document(
        ir,
        document,
        {"sha256:" + "e" * 64: text.read(b"2")},
        claims.scope_values({"d": ir}, "d"),
    )
    assert all("core.claim.cycle" not in [f.code for f in o.failures] for o in outcomes)
