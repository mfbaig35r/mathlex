"""The abstract document model: paths, invariants, and the JSON form (model.md)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from mathlex_kernel.core import canonical, model
from mathlex_kernel.core.canonical import Json

VECTOR = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "conformance"
        / "vectors"
        / "model"
        / "paths.json"
    ).read_text("utf-8")
)
DOCUMENT = model.from_json(VECTOR["document"])
CASES: list[dict[str, Any]] = VECTOR["cases"]

NODE_KIND: dict[type, str] = {
    model.Part: "part",
    model.Paragraph: "p",
    model.Table: "table",
    model.Section: "section",
    model.Row: "row",
    model.Cell: "cell",
    model.CellValue: "sheet_cell",
}


@pytest.mark.parametrize("case", CASES, ids=[json.dumps(c["path"]) for c in CASES])
def test_path_vector(case: dict[str, Any]) -> None:
    path = tuple(case["path"])
    if case.get("error"):
        with pytest.raises(LookupError):
            model.locate(DOCUMENT, path)
        return
    node = model.locate(DOCUMENT, path)
    assert NODE_KIND[type(node)] == case["kind"]
    if "text" in case:
        assert isinstance(node, model.Paragraph)
        assert node.text == case["text"]
    if "value" in case:
        assert isinstance(node, model.CellValue)
        assert node.value == case["value"]


def test_json_form_round_trips_the_vector_document() -> None:
    assert model.to_json(DOCUMENT) == VECTOR["document"]
    assert canonical.dumps(model.to_json(DOCUMENT)) == canonical.dumps(
        VECTOR["document"]
    )
    assert model.from_json(model.to_json(DOCUMENT)) == DOCUMENT


def test_lookups_by_name() -> None:
    assert DOCUMENT.part("header:1").blocks[0].__class__ is model.Paragraph
    assert DOCUMENT.anchor("tag:second") == model.Anchor(
        "tag:second", ("body", "p", 1), 11, 22
    )
    assert DOCUMENT.sheet("Terms").cells["C1"] == model.CellValue("36", "B1*12")
    assert DOCUMENT.sheet("Terms").cells["F1"] == model.CellValue(
        None, "B1/0", "#DIV/0!"
    )
    assert DOCUMENT.sheet("Terms").epoch == "1900"
    assert DOCUMENT.sheet("Terms").cells["D1"] == model.CellValue(None)
    for missing in (DOCUMENT.part, DOCUMENT.anchor, DOCUMENT.sheet):
        with pytest.raises(LookupError):
            missing("nope")


def test_span_anchor_points_into_the_right_text() -> None:
    anchor = DOCUMENT.anchor("tag:second")
    paragraph = model.locate(DOCUMENT, anchor.path)
    assert isinstance(paragraph, model.Paragraph)
    assert anchor.start is not None
    assert anchor.end is not None
    assert paragraph.text[anchor.start : anchor.end] == "second line"


def test_paragraph_invariants() -> None:
    with pytest.raises(ValueError, match="concatenate"):
        model.Paragraph("abc", (model.Run("ab"),))
    with pytest.raises(ValueError, match="object"):
        model.Paragraph("x\ufffc", (model.Run("x\ufffc"),))
    with pytest.raises(ValueError, match="object"):
        model.Paragraph("x", (model.Run("x"),), objects=("sha256:" + "0" * 64,))


def test_anchor_invariant() -> None:
    with pytest.raises(ValueError, match="both start and end"):
        model.Anchor("a", ("body", "p", 0), start=1)


def test_reader_error_carries_its_code() -> None:
    error = model.ReaderError("too_large", "way too big")
    assert error.code == "too_large"
    assert str(error) == "too_large: way too big"


@pytest.mark.parametrize(
    ("value", "fragment"),
    [
        ([], "document must be an object"),
        ({"reader": 1, "parts": []}, "reader must be a string"),
        ({"reader": "t", "parts": {}}, "parts must be an array"),
        ({"reader": "t", "parts": [5]}, "part must be an object"),
        (
            {"reader": "t", "parts": [{"name": "body", "blocks": 1}]},
            "blocks must be an array",
        ),
        (
            {"reader": "t", "parts": [{"name": "body", "blocks": [{"kind": "x"}]}]},
            "unknown block kind",
        ),
        (
            {
                "reader": "t",
                "parts": [
                    {
                        "name": "body",
                        "blocks": [
                            {
                                "kind": "p",
                                "text": "a",
                                "runs": [{"text": "a", "bold": 1}],
                            }
                        ],
                    }
                ],
            },
            "bold must be a boolean",
        ),
        (
            {
                "reader": "t",
                "parts": [],
                "anchors": [{"name": "a", "path": ["body", 1.5]}],
            },
            "path element must be a string",
        ),
        (
            {
                "reader": "t",
                "parts": [],
                "anchors": [{"name": "a", "path": ["body"], "start": "0", "end": 1}],
            },
            "start and end must be integers",
        ),
        (
            {
                "reader": "t",
                "parts": [],
                "sheets": [{"name": "s", "cells": {"A1": {"value": 3}}}],
            },
            "text, a flag or null",
        ),
        (
            {
                "reader": "t",
                "parts": [],
                "sheets": [
                    {"name": "s", "cells": {"A1": {"value": "3", "formula": 7}}}
                ],
            },
            "formula must be a string",
        ),
    ],
)
def test_from_json_rejects_malformed_forms(value: Json, fragment: str) -> None:
    with pytest.raises(ValueError, match=fragment):
        model.from_json(value)


def test_from_json_accepts_bool_path_elements_as_strings_only() -> None:
    """``true`` is not an index; it must fail as a non-string."""
    with pytest.raises(ValueError, match="path element must be a string"):
        model.from_json(
            {"reader": "t", "parts": [], "anchors": [{"name": "a", "path": [True]}]}
        )


def test_field_spans_round_trip_and_are_checked() -> None:
    paragraph = model.Paragraph("Page 7", (model.Run("Page 7"),), fields=((5, 6),))
    document = model.Document("docx", (model.Part("body", (paragraph,)),))
    data = cast(dict[str, Any], model.to_json(document))
    block = data["parts"][0]["blocks"][0]
    assert block["fields"] == [[5, 6]]
    assert model.from_json(data) == document
    with pytest.raises(ValueError, match="field span must lie within"):
        model.Paragraph("Page 7", (model.Run("Page 7"),), fields=((5, 9),))
    block["fields"] = [[5]]
    with pytest.raises(ValueError, match="two integers"):
        model.from_json(data)


def test_resolved_looks_round_trip_and_an_empty_set_is_dropped() -> None:
    """model.md §1: ``resolved`` carries the five properties; one with none known is absent."""

    def document(run: dict[str, Any]) -> dict[str, Any]:
        return {
            "reader": "docx",
            "parts": [
                {"name": "body", "blocks": [{"kind": "p", "text": "x", "runs": [run]}]}
            ],
            "anchors": [],
            "sheets": [],
        }

    full = document(
        {
            "text": "x",
            "bold": True,
            "resolved": {"font": "Calibri", "size": "11", "bold": True},
        }
    )
    loaded = model.from_json(cast(Json, full))
    paragraph = cast(model.Paragraph, loaded.parts[0].blocks[0])
    assert paragraph.runs[0] == model.Run(
        "x", bold=True, resolved=model.Looks(font="Calibri", size="11", bold=True)
    )
    assert model.to_json(loaded) == full
    empty = model.from_json(cast(Json, document({"text": "x", "resolved": {}})))
    assert (
        cast(model.Paragraph, empty.parts[0].blocks[0]).runs[0].resolved
        == model.Looks()
    )
    assert model.to_json(empty) == document({"text": "x"})


def test_changes_round_trip_through_json() -> None:
    document = model.Document(
        "docx",
        (),
        changes=(model.Change(("body", "p", 0), "", "Inserted"),),
    )
    value = cast(dict[str, Any], model.to_json(document))
    assert value["changes"] == [
        {"path": ["body", "p", 0], "original": "", "accepted": "Inserted"}
    ]
    assert model.from_json(value) == document
    assert "changes" not in cast(
        dict[str, Any], model.to_json(model.Document("docx", ()))
    )
