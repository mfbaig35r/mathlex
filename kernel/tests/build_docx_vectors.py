"""Builds the docx reader vectors in ``conformance/vectors/readers/docx/`` (docx.md §8).

Each case is a small package built from WordprocessingML fragments. The
expected document is produced by the reference reader and reviewed by hand;
``test_docx_reader.py`` asserts the points that matter and fails if the
committed files differ from a fresh build.
"""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

from docx_builder import (
    DocxBuilder,
    alternate,
    drawing_image,
    drawing_textbox,
    field,
    p,
    pict_image,
    pict_textbox,
    r,
    run,
    sdt,
    t,
    tbl,
    tc,
    tr,
)

from mathlex_kernel.core import model
from mathlex_kernel.readers import docx

VECTORS = (
    Path(__file__).resolve().parents[2] / "conformance" / "vectors" / "readers" / "docx"
)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def _paragraphs_and_runs(b: DocxBuilder) -> None:
    b.document(
        p(
            run("Hello, "),
            run("world"),
            r(t("")),
            run("!"),
            ppr='<w:pStyle w:val="Body"/><w:ind w:left="720"/>',
        )
        + p(run("a"), run("b", rpr="<w:b/>"), run("c", rpr="<w:b/>"), run("d"))
        + p(
            r(
                t("tab"),
                "<w:tab/>",
                t("br"),
                '<w:br w:type="page"/>',
                t("cr"),
                "<w:cr/>",
                "<w:noBreakHyphen/>",
                "<w:softHyphen/>",
                '<w:sym w:font="Wingdings" w:char="F0A8"/>',
                "<w:ptab/>",
            )
        )
        + p()
        + p(run("  spaces kept  "))
    )


def _inline_controls(b: DocxBuilder) -> None:
    b.document(
        p(
            run("Dear "),
            sdt("party_a", run("Northwind Holdings LLC")),
            run(", "),
            sdt(None, run("untagged")),
            run(" end"),
        )
        + p(sdt("outer", run("A"), sdt("inner", run("B")), run("C")))
        + p(
            '<w:hyperlink r:id="rId99">' + run("link") + "</w:hyperlink>",
            "<w:smartTag>" + run(" smart") + "</w:smartTag>",
            "<w:customXml>" + run(" custom") + "</w:customXml>",
            '<w:fldSimple w:instr=" PAGE ">' + run(" 7") + "</w:fldSimple>",
        )
    )


def _block_controls(b: DocxBuilder) -> None:
    b.document(
        p(run("before"))
        + sdt(
            "riders",
            p(run("Rider one")),
            sdt("rider_a", p(run("Nested"))),
            tbl(tr(tc(p(run("cell"))))),
            p(run("Rider two")),
        )
        + sdt(None, p(run("spliced one")), p(run("spliced two")))
        + tbl(tr(tc(p(run("x")))))
        + "<w:customXml>"
        + p(run("wrapped"))
        + "</w:customXml>"
        + p(run("after"))
    )


def _tables(b: DocxBuilder) -> None:
    b.document(
        tbl(
            tr(tc(p(run("r0c0"))), tc(p(run("r0c1")))),
            sdt("repeat_rows", tr(tc(p(run("r1c0")))), tr(tc(p(run("r2c0"))))),
            tr(
                sdt("cell_ctl", tc(p(run("r3c0")))),
                tc(tbl(tr(tc(p(run("nested"))))), p(run("after nested"))),
            ),
            sdt(None, tr(tc(p(run("r4c0"))))),
            "<w:customXml>"
            + tr("<w:customXml>" + tc(p(run("r5c0"))) + "</w:customXml>")
            + "</w:customXml>",
        )
        + p(run("after table"))
    )


