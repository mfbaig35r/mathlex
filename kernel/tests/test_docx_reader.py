"""The docx reader (readers/docx.md): vectors, targeted assertions, the real form, and package edges."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from build_docx_vectors import CASES, VECTORS, build, build_case
from docx_builder import DocxBuilder, p, run

from mathlex_kernel.core import model
from mathlex_kernel.readers import docx

REPO = Path(__file__).resolve().parents[2]
SBL_FORM = REPO / "corpus" / "public" / "freddie-mac" / "loan_agreement_sbl.docx"
NAMES = sorted(path.stem for path in VECTORS.glob("*.docx"))


def _expected(name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((VECTORS / f"{name}.json").read_text("utf-8"))
    return loaded


def _read(name: str) -> model.Document:
    return docx.read((VECTORS / f"{name}.docx").read_bytes())


def _text(document: model.Document, part: str = "body") -> list[str]:
    return [
        b.text for b in document.part(part).blocks if isinstance(b, model.Paragraph)
    ]


# --------------------------------------------------------------------------
# Vectors
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_vector(name: str) -> None:
    expected = _expected(name)
    data = (VECTORS / f"{name}.docx").read_bytes()
    if "error" in expected:
        with pytest.raises(model.ReaderError) as info:
            docx.read(data)
        assert info.value.code == expected["error"]
    else:
        assert model.to_json(docx.read(data)) == expected["document"]


def test_committed_vectors_match_a_fresh_build(tmp_path: Path) -> None:
    build(tmp_path)
    fresh = {q.name: q.read_bytes() for q in tmp_path.iterdir()}
    committed = {q.name: q.read_bytes() for q in VECTORS.iterdir()}
    assert fresh.keys() == committed.keys()
    assert [k for k in fresh if fresh[k] != committed[k]] == []


def test_every_case_is_covered_by_a_vector() -> None:
    assert set(NAMES) == set(CASES) | {"not-a-zip"}


# --------------------------------------------------------------------------
# Targeted assertions on the generated expectations
# --------------------------------------------------------------------------


def test_paragraphs_and_runs() -> None:
    document = _read("paragraphs-and-runs")
    first, second, third, empty, spaces = document.part("body").blocks
    assert isinstance(first, model.Paragraph)
    assert first.text == "Hello, world!"
    assert first.runs == (model.Run("Hello, world!"),)
    assert first.style == "Body"
    assert first.indent == "720"
    assert isinstance(second, model.Paragraph)
    assert [(r.text, r.bold) for r in second.runs] == [
        ("a", None),
        ("bc", True),
        ("d", None),
    ]
    assert isinstance(third, model.Paragraph)
    assert third.text == "tab\tbr\ncr\n\u2011\u00ad\uf0a8\t"
    assert isinstance(empty, model.Paragraph)
    assert empty.text == ""
    assert empty.runs == ()
    assert isinstance(spaces, model.Paragraph)
    assert spaces.text == "  spaces kept  "


def test_inline_controls_and_spans() -> None:
    document = _read("inline-controls")
    assert _text(document) == [
        "Dear Northwind Holdings LLC, untagged end",
        "ABC",
        "link smart custom 7",
    ]
    anchors = {a.name: a for a in document.anchors}
    assert set(anchors) == {"tag:party_a", "tag:outer", "tag:inner"}
    assert anchors["tag:party_a"] == model.Anchor(
        "tag:party_a", ("body", "p", 0), 5, 27
    )
    assert anchors["tag:outer"] == model.Anchor("tag:outer", ("body", "p", 1), 0, 3)
    assert anchors["tag:inner"] == model.Anchor("tag:inner", ("body", "p", 1), 1, 2)
    first = document.part("body").blocks[0]
    assert isinstance(first, model.Paragraph)
    assert first.text[5:27] == "Northwind Holdings LLC"


def test_block_controls_sections_and_paths() -> None:
    document = _read("block-controls")
    kinds = [type(b).__name__ for b in document.part("body").blocks]
    assert kinds == [
        "Paragraph",
        "Section",
        "Paragraph",
        "Paragraph",
        "Table",
        "Paragraph",
        "Paragraph",
    ]
    riders = document.part("body").blocks[1]
    assert isinstance(riders, model.Section)
    assert riders.anchor == "tag:riders"
    assert [type(b).__name__ for b in riders.blocks] == [
        "Paragraph",
        "Section",
        "Table",
        "Paragraph",
    ]
    assert document.anchor("tag:riders").path == ("body", "section", 0)
    assert document.anchor("tag:rider_a").path == ("body", "section", 0, "section", 0)
    assert _text(document)[1:] == ["spliced one", "spliced two", "wrapped", "after"]
    assert model.locate(document, ("body", "p", 3)) == document.part("body").blocks[5]


def test_tables_rows_cells_and_control_anchors() -> None:
    document = _read("tables")
    table = document.part("body").blocks[0]
    assert isinstance(table, model.Table)
    assert len(table.rows) == 6
    for index, text in ((4, "r4c0"), (5, "r5c0")):
        cell_text = model.locate(
            document, ("body", "table", 0, "row", index, "cell", 0, "p", 0)
        )
        assert isinstance(cell_text, model.Paragraph)
        assert cell_text.text == text
    assert document.anchor("tag:repeat_rows").path == ("body", "table", 0, "row", 1)
    assert document.anchor("tag:cell_ctl").path == (
        "body",
        "table",
        0,
        "row",
        3,
        "cell",
        0,
    )
    nested = model.locate(
        document,
        (
            "body",
            "table",
            0,
            "row",
            3,
            "cell",
            1,
            "table",
            0,
            "row",
            0,
            "cell",
            0,
            "p",
            0,
        ),
    )
    assert isinstance(nested, model.Paragraph)
    assert nested.text == "nested"
    assert _text(document) == ["after table"]


def test_fields_keep_results_only() -> None:
    document = _read("fields")
    assert _text(document) == [
        "Page 3 of 9",
        "BeforeAfter",
        "outer inner tail",
        "ok",
        "See Section 3.02.",
        "empty result",
    ]
    spans = [
        block.fields
        for block in document.part("body").blocks
        if isinstance(block, model.Paragraph)
    ]
    assert spans == [((5, 6), (10, 11)), (), ((0, 16),), (), ((4, 16),), ()]


def test_pictures_are_marks_with_hashes() -> None:
    document = _read("pictures")
    first, second = document.part("body").blocks
    assert isinstance(first, model.Paragraph)
    assert first.text == "Logo: \ufffc and \ufffc"
    assert len(first.objects) == 2
    assert first.objects[0] != first.objects[1]
    assert isinstance(second, model.Paragraph)
    assert second.objects == (first.objects[0],)


def test_textboxes_become_parts_in_order() -> None:
    document = _read("textboxes")
    assert [part.name for part in document.parts] == [
        "body",
        "header:1",
        "textbox:1",
        "textbox:2",
        "textbox:3",
        "textbox:4",
    ]
    assert _text(document) == ["Body  after", "fallback run"]
    assert _text(document, "textbox:1") == ["Box one", ""]
    assert _text(document, "textbox:2") == ["Box in box"]
    assert _text(document, "textbox:3") == ["Fallback box"]
    assert _text(document, "textbox:4") == ["Header box"]


def test_headers_footers_and_notes() -> None:
    document = _read("headers-footers-notes")
    assert [part.name for part in document.parts] == [
        "body",
        "header:1",
        "footer:1",
        "header:2",
        "footnotes",
        "endnotes",
    ]
    assert _text(document, "header:1") == ["Second header part"]
    assert _text(document, "header:2") == ["First header part"]
    assert _text(document, "footer:1") == ["Footer1"]
    assert _text(document) == ["Text more", "", "Second section"]
    footnotes = document.part("footnotes").blocks
    assert len(footnotes) == 1
    assert isinstance(footnotes[0], model.Section)
    assert footnotes[0].anchor == "footnote:1"
    assert document.anchor("footnote:1").path == ("footnotes", "section", 0)
    assert document.anchor("endnote:1").path == ("endnotes", "section", 0)


def test_run_properties() -> None:
    document = _read("run-properties")
    paragraph = document.part("body").blocks[0]
    assert isinstance(paragraph, model.Paragraph)
    props = [(r.text, r.font, r.size, r.bold, r.italic, r.caps) for r in paragraph.runs]
    assert props == [
        ("plain", None, None, None, None, None),
        ("bold", None, None, True, None, None),
        ("not bold", None, None, False, None, None),
        ("italic", None, None, None, True, None),
        ("not italic", None, None, None, False, None),
        ("caps", None, None, None, None, True),
        ("no caps", None, None, None, None, False),
        ("arial 11", "Arial", "11", None, None, None),
        ("hansi 10.5", "Calibri", "10.5", None, None, None),
        ("arial 11 again", "Arial", "11", None, None, None),
    ]


def test_harmless_drawings_and_ignored_marks() -> None:
    assert _text(_read("harmless-drawings")) == ["line end"]
    assert _text(_read("ignored-marks")) == ["commented text"]


# --------------------------------------------------------------------------
# The real form
# --------------------------------------------------------------------------


def test_the_public_sbl_form_reads() -> None:
    document = docx.read(SBL_FORM.read_bytes())
    names = [part.name for part in document.parts]
    assert names[0] == "body"
    assert names.count("footnotes") == 1
    assert names.count("endnotes") == 1
    assert sum(n.startswith("header:") for n in names) == 9
    assert sum(n.startswith("footer:") for n in names) == 7
    assert sum(n.startswith("textbox:") for n in names) == 1
    assert len(document.part("body").blocks) == 1540
    assert document.anchors == ()  # its sixty content controls are untagged check boxes
    texts = [text for text in _text(document) if text.strip()]
    assert texts[0].startswith("This Loan Agreement")
    assert any(text.startswith("ARTICLE II") for text in texts)
    assert document.part("footnotes").blocks == ()


# --------------------------------------------------------------------------
# Package edges
# --------------------------------------------------------------------------


def test_zip_with_two_entries_reads_second_header_only_once() -> None:
    """A header referenced from two section breaks is one part."""
    document = _read("headers-footers-notes")
    assert sum(part.name.startswith("header:") for part in document.parts) == 2


def test_stray_field_marks_are_tolerated() -> None:
    builder = DocxBuilder()
    builder.document(
        p(
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
            + run("ok")
        )
    )
    assert _text(docx.read(builder.build())) == ["ok"]


def test_build_case_is_deterministic() -> None:
    assert build_case("tables") == build_case("tables")
    archive = zipfile.ZipFile(io.BytesIO(build_case("tables")))
    assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist())


def test_numbering_labels_follow_word() -> None:
    """docx.md §7: every format, shared sequences, restarts, overrides, and no label."""
    document = _read("numbering")
    body = [(p.text, p.label) for p in _paragraphs(document.part("body").blocks)]
    assert body == [
        ("Definitions", "Article 1."),
        ("Terms", "1.1"),
        ("First", "(a)"),
        ("Second", "(b)"),
        ("Deeper", "(i)"),
        ("Interpretation", "1.2"),
        ("First again", "(a)"),
        ("Covenants", "Article 2."),
        ("Restarted", "Article 10."),
        ("Shared sequence", "Article 11."),
        ("Overridden level", "(a)"),
        ("Legal before any parent", "1.01"),
        ("Roman", "I."),
        ("Legal", "1.01"),
        ("Bulleted", "•"),
        ("Undefined level", None),
        ("Unnumbered format", None),
        ("Zero padded", "05)"),
        ("Twenty-seventh letter", "AA"),
        ("Missing abstract", None),
        ("List zero", None),
        ("Unknown list", None),
        ("Undefined placeholder", "1-"),
        ("Unnumbered format with a pattern", "."),
        ("Empty numbering properties", None),
        ("Plain", None),
        ("In a cell", "Article 12."),
    ]
    header = _paragraphs(document.part("header:1").blocks)
    assert [(p.text, p.label) for p in header] == [
        ("Continued in the header", "Article 13.")
    ]


def test_styles_resolve_to_what_the_text_looks_like() -> None:
    """docx.md §4: defaults, theme fonts, table, paragraph and character styles, direct last."""
    document = _read("styles")
    paragraphs = _paragraphs(document.part("body").blocks)
    looks = {p.text: [(r.text, r.resolved) for r in p.runs] for p in paragraphs}
    want = model.Looks
    assert looks["Defaults only"] == [
        ("Defaults only", want(font="Calibri", size="11"))
    ]
    heading = want(font="Calibri Light", size="14", bold=True)
    assert looks["Numbered by its style"] == [("Numbered by its style", heading)]
    assert looks["Second level of the chain"] == [
        (
            "Second level of the chain",
            want(font="Calibri Light", size="14", bold=True, caps=True),
        )
    ]
    assert looks["Not bold"] == [
        ("Not bold", want(font="Calibri Light", size="10", bold=False))
    ]
    assert looks["Plain italic"] == [
        ("Plain ", want(font="Times New Roman", size="11")),
        ("italic", want(font="Times New Roman", size="11", italic=True)),
    ]
    assert looks["Major"] == [("Major", want(font="Calibri Light", size="11"))]
    assert looks["A cycle stops"] == [
        ("A cycle stops", want(font="Calibri", size="11", bold=True, italic=True))
    ]
    assert looks["A missing base stops"] == [
        ("A missing base stops", want(font="Calibri", size="11", bold=False))
    ]
    assert looks["Unknown style"] == [
        ("Unknown style", want(font="Calibri", size="11"))
    ]
    assert looks["In a styled table"] == [
        ("In a styled table", want(font="Times New Roman", size="9", caps=True))
    ]
    assert looks["In a default table"] == [
        ("In a default table", want(font="Calibri", size="11"))
    ]
    direct = {p.text: [(r.font, r.size, r.bold) for r in p.runs] for p in paragraphs}
    assert direct["Numbered by its style"] == [(None, None, None)], (
        "direct looks stay direct"
    )
    assert direct["Major"] == [("Calibri Light", None, None)], (
        "a theme font set by hand is direct"
    )
    labels = {p.text: p.label for p in paragraphs}
    assert labels["Numbered by its style"] == "1."
    assert labels["Cancelled by the paragraph"] is None
    assert labels["Second level of the chain"] == "2."
    assert labels["Not bold"] == "3."
    assert labels["Defaults only"] is None


def test_without_a_styles_part_resolved_looks_equal_direct_ones() -> None:
    document = _read("run-properties")
    for paragraph in _paragraphs(document.part("body").blocks):
        for piece in paragraph.runs:
            assert (piece.resolved or model.Looks()) == model.Looks(
                piece.font, piece.size, piece.bold, piece.italic, piece.caps
            )


PUBLIC_FORMS = (
    "corpus/public/freddie-mac/loan_agreement_sbl.docx",
    "corpus/public/fannie-mae/form_6001nr.docx",
)


@pytest.mark.parametrize(
    ("relative", "labels", "first"),
    [
        (
            PUBLIC_FORMS[0],
            11,
            "4.03",
        ),  # 62 of its 73 numPr are numId 0: clause numbers are literal text
        (
            PUBLIC_FORMS[1],
            866,
            "Article 1",
        ),  # 533 numbered directly; its Article and Section headings through their styles
    ],
)
def test_public_forms_carry_their_direct_numbering_labels(
    relative: str, labels: int, first: str
) -> None:
    repo = Path(__file__).resolve().parents[2]
    document = docx.read((repo / relative).read_bytes())
    found = [
        paragraph.label
        for part in document.parts
        for paragraph in _paragraphs(part.blocks)
        if paragraph.label
    ]
    assert len(found) == labels
    assert found[0] == first


@pytest.mark.parametrize("relative", PUBLIC_FORMS)
def test_public_forms_read_without_refusal(relative: str) -> None:
    """The template survey's two public forms (M2 PR 2.2) read in full."""
    repo = Path(__file__).resolve().parents[2]
    document = docx.read((repo / relative).read_bytes())
    body = next(part for part in document.parts if part.name == "body")
    assert len(body.blocks) > 1000
    footers = [part for part in document.parts if part.name.startswith("footer")]
    assert any(
        paragraph.fields for part in footers for paragraph in _paragraphs(part.blocks)
    ), "footer page numbers are recorded as field spans"


