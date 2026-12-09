"""Each kernel component stays within its line budget (ADR 0001).

The counts are also written to the GitHub job summary when one is available,
so every PR shows how much budget is left.
"""

import os
from pathlib import Path

from guards import rules

KERNEL = Path(__file__).resolve().parents[2] / "src" / "mathlex_kernel"


def test_counted_lines_skip_blank_comment_and_docstring_lines() -> None:
    source = '''"""Module docstring.

Two lines long.
"""

# a comment
x = 1


def f() -> int:
    """Function docstring."""
    return 1  # trailing comments do not make a line free
'''
    assert rules.counted_lines(source) == 3


def test_kernel_is_within_budget() -> None:
    counts, found = rules.budgets(KERNEL)
    _write_summary(counts)
    assert found == []
    assert set(counts) <= set(rules.BUDGETS)


def test_component_over_budget_fails(tmp_path: Path) -> None:
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "big.py").write_text("x = 1\n" * 5)
    _, found = rules.budgets(tmp_path, limits={"core": 4})
    assert [str(v) for v in found] == ["core:0: 5 lines, over its budget of 4"]


def test_reader_without_a_budget_fails(tmp_path: Path) -> None:
    (tmp_path / "readers").mkdir()
    (tmp_path / "readers" / "pdf.py").write_text("x = 1\n")
    _, found = rules.budgets(tmp_path)
    assert [str(v) for v in found] == [
        "readers/pdf:0: 1 lines and no budget; budgets are set by ADR"
    ]


def test_top_level_glue_counts_against_core(tmp_path: Path) -> None:
    (tmp_path / "__init__.py").write_text("x = 1\n")
    (tmp_path / "readers").mkdir()
    (tmp_path / "readers" / "__init__.py").write_text("y = 2\n")
    (tmp_path / "readers" / "docx.py").write_text("z = 3\n")
    counts, _ = rules.budgets(tmp_path)
    assert counts == {"core": 2, "readers/docx": 1}


def _write_summary(counts: dict[str, int]) -> None:
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary:
        return
    lines = [
        "### Kernel budgets",
        "",
        "| Component | Lines | Budget | Left |",
        "|---|---|---|---|",
    ]
    for component, limit in rules.BUDGETS.items():
        used = counts.get(component, 0)
        lines.append(f"| `{component}` | {used} | {limit} | {limit - used} |")
    with Path(summary).open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n\n")
