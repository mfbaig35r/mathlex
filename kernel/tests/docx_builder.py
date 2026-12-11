"""Builds small, deterministic .docx packages from WordprocessingML fragments.

For tests and vectors only. No python-docx: the point is to control every
byte, including the constructs Word emits that libraries hide.
"""

from __future__ import annotations

import io
import zipfile

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC_NS = "http://schemas.openxmlformats.org/drawingml/2006/picture"
WPS_NS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
V_NS = "urn:schemas-microsoft-com:vml"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
PKG_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

NAMESPACES = (
    f'xmlns:w="{W_NS}" xmlns:r="{R_NS}" xmlns:mc="{MC_NS}" xmlns:wp="{WP_NS}" '
    f'xmlns:a="{A_NS}" xmlns:pic="{PIC_NS}" xmlns:wps="{WPS_NS}" xmlns:v="{V_NS}" '
    f'xmlns:m="{M_NS}" xmlns:c="{C_NS}"'
)
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


class DocxBuilder:
    """Accumulates parts and relationships, then zips them in a fixed order."""

    def __init__(self) -> None:
        self.parts: dict[str, bytes] = {}
        self.rels: dict[str, list[tuple[str, str, str, bool]]] = {}
        self._next_id = 1
        self.rel("", "officeDocument", "word/document.xml")

    def rel(self, part: str, kind: str, target: str, *, external: bool = False) -> str:
        rid = f"rId{self._next_id}"
        self._next_id += 1
        self.rels.setdefault(part, []).append((rid, kind, target, external))
        return rid

    def part(self, name: str, data: bytes) -> None:
        self.parts[name] = data

    def xml_part(self, name: str, root: str, inner: str) -> None:
        self.part(
            name,
            (
                f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:{root} {NAMESPACES}>{inner}</w:{root}>'
            ).encode(),
        )

    def document(self, body: str) -> None:
        self.xml_part("word/document.xml", "document", f"<w:body>{body}</w:body>")

    def header(self, inner: str) -> str:
        n = sum(1 for name in self.parts if name.startswith("word/header")) + 1
        name = f"word/header{n}.xml"
        self.xml_part(name, "hdr", inner)
        return self.rel("word/document.xml", "header", f"header{n}.xml")

    def footer(self, inner: str) -> str:
        n = sum(1 for name in self.parts if name.startswith("word/footer")) + 1
        name = f"word/footer{n}.xml"
        self.xml_part(name, "ftr", inner)
        return self.rel("word/document.xml", "footer", f"footer{n}.xml")

    def numbering(self, inner: str) -> None:
        self.xml_part("word/numbering.xml", "numbering", inner)
        self.rel("word/document.xml", "numbering", "numbering.xml")

    def styles(self, inner: str) -> None:
        self.xml_part("word/styles.xml", "styles", inner)
        self.rel("word/document.xml", "styles", "styles.xml")

    def theme(self, major: str, minor: str | None) -> None:
        """A theme part naming the major font and, unless ``minor`` is None, the minor one."""
        fonts = f'<a:majorFont><a:latin typeface="{major}"/></a:majorFont>'
        if minor is not None:
            fonts += f'<a:minorFont><a:latin typeface="{minor}"/></a:minorFont>'
        self.part(
            "word/theme/theme1.xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                f'<a:theme xmlns:a="{A_NS}" name="Office"><a:themeElements>'
                f'<a:fontScheme name="Office">{fonts}</a:fontScheme>'
                "</a:themeElements></a:theme>"
            ).encode(),
        )
        self.rel("word/document.xml", "theme", "theme/theme1.xml")

    def notes(self, kind: str, inner: str) -> None:
        self.xml_part(f"word/{kind}.xml", kind, inner)
        self.rel("word/document.xml", kind, f"{kind}.xml")

    def image(
        self, data: bytes, part: str = "word/document.xml", name: str = "image1.png"
    ) -> str:
        self.part(f"word/media/{name}", data)
        return self.rel(part, "image", f"media/{name}")

    def build(self) -> bytes:
        files: dict[str, bytes] = dict(self.parts)
        files["[Content_Types].xml"] = _content_types(files)
        for part, entries in self.rels.items():
            folder, _, base = part.rpartition("/")
            rel_name = f"{folder + '/' if folder else ''}_rels/{base}.rels"
            files[rel_name] = _rels_xml(entries)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(files):
                info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3  # zipfile writes the host OS here; pin it so bytes match on Windows
                info.external_attr = 0
                archive.writestr(info, files[name])
        return buffer.getvalue()


