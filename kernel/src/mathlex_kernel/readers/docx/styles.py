"""Style resolution: the looks a run has once its styles are applied (``readers/docx.md`` section 4).

``styles.xml`` holds the document defaults and the styles, each of which may be
based on another. A run's resolved looks start from the defaults, then take
what the table style sets (for runs in a table), then the paragraph style and
the styles it is based on, then the character style and its bases, then the
run's own formatting; at every step a property that is set wins. The theme
part names the fonts a style refers to by role rather than by name. Paragraph
styles may also number their paragraphs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from mathlex_kernel.core.model import Looks
from mathlex_kernel.core.opc import Package

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


@dataclass(frozen=True)
class Style:
    kind: str
    based_on: str | None
    looks: Looks
    #: (list id, level) when the style numbers its paragraphs.
    numbering: tuple[str, int] | None


@dataclass
class Styles:
    """The definitions of one document, and the resolution over them."""

    defaults: Looks = field(default_factory=Looks)
    styles: dict[str, Style] = field(default_factory=dict)
    #: Style kind -> the id of the style that applies when none is named.
    default_ids: dict[str, str] = field(default_factory=dict)
    #: Theme font role (``major``, ``minor``) -> typeface.
    theme: dict[str, str] = field(default_factory=dict)

    @classmethod
    def read(cls, package: Package, main: str) -> Styles:
        """The styles and theme parts the main part relates to; empty when there are none."""
        styles = cls()
        for part in package.related(main, "theme")[:1]:
            root = package.xml(part)
            for role in ("major", "minor"):
                latin = root.find(f".//{A}{role}Font/{A}latin")
                if latin is not None:
                    styles.theme[role] = latin.get("typeface", "")
        for part in package.related(main, "styles")[:1]:
            root = package.xml(part)
            styles.defaults = looks_of(
                root.find(f"{W}docDefaults/{W}rPrDefault/{W}rPr"), styles.theme
            )
            for element in root.iter(W + "style"):
                style_id = element.get(W + "styleId", "")
                kind = element.get(W + "type", "paragraph")
                based_on = element.find(W + "basedOn")
                styles.styles[style_id] = Style(
                    kind,
                    None if based_on is None else based_on.get(W + "val"),
                    looks_of(element.find(W + "rPr"), styles.theme),
                    _numbering(element.find(f"{W}pPr/{W}numPr")),
                )
                if element.get(W + "default") in ("1", "true", "on"):
                    styles.default_ids[kind] = style_id
        return styles

    def chain(self, style_id: str | None, kind: str) -> list[Style]:
        """The style and what it is based on, root first; the kind's default when none is named."""
        out: list[Style] = []
        seen: set[str] = set()
        current = self.default_ids.get(kind) if style_id is None else style_id
        while current is not None and current not in seen:
            seen.add(current)
            style = self.styles.get(current)
            if style is None:
                break
            out.append(style)
            current = style.based_on
        out.reverse()
        return out

    def resolve(
        self,
        paragraph_style: str | None,
        run_style: str | None,
        table_style: str | None,
        direct: Looks,
    ) -> Looks:
        """A run's looks with every applicable style applied, nearest last."""
        looks = self.defaults
        for style in (
            *([] if table_style is None else self.chain(table_style, "table")),
            *self.chain(paragraph_style, "paragraph"),
            *self.chain(run_style, "character"),
        ):
            looks = _over(looks, style.looks)
        return _over(looks, direct)

    def paragraph_numbering(
        self, paragraph_style: str | None
    ) -> tuple[str, int] | None:
        """The numbering the nearest paragraph style in the chain sets, if any."""
        for style in reversed(self.chain(paragraph_style, "paragraph")):
            if style.numbering is not None:
                return style.numbering
        return None


def looks_of(properties: ET.Element | None, theme: dict[str, str]) -> Looks:
    """The run properties an ``rPr`` sets, theme fonts named by role resolved through ``theme``."""
    if properties is None:
        return Looks()
    fonts = properties.find(W + "rFonts")
    size = properties.find(W + "sz")
    half_points = None if size is None else size.get(W + "val")
    return Looks(
        font=None if fonts is None else _font(fonts, theme),
        size=None if half_points is None else _points(half_points),
        bold=_toggle(properties, "b"),
        italic=_toggle(properties, "i"),
        caps=_toggle(properties, "caps"),
    )


def _font(fonts: ET.Element, theme: dict[str, str]) -> str | None:
    named = fonts.get(W + "ascii", fonts.get(W + "hAnsi"))
    if named is not None:
        return named
    role = fonts.get(W + "asciiTheme", fonts.get(W + "hAnsiTheme"))
    if role is None:
        return None
    return theme.get("major" if role.startswith("major") else "minor")


def _toggle(properties: ET.Element, name: str) -> bool | None:
    element = properties.find(W + name)
    if element is None:
        return None
    return element.get(W + "val", "true") not in ("0", "false", "off")


def _points(half_points: str) -> str:
    value = int(half_points)
    return str(value // 2) if value % 2 == 0 else f"{value // 2}.5"


def _numbering(numbering: ET.Element | None) -> tuple[str, int] | None:
    if numbering is None:
        return None
    list_id = numbering.find(W + "numId")
    level = numbering.find(W + "ilvl")
    return (
        "" if list_id is None else list_id.get(W + "val", ""),
        0 if level is None else int(level.get(W + "val", "0")),
    )


def _over(base: Looks, top: Looks) -> Looks:
    """``base`` with every property ``top`` sets."""
    return Looks(
        font=base.font if top.font is None else top.font,
        size=base.size if top.size is None else top.size,
        bold=base.bold if top.bold is None else top.bold,
        italic=base.italic if top.italic is None else top.italic,
        caps=base.caps if top.caps is None else top.caps,
    )
