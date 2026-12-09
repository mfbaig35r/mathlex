"""Opening a .docx package safely: zip limits, XML without DTDs, relationships.

Everything here is about bytes and XML, nothing about documents. The content
walker in ``content.py`` asks this module for parsed parts and relationship
targets and never touches the zip itself.
"""

from __future__ import annotations

import io
import posixpath
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree as ET

from mathlex_kernel.core.model import ReaderError

MAX_ENTRIES = 4096
MAX_PART_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_DEPTH = 256

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
V = "{urn:schemas-microsoft-com:vml}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"
REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


@dataclass(frozen=True)
class Relationship:
    kind: str
    target: str
    external: bool


class Package:
    """A .docx zip with the limits and refusals of ``readers/docx.md`` section 1."""

    def __init__(self, data: bytes) -> None:
        try:
            self._zip = zipfile.ZipFile(io.BytesIO(data))
            infos = self._zip.infolist()
        except zipfile.BadZipFile as error:
            raise ReaderError("not_zip", "not a zip archive") from error
        if len(infos) > MAX_ENTRIES:
            raise ReaderError(
                "too_large", f"{len(infos)} entries is over {MAX_ENTRIES}"
            )
        if sum(info.file_size for info in infos) > MAX_TOTAL_BYTES:
            raise ReaderError(
                "too_large", f"uncompressed size is over {MAX_TOTAL_BYTES}"
            )
        self._names = {info.filename for info in infos}
        self._rels: dict[str, dict[str, Relationship]] = {}

    def has(self, name: str) -> bool:
        return name in self._names

    def read(self, name: str) -> bytes:
        """A part's bytes, within the per-part limit."""
        if name not in self._names:
            raise ReaderError("missing_part", f"the package has no part {name!r}")
        if self._zip.getinfo(name).file_size > MAX_PART_BYTES:
            raise ReaderError(
                "too_large", f"part {name!r} is over {MAX_PART_BYTES} bytes"
            )
        try:
            # zipfile stops at the declared size, so the check above bounds the read.
            return self._zip.read(name)
        except (RuntimeError, zipfile.BadZipFile, NotImplementedError) as error:
            raise ReaderError(
                "unsupported", f"part {name!r} cannot be read: {error}"
            ) from error

    def xml(self, name: str) -> ET.Element:
        """A part parsed as XML: no DTD, no entity declarations, bounded depth."""
        data = self.read(name)
        if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
            raise ReaderError("dtd", f"part {name!r} declares a DTD or entities")
        try:
            root = ET.fromstring(data)  # noqa: S314  (DTD and entities refused above)
        except ET.ParseError as error:
            raise ReaderError(
                "xml", f"part {name!r} is not well-formed XML: {error}"
            ) from error
        _check_depth(root, name)
        return root

    def rels(self, part: str) -> dict[str, Relationship]:
        """The relationships of a part, by id, with targets resolved to package paths."""
        if part in self._rels:
            return self._rels[part]
        folder, base = posixpath.split(part)
        name = posixpath.join(folder, "_rels", base + ".rels")
        found: dict[str, Relationship] = {}
        if self.has(name):
            for element in self.xml(name).iter(PKG + "Relationship"):
                target = element.get("Target", "")
                external = element.get("TargetMode") == "External"
                found[element.get("Id", "")] = Relationship(
                    kind=element.get("Type", "").removeprefix(REL_TYPE),
                    target=target if external else _resolve(part, target),
                    external=external,
                )
        self._rels[part] = found
        return found

    def main_part(self) -> str:
        """The main document part, from the package relationships."""
        for relationship in self.rels("").values():
            if relationship.kind == "officeDocument":
                return relationship.target
        raise ReaderError("missing_part", "no main document part")

    def related(self, part: str, kind: str) -> list[str]:
        """Targets of a part's relationships of one kind, in relationship-file order."""
        return [r.target for r in self.rels(part).values() if r.kind == kind]

    def target(self, part: str, rid: str) -> str:
        """The package path a relationship id points at; external targets are refused."""
        relationship = self.rels(part).get(rid)
        if relationship is None:
            raise ReaderError(
                "relationship", f"part {part!r} has no relationship {rid!r}"
            )
        if relationship.external:
            raise ReaderError(
                "relationship", f"relationship {rid!r} points outside the package"
            )
        return relationship.target


def _resolve(source: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(source), target))


def _check_depth(root: ET.Element, name: str) -> None:
    stack: list[tuple[ET.Element, int]] = [(root, 1)]
    while stack:
        element, depth = stack.pop()
        if depth > MAX_DEPTH:
            raise ReaderError("nesting", f"part {name!r} nests deeper than {MAX_DEPTH}")
        stack.extend((child, depth + 1) for child in element)


def split(tag: str) -> tuple[str, str]:
    """A qualified tag as ``("{namespace}", "local")``."""
    if tag.startswith("{"):
        namespace, _, local = tag.partition("}")
        return namespace + "}", local
    return "", tag