def _content_types(files: dict[str, bytes]) -> bytes:
    overrides = []
    for name in sorted(files):
        if name.startswith("word/theme/"):
            overrides.append(
                f'<Override PartName="/{name}" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
            )
        elif name.endswith(".xml") and name.startswith("word/"):
            kind = name.removeprefix("word/").removesuffix(".xml").rstrip("0123456789")
            overrides.append(
                f'<Override PartName="/{name}" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml"/>'
            )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        + "".join(overrides)
        + "</Types>"
    ).encode()


def _rels_xml(entries: list[tuple[str, str, str, bool]]) -> bytes:
    items = "".join(
        f'<Relationship Id="{rid}" Type="{REL}{kind}" Target="{target}"'
        + (' TargetMode="External"' if external else "")
        + "/>"
        for rid, kind, target, external in entries
    )
    return (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{PKG_NS}">{items}</Relationships>'
    ).encode()


# -- fragments -----------------------------------------------------------------


def t(text: str) -> str:
    return f'<w:t xml:space="preserve">{text}</w:t>'


def r(*children: str, rpr: str = "") -> str:
    return f"<w:r>{f'<w:rPr>{rpr}</w:rPr>' if rpr else ''}{''.join(children)}</w:r>"


def run(text: str, rpr: str = "") -> str:
    return r(t(text), rpr=rpr)


def p(*children: str, ppr: str = "") -> str:
    return f"<w:p>{f'<w:pPr>{ppr}</w:pPr>' if ppr else ''}{''.join(children)}</w:p>"


def sdt(tag: str | None, *children: str) -> str:
    props = (
        f'<w:sdtPr><w:tag w:val="{tag}"/><w:id w:val="1"/></w:sdtPr>'
        if tag
        else '<w:sdtPr><w:id w:val="1"/></w:sdtPr>'
    )
    return f"<w:sdt>{props}<w:sdtContent>{''.join(children)}</w:sdtContent></w:sdt>"


def tbl(*rows: str) -> str:
    return f"<w:tbl><w:tblPr/><w:tblGrid/>{''.join(rows)}</w:tbl>"


def tr(*cells: str) -> str:
    return f"<w:tr><w:trPr/>{''.join(cells)}</w:tr>"


def tc(*blocks: str) -> str:
    return f"<w:tc><w:tcPr/>{''.join(blocks)}</w:tc>"


def field(instr: str, *result: str) -> str:
    return (
        r('<w:fldChar w:fldCharType="begin"/>')
        + r(f'<w:instrText xml:space="preserve">{instr}</w:instrText>')
        + r('<w:fldChar w:fldCharType="separate"/>')
        + "".join(result)
        + r('<w:fldChar w:fldCharType="end"/>')
    )


def drawing_image(rid: str) -> str:
    return (
        '<w:drawing><wp:inline><a:graphic><a:graphicData uri="'
        + PIC_NS
        + '"><pic:pic><pic:blipFill>'
        f'<a:blip r:embed="{rid}"/></pic:blipFill></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing>'
    )


def drawing_textbox(*blocks: str) -> str:
    return (
        '<w:drawing><wp:anchor><a:graphic><a:graphicData uri="'
        + WPS_NS
        + '"><wps:wsp><wps:txbx>'
        f"<w:txbxContent>{''.join(blocks)}</w:txbxContent></wps:txbx></wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing>"
    )


def alternate(choice: str, fallback: str) -> str:
    return f'<mc:AlternateContent><mc:Choice Requires="wps">{choice}</mc:Choice><mc:Fallback>{fallback}</mc:Fallback></mc:AlternateContent>'


def pict_textbox(*blocks: str) -> str:
    return f"<w:pict><v:shape><v:textbox><w:txbxContent>{''.join(blocks)}</w:txbxContent></v:textbox></v:shape></w:pict>"


def pict_image(rid: str) -> str:
    return f'<w:pict><v:shape><v:imagedata r:id="{rid}"/></v:shape></w:pict>'