def _paragraphs(blocks: tuple[model.Block, ...]) -> list[model.Paragraph]:
    """Every paragraph under these blocks, through tables and sections."""
    found: list[model.Paragraph] = []
    for block in blocks:
        if isinstance(block, model.Paragraph):
            found.append(block)
        elif isinstance(block, model.Table):
            for row in block.rows:
                for cell in row.cells:
                    found.extend(_paragraphs(cell.blocks))
        else:
            found.extend(_paragraphs(block.blocks))
    return found


def test_a_theme_without_a_minor_font_leaves_that_font_unknown() -> None:
    """docx.md §4: a theme role the theme part does not name resolves to no font."""
    builder = DocxBuilder()
    builder.theme("Calibri Light", None)
    builder.styles(
        '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:asciiTheme="minorHAnsi"/>'
        "</w:rPr></w:rPrDefault></w:docDefaults>"
    )
    builder.document(
        p(run("minor")) + p(run("major", '<w:rFonts w:asciiTheme="majorHAnsi"/>'))
    )
    document = docx.read(builder.build())
    first, second = _paragraphs(document.part("body").blocks)
    assert first.runs[0].resolved is None
    assert second.runs[0].resolved == model.Looks(font="Calibri Light")


def test_a_view_is_accepted_or_original() -> None:
    builder = DocxBuilder()
    builder.document(
        p(run("Keep "), "<w:del><w:r><w:delText>gone</w:delText></w:r></w:del>")
    )
    data = builder.build()
    assert docx.read(data, view="original").parts[0].blocks[0].text == "Keep gone"  # type: ignore[union-attr]
    with pytest.raises(model.ReaderError, match="no view 'final'"):
        docx.read(data, view="final")


