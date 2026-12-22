"""The html reader (readers/html.md): the vectors, the size limit, and every public
EDGAR filing in the corpus."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from build_html_vectors import OUT, build

from mathlex_kernel.check import READERS
from mathlex_kernel.core import model
from mathlex_kernel.readers import html

CASES: list[dict[str, Any]] = json.loads(OUT.read_text("utf-8"))["cases"]
EDGAR = Path(__file__).resolve().parents[2] / "corpus" / "public" / "edgar" / "filed"
COMMERCIAL = EDGAR.parents[1] / "edgar-commercial" / "filed"


def _input(case: dict[str, Any]) -> bytes:
    if "input_hex" in case:
        return bytes.fromhex(case["input_hex"])
    return str(case["input"]).encode("utf-8")


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector(case: dict[str, Any]) -> None:
    data = _input(case)
    if "error" in case:
        with pytest.raises(model.ReaderError) as info:
            html.read(data)
        assert info.value.code == case["error"]
        return
    assert model.to_json(html.read(data)) == case["document"]


def test_committed_vectors_match_a_fresh_build() -> None:
    assert json.loads(OUT.read_text("utf-8")) == build()


def test_every_vector_is_a_document_or_an_error_not_both() -> None:
    for case in CASES:
        assert ("document" in case) != ("error" in case), case["name"]


def test_size_limit() -> None:
    assert html.read(b"x" * html.MAX_BYTES).parts[0].blocks
    with pytest.raises(model.ReaderError) as info:
        html.read(b"x" * (html.MAX_BYTES + 1))
    assert info.value.code == "too_large"


def test_the_media_type() -> None:
    assert READERS["text/html"] == ("html", html.read)


#: Filed as page images, each with a hidden text layer: refused, not misread. It
#: stays on the text-layer path (M6 plan, 6.1).
PAGE_IMAGES = "exhibit101executeddiploa.htm"
#: A 10-Q whose horizontal rule is a 1pt paragraph holding a full stop: tiny text that
#: shows a character, so it is refused as the rule says (M6 PR 6.0). Its exhibit reads;
#: the report's words are in its text rendering.
TINY_RULE = "plug-20260630x10q.htm"


def test_every_public_filing_reads_and_its_documents_hold() -> None:
    """The public EDGAR exhibits and reports, as filed (M6 PRs 6.1 and 6.0): each reads, and
    each read document survives the model's own JSON round trip."""
    files = sorted(
        p
        for root in (EDGAR, COMMERCIAL)
        for p in root.glob("*/*.htm")
        if p.name not in {PAGE_IMAGES, TINY_RULE}
    )
    assert len(files) >= 10
    for path in files:
        document = html.read(path.read_bytes())
        assert document.parts[0].blocks, path.name
        assert model.from_json(model.to_json(document)) == document, path.name


@pytest.mark.parametrize(
    ("root", "name"),
    [(EDGAR, PAGE_IMAGES), (COMMERCIAL, TINY_RULE)],
    ids=["images", "rule"],
)
def test_the_filings_that_show_tiny_or_hidden_text_are_refused(
    root: Path, name: str
) -> None:
    [path] = root.glob(f"*/{name}")
    with pytest.raises(model.ReaderError) as info:
        html.read(path.read_bytes())
    assert info.value.code == "invisible_text"
