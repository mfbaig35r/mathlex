"""The kernel imports only the standard library and itself (ADR 0001)."""

from pathlib import Path

from guards import rules

KERNEL = Path(__file__).resolve().parents[2] / "src" / "mathlex_kernel"


def test_kernel_is_stdlib_only() -> None:
    assert rules.stdlib_only(KERNEL) == []


def test_planted_third_party_import_fails(tmp_path: Path) -> None:
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "bad.py").write_text(
        "import json\nimport pydantic\nfrom mathlex_kernel.core import model\n"
    )
    found = rules.stdlib_only(tmp_path)
    assert [str(v) for v in found] == [
        "core/bad.py:2: imports 'pydantic', which is outside the standard library"
    ]


def test_relative_imports_resolve_inside_the_kernel(tmp_path: Path) -> None:
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "a.py").write_text("from . import b\nfrom .b import c\n")
    assert rules.stdlib_only(tmp_path) == []