def test_a_deleted_field_is_a_field_again_in_the_original_view() -> None:
    builder = DocxBuilder()
    builder.document(
        p(
            "<w:del>"
            '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
            "<w:r><w:delInstrText> PAGE </w:delInstrText></w:r>"
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            "<w:r><w:delText>3</w:delText></w:r>"
            '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
            "</w:del>"
        )
    )
    data = builder.build()
    original = docx.read(data, view="original").parts[0].blocks[0]
    accepted = docx.read(data).parts[0].blocks[0]
    assert isinstance(original, model.Paragraph)
    assert isinstance(accepted, model.Paragraph)
    assert (original.text, len(original.fields)) == ("3", 1)
    assert accepted.text == ""


#: The openly licensed standard agreements (M6 PR 6.0, D-L), as their publishers ship them.
FORMS = REPO / "corpus" / "public"


@pytest.mark.parametrize(
    "path",
    sorted(
        p
        for publisher in ("common-paper", "bonterms")
        for p in (FORMS / publisher).glob("*/*.docx")
    ),
    ids=lambda p: f"{p.parent.parent.name}/{p.parent.name}/{p.name}",
)
def test_every_licensed_form_in_word_reads(path: Path) -> None:
    document = docx.read(path.read_bytes())
    assert document.parts[0].blocks
    assert model.from_json(model.to_json(document)) == document
