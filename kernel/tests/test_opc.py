"""The shared OPC container (opc.md): limits, unreadable parts, relationships."""

from __future__ import annotations

import pytest
from docx_builder import DocxBuilder, p, run

from mathlex_kernel.core import model, opc
from mathlex_kernel.readers import docx


def _minimal() -> DocxBuilder:
    builder = DocxBuilder()
    builder.document(p(run("x")))
    return builder


def test_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _minimal().build()
    monkeypatch.setattr(opc, "MAX_ENTRIES", 1)
    with pytest.raises(model.ReaderError, match="entries"):
        docx.read(data)
    monkeypatch.setattr(opc, "MAX_ENTRIES", 4096)
    monkeypatch.setattr(opc, "MAX_TOTAL_BYTES", 10)
    with pytest.raises(model.ReaderError, match="uncompressed"):
        docx.read(data)
    monkeypatch.setattr(opc, "MAX_TOTAL_BYTES", 10**9)
    monkeypatch.setattr(opc, "MAX_PART_BYTES", 10)
    with pytest.raises(model.ReaderError, match="over 10 bytes"):
        docx.read(data)


def test_unreadable_part(monkeypatch: pytest.MonkeyPatch) -> None:
    package = opc.Package(_minimal().build())

    def boom(name: str) -> bytes:
        raise RuntimeError("encrypted")

    monkeypatch.setattr(package._zip, "read", boom)
    with pytest.raises(model.ReaderError) as info:
        package.read("word/document.xml")
    assert info.value.code == "unsupported"


def test_helpers() -> None:
    package = opc.Package(_minimal().build())
    assert package.rels("word/styles.xml") == {}
    assert package.related("word/document.xml", "header") == []
    assert opc.split("plain") == ("", "plain")
    assert opc.split("{ns}local") == ("{ns}", "local")
    with pytest.raises(model.ReaderError) as info:
        package.read("word/nothing.xml")
    assert info.value.code == "missing_part"
    assert package.has("word/document.xml")


def test_absolute_relationship_targets_resolve() -> None:
    builder = _minimal()
    builder.rels[""] = [("rId1", "officeDocument", "/word/document.xml", False)]
    assert docx.read(builder.build()).parts[0].name == "body"
