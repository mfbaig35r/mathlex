"""The committed corpus inputs are exactly what ``build_corpus.py`` writes."""

from __future__ import annotations

from pathlib import Path

from build_corpus import EXAMPLE, SYNTHETIC, build, build_library

EXPECTED = "expected_verdict.json"


def _files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file() and p.name != EXPECTED
    }


def test_committed_cases_match_a_fresh_build(tmp_path: Path) -> None:
    build(tmp_path)
    fresh = _files(tmp_path)
    committed = _files(SYNTHETIC)
    assert fresh.keys() == committed.keys()
    differing = [k for k in fresh if fresh[k] != committed[k]]
    assert differing == [], "committed corpus inputs differ from a fresh build"


def test_committed_library_matches_a_fresh_build(tmp_path: Path) -> None:
    build_library(tmp_path)
    for relative in (
        "types/lease_summary/form.docx",
        "types/lease_summary/form_spec.json",
        "types/lease_summary/definition.json",
        "sets/closing_set/definition.json",
    ):
        assert (tmp_path / relative).read_bytes() == (
            EXAMPLE / relative
        ).read_bytes(), relative


def test_every_case_has_an_expected_verdict() -> None:
    cases = [p for p in SYNTHETIC.iterdir() if (p / "case.json").is_file()]
    assert len(cases) >= 40
    missing = [p.name for p in cases if not (p / EXPECTED).is_file()]
    assert missing == []
