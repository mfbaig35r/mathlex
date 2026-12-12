"""Automatic numbering: the label Word computes for a numbered paragraph (``readers/docx.md`` section 7).

``numbering.xml`` defines abstract lists (levels with a format, a pattern and a
start) and concrete lists that point at one and may override its levels. The
label of a paragraph is the pattern with each ``%n`` replaced by the current
count of level ``n``, formatted. Counts belong to the abstract list, so concrete
lists that share one continue its sequence; a concrete list's start override
restarts a level the first time that list is used at it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from mathlex_kernel.core.model import ReaderError
from mathlex_kernel.core.opc import Package

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
LEVELS = 9
FORMATS = frozenset(
    {
        "decimal",
        "decimalZero",
        "lowerLetter",
        "upperLetter",
        "lowerRoman",
        "upperRoman",
        "bullet",
        "none",
    }
)
ROMAN = (
    (1000, "m"),
    (900, "cm"),
    (500, "d"),
    (400, "cd"),
    (100, "c"),
    (90, "xc"),
    (50, "l"),
    (40, "xl"),
    (10, "x"),
    (9, "ix"),
    (5, "v"),
    (4, "iv"),
    (1, "i"),
)


@dataclass(frozen=True)
class Level:
    format: str
    text: str
    start: int
    legal: bool


@dataclass(frozen=True)
class List:
    abstract: str
    #: Level index -> the level definition this list substitutes for the abstract one.
    levels: dict[int, Level]
    #: Level index -> the count this list restarts that level at.
    starts: dict[int, int]


@dataclass
class Numbering:
    """The definitions, and the running counts, of one document."""

    abstracts: dict[str, dict[int, Level]] = field(default_factory=dict)
    lists: dict[str, List] = field(default_factory=dict)
    counts: dict[str, list[int | None]] = field(default_factory=dict)
    restarted: set[tuple[str, int]] = field(default_factory=set)

    @classmethod
    def read(cls, package: Package, main: str) -> Numbering:
        """The numbering part the main part relates to; empty when there is none."""
        numbering = cls()
        for part in package.related(main, "numbering")[:1]:
            root = package.xml(part)
            for abstract in root.iter(W + "abstractNum"):
                numbering.abstracts[abstract.get(W + "abstractNumId", "")] = dict(
                    _levels(abstract)
                )
            for concrete in root.iter(W + "num"):
                link = concrete.find(W + "abstractNumId")
                levels: dict[int, Level] = {}
                starts: dict[int, int] = {}
                for override in concrete.iter(W + "lvlOverride"):
                    index = int(override.get(W + "ilvl", "0"))
                    start = override.find(W + "startOverride")
                    if start is not None:
                        starts[index] = int(start.get(W + "val", "1"))
                    levels.update(dict(_levels(override)))
                numbering.lists[concrete.get(W + "numId", "")] = List(
                    "" if link is None else link.get(W + "val", ""), levels, starts
                )
        return numbering

    def label(self, list_id: str, index: int) -> str | None:
        """The label of the next paragraph numbered at level ``index`` of list ``list_id``,
        counting it; ``None`` when the list or level is not defined."""
        concrete = self.lists.get(list_id)
        if concrete is None or concrete.abstract not in self.abstracts:
            return None
        levels = {**self.abstracts[concrete.abstract], **concrete.levels}
        level = levels.get(index)
        if level is None:
            return None
        counts = self.counts.setdefault(concrete.abstract, [None] * LEVELS)
        if index in concrete.starts and (list_id, index) not in self.restarted:
            self.restarted.add((list_id, index))
            counts[index] = concrete.starts[index] - 1
        current = counts[index]
        counts[index] = level.start if current is None else current + 1
        for deeper in range(index + 1, LEVELS):
            counts[deeper] = None
        return _render(level, levels, counts) or None


def _levels(element: ET.Element) -> list[tuple[int, Level]]:
    out: list[tuple[int, Level]] = []
    for level in element.findall(W + "lvl"):
        format_ = _value(level, "numFmt", "decimal")
        if format_ not in FORMATS:
            raise ReaderError(
                "unsupported_numbering",
                f"numbering format {format_!r} is not supported",
            )
        out.append(
            (
                int(level.get(W + "ilvl", "0")),
                Level(
                    format_,
                    _value(level, "lvlText", ""),
                    int(_value(level, "start", "1")),
                    level.find(W + "isLgl") is not None,
                ),
            )
        )
    return out


def _value(level: ET.Element, name: str, default: str) -> str:
    child = level.find(W + name)
    return default if child is None else child.get(W + "val", default)


def _render(level: Level, levels: dict[int, Level], counts: list[int | None]) -> str:
    if level.format == "bullet":
        return level.text
    out = level.text
    for index in range(LEVELS - 1, -1, -1):
        hole = f"%{index + 1}"
        if hole not in out:
            continue
        shown = levels.get(index)
        count = counts[index]
        if shown is None:
            number = ""
        else:
            value = shown.start if count is None else count
            arabic = shown.format in ("decimal", "decimalZero")
            number = _format(
                "decimal" if level.legal and not arabic else shown.format, value
            )
        out = out.replace(hole, number)
    return out


def _format(format_: str, value: int) -> str:
    if format_ == "decimal":
        return str(value)
    if format_ == "decimalZero":
        return f"{value:02d}"
    if format_ in ("lowerLetter", "upperLetter"):
        letter = chr(ord("a") + (value - 1) % 26) * ((value - 1) // 26 + 1)
        return letter.upper() if format_ == "upperLetter" else letter
    if format_ in ("lowerRoman", "upperRoman"):
        roman = ""
        for weight, numeral in ROMAN:
            while value >= weight:
                roman += numeral
                value -= weight
        return roman.upper() if format_ == "upperRoman" else roman
    return ""