def _fields(b: DocxBuilder) -> None:
    b.document(
        p(
            run("Page "),
            field(" PAGE ", run("3")),
            run(" of "),
            field(" NUMPAGES ", run("9")),
        )
        + p(
            run("Before"),
            r('<w:fldChar w:fldCharType="begin"/>'),
            r('<w:instrText xml:space="preserve"> DATE </w:instrText>'),
            r('<w:fldChar w:fldCharType="end"/>'),
            run("After"),
        )
        + p(field(" IF ", run("outer "), field(" REF x ", run("inner")), run(" tail")))
        + p(r('<w:instrText xml:space="preserve"> stray </w:instrText>'), run("ok"))
        + p(
            run("See "),
            '<w:fldSimple w:instr=" REF _Ref1 \\h ">'
            + run("Section 3.02")
            + "</w:fldSimple>",
            run("."),
        )
        + p(field(" DATE ", run("")), run("empty result"))
    )


def _smart_tags(b: DocxBuilder) -> None:
    b.document(
        p(
            run("Offices in "),
            '<w:smartTag w:uri="urn:schemas-microsoft-com:office:smarttags" w:element="City">'
            '<w:smartTagPr><w:attr w:name="ProductID" w:val="x"/></w:smartTagPr>'
            + run("Springfield")
            + "</w:smartTag>"
            + run(", ")
            + '<w:smartTag w:uri="urn:schemas-microsoft-com:office:smarttags" w:element="State">'
            + run("Illinois")
            + "</w:smartTag>"
            + run("."),
        )
    )


def _pictures(b: DocxBuilder) -> None:
    rid1 = b.image(PNG, name="image1.png")
    rid2 = b.image(PNG + b"\x01", name="image2.png")
    b.document(
        p(run("Logo: "), r(drawing_image(rid1)), run(" and "), r(pict_image(rid2)))
        + p(r(alternate("<w:drawing/>", pict_image(rid1))))
    )


def _textboxes(b: DocxBuilder) -> None:
    b.header(p(run("Header text"), r(drawing_textbox(p(run("Header box"))))))
    b.document(
        p(
            run("Body "),
            r(
                drawing_textbox(
                    p(run("Box one")), p(r(drawing_textbox(p(run("Box in box")))))
                )
            ),
            run(" after"),
        )
        + p(
            alternate("<w:r/>", run("fallback run")),
            r(
                alternate(
                    "<w:drawing><wp:anchor/></w:drawing>",
                    pict_textbox(p(run("Fallback box"))),
                )
            ),
        )
        + '<w:sectPr><w:headerReference w:type="default" r:id="'
        + b.rels["word/document.xml"][-1][0]
        + '"/></w:sectPr>'
    )


def _headers_footers_notes(b: DocxBuilder) -> None:
    h1 = b.header(p(run("First header part")))
    h2 = b.header(p(run("Second header part")))
    f1 = b.footer(p(run("Footer"), field(" PAGE ", run("1"))))
    b.notes(
        "footnotes",
        '<w:footnote w:type="separator" w:id="-1">'
        + p(r("<w:separator/>"))
        + "</w:footnote>"
        + '<w:footnote w:type="continuationSeparator" w:id="0">'
        + p(r("<w:continuationSeparator/>"))
        + "</w:footnote>"
        + '<w:footnote w:id="1">'
        + p(r("<w:footnoteRef/>"), run(" The note."))
        + "</w:footnote>",
    )
    b.notes(
        "endnotes",
        '<w:endnote w:type="separator" w:id="-1">'
        + p(r("<w:separator/>"))
        + "</w:endnote>"
        + '<w:endnote w:id="1">'
        + p(run("End note."))
        + "</w:endnote>",
    )
    b.document(
        p(
            run("Text"),
            r('<w:footnoteReference w:id="1"/>'),
            run(" more"),
            r('<w:endnoteReference w:id="1"/>'),
        )
        + p(
            ppr=f'<w:sectPr><w:headerReference w:type="default" r:id="{h2}"/><w:footerReference w:type="default" r:id="{f1}"/></w:sectPr>'
        )
        + p(run("Second section"))
        + f'<w:sectPr><w:headerReference w:type="default" r:id="{h1}"/><w:headerReference w:type="first" r:id="{h2}"/><w:footerReference w:type="default" r:id="{f1}"/></w:sectPr>'
    )


