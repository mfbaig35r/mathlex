"""The xlsx reader (readers/xlsx.md): vectors and targeted assertions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from build_xlsx_vectors import CASES, VECTORS, build

from mathlex_kernel.core import model
from mathlex_kernel.readers import xlsx

NAMES = sorted(path.stem for path in VECTORS.glob("*.xlsx"))


def _expected(name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((VECTORS / f"{name}.json").read_text("utf-8"))
    return loaded


def _read(name: str) -> model.Document:
    return xlsx.read((VECTORS / f"{name}.xlsx").read_bytes())


@pytest.mark.parametrize("name", NAMES)
def test_vector(name: str) -> None:
    expected = _expected(name)
    data = (VECTORS / f"{name}.xlsx").read_bytes()
    if "error" in expected:
        with pytest.raises(model.ReaderError) as info:
            xlsx.read(data)
        assert info.value.code == expected["error"]
    else:
        assert model.to_json(xlsx.read(data)) == expected["document"]


def test_committed_vectors_match_a_fresh_build(tmp_path: Path) -> None:
    build(tmp_path)
    fresh = {q.name: q.read_bytes() for q in tmp_path.iterdir()}
    committed = {q.name: q.read_bytes() for q in VECTORS.iterdir()}
    assert fresh.keys() == committed.keys()
    assert [k for k in fresh if fresh[k] != committed[k]] == []


def test_every_case_is_covered_by_a_vector() -> None:
    assert set(NAMES) == set(CASES) | {"not-a-zip"}


def test_values_are_raw_and_typed() -> None:
    document = _read("values")
    assert document.parts == ()
    assert document.reader == "xlsx"
    cells = document.sheet("Terms").cells
    assert cells["A1"] == model.CellValue("Term")
    assert cells["B1"] == model.CellValue("3")
    assert cells["C1"] == model.CellValue(True)
    assert cells["D1"] == model.CellValue("inline text")
    assert cells["E1"] == model.CellValue("text result")
    assert cells["F1"] == model.CellValue(None)
    assert cells["G1"] == model.CellValue("0.00001")
    assert cells["H1"] == model.CellValue("0.045000000000000002")
    assert cells["I1"] == model.CellValue("-12.50")
    assert cells["J1"] == model.CellValue(False)
    assert cells["K1"] == model.CellValue("2026-12-09")
    assert cells["L1"] == model.CellValue("1")
    assert cells["A2"] == model.CellValue("Northwind Holdings LLC")
    assert document.sheet("Terms").epoch == "1900"


def test_rich_and_phonetic_shared_strings() -> None:
    cells = _read("rich-strings").sheet("S").cells
    assert cells["A1"].value == "Rich text"
    assert cells["B1"].value == "plain"
    assert cells["C1"].value == ""


def test_formulas_cached_values_shared_groups_and_errors() -> None:
    cells = _read("formulas").sheet("Calc").cells
    assert cells["B1"] == model.CellValue("36", "A1*12")
    assert cells["C1"] == model.CellValue(None, "A1*2")
    assert cells["D1"] == model.CellValue("6", "A1*2")
    assert cells["D2"] == model.CellValue("8", "A1*2")
    assert cells["D3"] == model.CellValue("10", "A1*2")
    assert cells["E2"] == model.CellValue(None, "A2/0", "#DIV/0!")
    assert cells["E3"] == model.CellValue(None, "")
    assert cells["F3"] == model.CellValue("1", "SUM(A1:A3)")
    assert cells["A4"] == model.CellValue(None, None, "#N/A")


def test_sheets_in_order_and_chartsheets_skipped() -> None:
    document = _read("two-sheets-and-chartsheet")
    assert [sheet.name for sheet in document.sheets] == ["Terms", "Rent Roll"]
    assert document.sheet("Rent Roll").cells["A1"].value == "Unit"
    with pytest.raises(LookupError):
        document.sheet("Chart")


def test_epoch_1904() -> None:
    assert _read("date1904").sheet("Dates").epoch == "1904"


def test_defined_names_become_cell_anchors() -> None:
    document = _read("defined-names")
    assert [a.name for a in document.anchors] == [
        "name:LoanAmount",
        "name:FirstUnit",
        "name:Rent Roll!Local",
    ]
    assert document.anchor("name:LoanAmount").path == ("sheet", "Terms", "B4")
    assert document.anchor("name:FirstUnit").path == ("sheet", "Rent Roll", "A1")
    located = model.locate(document, document.anchor("name:LoanAmount").path)
    assert located == model.CellValue("4250000")


def test_model_json_round_trips_sheets() -> None:
    document = _read("formulas")
    assert model.from_json(model.to_json(document)) == document
