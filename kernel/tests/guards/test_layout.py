"""The kernel has the two layers ADR 0001 names, and nothing else at top level.

The real guards (standard library only, layering, budgets, purity, vocabulary,
coverage, repository hygiene) arrive in M0 PR 0.3. This one only pins the
layout they rely on.
"""

from pathlib import Path

KERNEL_SRC = Path(__file__).resolve().parents[2] / "src" / "mathlex_kernel"


def test_kernel_has_exactly_core_and_readers() -> None:
    packages = sorted(
        p.name for p in KERNEL_SRC.iterdir() if p.is_dir() and p.name != "__pycache__"
    )
    assert packages == ["core", "readers"]
