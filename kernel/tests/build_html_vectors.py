"""Builds ``conformance/vectors/readers/html/vectors.json`` (readers/html.md §8).

Each case is an input and the section of the specification it exercises; the
expected document is what the reader makes, reviewed by hand when a case is added
or changed. ``test_html_reader`` checks the committed file against the reader.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mathlex_kernel.core import model
from mathlex_kernel.readers import html

OUT = (
    Path(__file__).resolve().parents[2]
    / "conformance"
    / "vectors"
    / "readers"
    / "html"
    / "vectors.json"
)
NBSP = chr(0xA0)

CASES: list[tuple[str, str | bytes]] = [
    # §1 accepted input
    ("empty input", ""),
    ("byte-order mark removed", b"\xef\xbb\xbf<p>x</p>"),
    ("not UTF-8", b"<p>\xe9</p>"),
    ("CRLF and CR are line feeds", "<pre>a\r\nb\rc</pre>"),
    ("a control character is refused", "<p>a\x01b</p>"),
    ("the object mark is refused", "<p>a" + chr(0xFFFC) + "</p>"),
    (
        "character references decoded",
        "<p>&amp; &lt;&gt; &#8220;x&#x201D; &copy; &copy legacy, &#150; as 1252</p>",
    ),
    (
        "a reference to a control character decodes to nothing",
        "<p>a&#1;b&#x7F;c&#xFFFF;d</p>",
    ),
    (
        "a reference to nul or beyond Unicode decodes to U+FFFD",
        "<p>a&#0;b&#x110000;c&#xD800;d</p>",
    ),
    ("a reference to a form feed is a space", "<p>a&#12;b</p>"),
    ("a reference to a carriage return is refused", "<p>a&#13;b</p>"),
    ("a reference to the object mark is refused", "<p>a&#xFFFC;b</p>"),
    ("tags read in any case", "<P>One<BR>two</P><DIV>three</DIV>"),
    (
        "comments and doctype are not text",
        "<!DOCTYPE html><!-- note --><p>a<!-- b -->c</p>",
    ),
    # §2 what is not read
    (
        "head, script, style, template, noscript skipped",
        "<head><title>T</title></head><style>p{}</style><script>x()</script>"
        "<template><p>t</p></template><noscript>n</noscript><p>shown</p>",
    ),
    (
        "display none in any case and spacing is skipped",
        "<div style='color:red; DISPLAY :  None'>gone</div><p style='display:none!important'>gone</p><p>kept</p>",
    ),
    (
        "the hidden attribute is skipped",
        "<p hidden>gone</p><span hidden>gone</span>kept",
    ),
    (
        "an id in hidden content is not read",
        "<div hidden><p id=a>x</p></div><p id=a>y</p>",
    ),
    ("an image is not text", "<p>before <img src='x.png' alt='logo'> after</p>"),
    ("an iframe is refused", "<p>a</p><iframe src='x'></iframe>"),
    ("an svg is refused", "<svg><text>1</text></svg>"),
    ("a form control is refused", "<p>Name <input value='x'></p>"),
    (
        "a refused element in a table is refused",
        "<table><object></object><tr><td>a</td></tr></table>",
    ),
    ("white text is refused", "<p>a <font style='COLOR : #FFF'>b</font></p>"),
    (
        "white text by rgb is refused",
        "<div style='color: rgb(255, 255, 255)'><p>x</p></div>",
    ),
    ("tiny text is refused", "<span style='font-size:1pt'>layer</span>"),
    ("tiny text without a unit is refused", "<span style='font-size: .5'>layer</span>"),
    (
        "a hidden text layer over page images is refused",
        "<img src='p1.jpg'><div><font size=1 style='font-size:1pt;color:white'>AGREEMENT</font></div>",
    ),
    (
        "invisible styles with no text are allowed",
        "<div style='border-top: 1pt solid; font-size: 1pt'>&nbsp;</div><p style='color:white'> </p><p>x</p>",
    ),
    (
        "other colours and sizes are read",
        "<p style='color:#fffffe; background-color:white; font-size:2pt'>a</p><p style='font-size:1em'>b</p>",
    ),
    # §3 blocks
    (
        "block elements make paragraphs",
        "<p>one</p><div>two</div><blockquote>three</blockquote><center>four</center>",
    ),
    (
        "inline text joins one paragraph",
        "lead <b>bold</b> <i>it</i><font size=2>alic</font> tail",
    ),
    (
        "a paragraph of spaces and no-break spaces is not a block",
        "<p> </p><p>&nbsp;&nbsp;</p><div>\n\t</div><p>x</p>",
    ),
    ("no-break spaces are kept", "<p>Section&nbsp;1.05</p>"),
    (
        "zero-width spaces are removed, written or referenced",
        "<p>Sec" + chr(0x200B) + "tion&#8203; 1.05&#xFEFF;" + chr(0xFEFF) + "</p>",
    ),
    (
        "a tiny spacer of zero-width spaces is not text",
        "<div style='font-size:1pt'>&#8203;</div><p style='font-size: 0pt'>"
        + chr(0x200B)
        + "</p><p>x</p>",
    ),
    ("zero-width joiners are kept", "<p>a" + chr(0x200C) + "b" + chr(0x200D) + "c</p>"),
    ("headings carry their style", "<h1>One</h1><h3>Three</h3><h6>Six</h6>"),
    (
        "lists",
        "<ul><li>a</li><li>b<ol><li>c</li></ol></li></ul><dl><dt>t</dt><dd>d</dd></dl>",
    ),
    (
        "a table and its cells",
        "<table><tr><th>Term</th><td>Amount</td></tr><tr><td>Loan</td><td>$1</td></tr></table>",
    ),
    (
        "cells hold paragraphs and nested tables",
        "<table><tr><td><p>a</p><p>b</p></td><td><table><tr><td>in</td></tr></table></td></tr></table>",
    ),
    (
        "table groups are transparent, col ignored, caption before",
        "<table><caption>Fees</caption><colgroup><col></colgroup><thead><tr><th>h</th></tr></thead>"
        "<tbody><tr><td>b</td></tr></tbody><tfoot><tr><td>f</td></tr></tfoot></table>",
    ),
    (
        "rowspan and colspan are not applied",
        "<table><tr><td rowspan=2 colspan=2>a</td><td>b</td></tr><tr><td>c</td></tr></table>",
    ),
    (
        "an empty cell is a cell with no blocks",
        "<table><tr><td></td><td>&nbsp;</td><td>x</td></tr></table>",
    ),
    ("text outside a cell is refused", "<table>loose<tr><td>a</td></tr></table>"),
    (
        "no-break spaces outside a cell are allowed",
        "<table>&nbsp;<tr>&nbsp;<td>a</td></tr><span>&nbsp;</span></table>",
    ),
    (
        "text outside a cell in a row is refused",
        "<table><tr>loose<td>a</td></tr></table>",
    ),
    (
        "an element showing text outside a cell is refused",
        "<table><tr><td>a</td></tr><span>loose</span></table>",
    ),
    (
        "hidden or empty elements outside cells are allowed",
        "<table><span hidden>x</span><div style='display:none'>y</div><b></b><tr><td>a</td><td hidden>b</td></tr></table>",
    ),
    (
        "a block element with an id is a section",
        "<div id=art-1><h2>Article 1</h2><p>Text.</p></div><p>after</p>",
    ),
    ("sections nest", "<div id=a><div id=b><p>x</p></div><p>y</p></div>"),
    ("a table with an id is a section", "<table id=fees><tr><td>a</td></tr></table>"),
    ("an empty section", "<div id=empty></div><p>x</p>"),
    (
        "omitted end tags",
        "<p>a<p>b<div>c</div><ul><li>x<li>y</ul><dl><dt>t<dd>d<dt>u</dl>"
        "<table><tr><td>1<td>2<tr><td>3</table>",
    ),
    ("a stray end tag is ignored", "<p>a</span></div>b</p>"),
    (
        "a p does not end across a table cell",
        "<p>out<table><tr><td><p>in</p></td></tr></table>tail",
    ),
    ("self-closing syntax", "<p>a<br/>b</p><div/>c<hr/>d"),
    # §4 text
    ("spaces collapse and trim", "<p>  a \n\t b   <b> c </b>  </p>"),
    ("a form feed is a space", "<p>a\fb</p><pre>c\fd</pre>"),
    ("line breaks and the spaces beside them", "<p>a <br> b<br><br>c</p>"),
    (
        "pre keeps text, without its first line feed",
        "<pre>\n  keep   this\n\tand this  </pre>",
    ),
    ("pre keeps its inline elements' text", "<pre>a  <b> b </b>\nc</pre>"),
    ("pre of only spaces is not a block", "<pre>\n   \n</pre><p>x</p>"),
    # §5 anchors
    ("an inline id is a span", "<p>The <span id=amt>$1,250,000</span> loan.</p>"),
    (
        "a span skips spaces and line breaks at its ends",
        "<p>a<span id=s> b <br></span>c</p>",
    ),
    ("nested spans, outer first", "<p><b id=outer>x <i id=inner>y</i></b> z</p>"),
    ("a bookmark is an empty span", "<p>Section 1<a id=s1></a> text</p>"),
    ("a bookmark in nothing names nothing", "<p><a id=lost></a></p><p>x</p>"),
    (
        "a bookmark in nothing still counts for duplicates",
        "<p><a id=d></a></p><p><a id=d>x</a></p>",
    ),
    (
        "an inline id holding a block is a section",
        "<span id=wrap><p>one</p><p>two</p></span>",
    ),
    (
        "an inline id holding a table is a section",
        "<font id=f><table><tr><td>a</td></tr></table></font>",
    ),
    ("an id in a cell", "<table><tr><td><p id=c>a <b id=d>b</b></p></td></tr></table>"),
    ("a duplicate id is refused", "<b id=a>1</b><i id=a>2</i>"),
    ("an id on body counts but is no anchor", "<body id=top><p>x</p></body>"),
    ("an id on body and again is refused", "<body id=top><p id=top>x</p></body>"),
    # A filing's wrapper tags are unknown elements, read as any other.
    (
        "an EDGAR wrapper is read as unknown elements",
        "<DOCUMENT>\n<TYPE>EX-10.1\n<FILENAME>ex101.htm\n<TEXT>\n<html><body><p>Credit Agreement</p></body></html>\n</TEXT>\n</DOCUMENT>",
    ),
    (
        "inline XBRL's header is hidden",
        "<div style='display:none'><ix:header><ix:hidden>fact</ix:hidden></ix:header></div>"
        "<p>Amount: <ix:nonfraction name='x'>1,250,000</ix:nonfraction></p>",
    ),
]


def case(name: str, source: str | bytes) -> dict[str, Any]:
    entry: dict[str, Any] = {"name": name}
    if isinstance(source, bytes):
        entry["input_hex"] = source.hex()
        data = source
    else:
        entry["input"] = source
        data = source.encode("utf-8")
    try:
        entry["document"] = model.to_json(html.read(data))
    except model.ReaderError as error:
        entry["error"] = error.code
    return entry


def build() -> dict[str, Any]:
    return {"spec": "readers/html.md", "cases": [case(n, s) for n, s in CASES]}


if __name__ == "__main__":  # pragma: no cover
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes((json.dumps(build(), indent=2, ensure_ascii=False) + "\n").encode())