def _run_properties(b: DocxBuilder) -> None:
    b.document(
        p(
            run("plain"),
            run("bold", rpr="<w:b/>"),
            run("not bold", rpr='<w:b w:val="0"/>'),
            run("italic", rpr='<w:i w:val="true"/>'),
            run("not italic", rpr='<w:i w:val="false"/>'),
            run("caps", rpr='<w:caps w:val="on"/>'),
            run("no caps", rpr='<w:caps w:val="off"/>'),
            run("arial 11", rpr='<w:rFonts w:ascii="Arial"/><w:sz w:val="22"/>'),
            run("hansi 10.5", rpr='<w:rFonts w:hAnsi="Calibri"/><w:sz w:val="21"/>'),
            run("arial 11 again", rpr='<w:rFonts w:ascii="Arial"/><w:sz w:val="22"/>'),
        )
    )


def _harmless_drawings(b: DocxBuilder) -> None:
    b.document(
        p(
            run("line"),
            r(
                '<w:drawing><wp:inline><a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"><wps:wsp/></a:graphicData></a:graphic></wp:inline></w:drawing>'
            ),
            r("<w:pict><v:line/></w:pict>"),
            run(" end"),
        )
    )


def _ignored_marks(b: DocxBuilder) -> None:
    b.document(
        '<w:bookmarkStart w:id="0" w:name="_GoBack"/>'
        + p(
            '<w:commentRangeStart w:id="1"/>',
            run("commented"),
            '<w:commentRangeEnd w:id="1"/>',
            r('<w:commentReference w:id="1"/>'),
            '<w:proofErr w:type="spellStart"/>',
            r("<w:lastRenderedPageBreak/>", t(" text")),
            '<w:bookmarkEnd w:id="0"/>',
        )
    )


def _error(body: str) -> Callable[[DocxBuilder], None]:
    def build(b: DocxBuilder) -> None:
        b.document(body)

    return build


def _comment_in_control(b: DocxBuilder) -> None:
    b.document(
        p(
            sdt(
                "x",
                '<w:commentRangeStart w:id="1"/>',
                run("c"),
                '<w:commentRangeEnd w:id="1"/>',
            )
        )
    )


def _duplicate_anchor(b: DocxBuilder) -> None:
    b.header(p(sdt("same", run("in header"))))
    b.document(
        p(sdt("same", run("in body")))
        + '<w:sectPr><w:headerReference w:type="default" r:id="'
        + b.rels["word/document.xml"][-1][0]
        + '"/></w:sectPr>'
    )


def _external_image(b: DocxBuilder) -> None:
    rid = b.rel("word/document.xml", "image", "http://example.com/x.png", external=True)
    b.document(p(r(drawing_image(rid))))


def _dtd(b: DocxBuilder) -> None:
    b.document(p(run("x")))
    b.part(
        "word/document.xml",
        b'<?xml version="1.0"?><!DOCTYPE w [<!ENTITY e "x">]>'
        + b.parts["word/document.xml"].split(b"\n", 1)[1],
    )


def _bad_xml(b: DocxBuilder) -> None:
    b.document(p(run("x")))
    b.part("word/document.xml", b.parts["word/document.xml"][:-5])


def _no_main_part(b: DocxBuilder) -> None:
    b.document(p(run("x")))
    b.rels[""] = [("rId1", "styles", "word/styles.xml", False)]


def _deep_nesting(b: DocxBuilder) -> None:
    b.document("<w:customXml>" * 260 + p(run("deep")) + "</w:customXml>" * 260)


def _no_body(b: DocxBuilder) -> None:
    b.xml_part("word/document.xml", "document", "")


