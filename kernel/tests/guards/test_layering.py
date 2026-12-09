"""core never imports readers; readers import nothing but the model (ADR 0001)."""

from pathlib import Path

from guards import rules

KERNEL = Path(__file__).resolve().parents[2] / "src" / "mathlex_kernel"


def _plant(root: Path, rel: str, source: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source)


def test_kernel_layering_is_clean() -> None:
    assert rules.layering(KERNEL) == []


def test_core_importing_a_reader_fails(tmp_path: Path) -> None:
    _plant(tmp_path, "core/check.py", "from mathlex_kernel.readers import docx\n")
    found = rules.layering(tmp_path)
    assert [str(v) for v in found] == [
        "core/check.py:1: core imports 'mathlex_kernel.readers.docx' (a reader)"
    ]


def test_core_importing_a_reader_relatively_fails(tmp_path: Path) -> None:
    _plant(tmp_path, "core/check.py", "from ..readers import docx\n")
    assert len(rules.layering(tmp_path)) == 1


def test_reader_importing_another_reader_fails(tmp_path: Path) -> None:
    _plant(tmp_path, "readers/docx.py", "from mathlex_kernel.readers import xlsx\n")
    found = rules.layering(tmp_path)
    assert [str(v) for v in found] == [
        "readers/docx.py:1: reader imports 'mathlex_kernel.readers.xlsx' "
        "(another reader)"
    ]


def test_reader_importing_its_own_package_is_fine(tmp_path: Path) -> None:
    _plant(tmp_path, "readers/docx/__init__.py", "from .parts import body\n")
    _plant(tmp_path, "readers/docx/parts.py", "from mathlex_kernel.core import model\n")
    assert rules.layering(tmp_path) == []


def test_reader_importing_core_checks_fails(tmp_path: Path) -> None:
    _plant(tmp_path, "readers/text.py", "from mathlex_kernel.core import verdict\n")
    found = rules.layering(tmp_path)
    assert len(found) == 1
    assert "readers may import only" in found[0].message


def test_reader_importing_the_model_is_fine(tmp_path: Path) -> None:
    _plant(
        tmp_path,
        "readers/text.py",
        "from mathlex_kernel.core.model import Document\n"
        "from mathlex_kernel.core import model\n",
    )
    assert rules.layering(tmp_path) == []
