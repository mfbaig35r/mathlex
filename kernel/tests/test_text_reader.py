"""The text reader (readers/text.md): the vectors, plus the size limit."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mathlex_kernel.core import model
from mathlex_kernel.readers import text

VECTORS = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "conformance"
        / "vectors"
        / "readers"
        / "text"
        / "vectors.json"
    ).read_text("utf-8")
)
CASES: list[dict[str, Any]] = VECTORS["cases"]


def _input(case: dict[str, Any]) -> bytes:
    if "input_hex" in case:
        return bytes.fromhex(case["input_hex"])
    return str(case["input"]).encode("utf-8")


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector(case: dict[str, Any]) -> None:
    data = _input(case)
    if "error" in case:
        with pytest.raises(model.ReaderError) as info:
            text.read(data)
        assert info.value.code == case["error"]
        return
    document = text.read(data)
    assert model.to_json(document) == case["document"]


def test_every_vector_is_a_document_or_an_error_not_both() -> None:
    for case in CASES:
        assert ("document" in case) != ("error" in case), case["name"]


def test_size_limit() -> None:
    assert (
        text.read(b"x" * text.MAX_BYTES).parts[0].blocks[0].__class__ is model.Paragraph
    )
    with pytest.raises(model.ReaderError) as info:
        text.read(b"x" * (text.MAX_BYTES + 1))
    assert info.value.code == "too_large"


def test_reader_name_and_no_sheets() -> None:
    document = text.read(b"# A\n\nb")
    assert document.reader == text.NAME == "text"
    assert document.sheets == ()
    assert [a.name for a in document.anchors] == ["h:A"]


#: The openly licensed standard agreements (M6 PR 6.0, D-L), in their publishers' Markdown.
FORMS = Path(__file__).resolve().parents[2] / "corpus" / "public"


@pytest.mark.parametrize(
    "path",
    sorted(
        p
        for publisher in ("common-paper", "bonterms")
        for p in (FORMS / publisher).glob("*/*.md")
    ),
    ids=lambda p: f"{p.parent.parent.name}/{p.parent.name}/{p.name}",
)
def test_every_licensed_form_in_markdown_reads(path: Path) -> None:
    document = text.read(path.read_bytes())
    assert document.parts[0].blocks
    assert model.from_json(model.to_json(document)) == document