CASES: dict[str, tuple[Callable[[DocxBuilder], None], str | None]] = {
    "paragraphs-and-runs": (_paragraphs_and_runs, None),
    "inline-controls": (_inline_controls, None),
    "block-controls": (_block_controls, None),
    "tables": (_tables, None),
    "fields": (_fields, None),
    "smart-tags": (_smart_tags, None),
    "pictures": (_pictures, None),
    "textboxes": (_textboxes, None),
    "headers-footers-notes": (_headers_footers_notes, None),
    "run-properties": (_run_properties, None),
    "harmless-drawings": (_harmless_drawings, None),
    "ignored-marks": (_ignored_marks, None),
    "tracked-insertion": (
        _error(p("<w:ins>" + run("new") + "</w:ins>")),
        "tracked_changes",
    ),
    "tracked-property-change": (
        _error(p(r(t("x"), rpr="<w:rPrChange/>"))),
        "tracked_changes",
    ),
    "alt-chunk": (_error('<w:altChunk r:id="rId9"/>'), "alt_chunk"),
    "comment-in-control": (_comment_in_control, "comment_in_control"),
    "math": (_error(p("<m:oMathPara><m:oMath/></m:oMathPara>")), "unsupported_element"),
    "unsupported-run-child": (_error(p(r("<w:object/>"))), "unsupported_element"),
    "unsupported-block": (_error("<w:subDoc/>"), "unsupported_element"),
    "unsupported-in-paragraph": (_error(p("<w:subDoc/>")), "unsupported_element"),
    "unsupported-in-table": (_error(tbl("<w:p/>")), "unsupported_element"),
    "unsupported-in-row": (_error(tbl(tr("<w:p/>"))), "unsupported_element"),
    "chart-drawing": (
        _error(
            p(
                r(
                    '<w:drawing><wp:inline><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart/></a:graphicData></a:graphic></wp:inline></w:drawing>'
                )
            )
        ),
        "unsupported_drawing",
    ),
    "alternate-without-fallback": (
        _error(
            p(
                r(
                    '<mc:AlternateContent><mc:Choice Requires="wps"/></mc:AlternateContent>'
                )
            )
        ),
        "unsupported_element",
    ),
    "duplicate-anchor": (_duplicate_anchor, "duplicate_anchor"),
    "missing-image-relationship": (
        _error(p(r(drawing_image("rId404")))),
        "relationship",
    ),
    "external-image": (_external_image, "relationship"),
    "dtd": (_dtd, "dtd"),
    "bad-xml": (_bad_xml, "xml"),
    "no-main-part": (_no_main_part, "missing_part"),
    "deep-nesting": (_deep_nesting, "nesting"),
    "no-body": (_no_body, "xml"),
}


def build_case(name: str) -> bytes:
    builder = DocxBuilder()
    CASES[name][0](builder)
    return builder.build()


def build(root: Path) -> None:
    """Write every case under ``root``, replacing what is there."""
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    for name, (_, error) in CASES.items():
        data = build_case(name)
        (root / f"{name}.docx").write_bytes(data)
        expected: dict[str, object]
        if error is None:
            expected = {"document": model.to_json(docx.read(data))}
        else:
            try:
                docx.read(data)
            except model.ReaderError as failure:
                if failure.code != error:
                    raise AssertionError(
                        f"{name}: expected {error}, got {failure.code}"
                    ) from failure
            else:
                raise AssertionError(f"{name}: expected refusal {error}, but it read")
            expected = {"error": error}
        (root / f"{name}.json").write_bytes(
            (json.dumps(expected, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        )
    (root / "not-a-zip.docx").write_bytes(b"This is not a zip archive.\n")
    (root / "not-a-zip.json").write_bytes(b'{\n  "error": "not_zip"\n}\n')


def main() -> int:
    build(VECTORS)
    sys.stdout.write(f"wrote {len(CASES) + 1} docx vectors to {VECTORS}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
