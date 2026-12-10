"""The kernel package imports, and ``mathlex-check`` emits a verdict or the failures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from build_verdict_vectors import VECTORS

import mathlex_kernel
from mathlex_kernel.__main__ import main


def test_version_is_set() -> None:
    assert mathlex_kernel.__version__ == "0.0.1"


def test_check_emits_the_vector_verdict(
    capfdbinary: pytest.CaptureFixture[bytes],
) -> None:
    assert main([str(VECTORS / "clean")]) == 0
    out = capfdbinary.readouterr().out
    assert out == (VECTORS / "clean" / "verdict.json").read_bytes() + b"\n"


def test_check_emits_failures_when_the_bundle_does_not_load(
    tmp_path: Path, capfdbinary: pytest.CaptureFixture[bytes]
) -> None:
    assert main([str(tmp_path)]) == 1
    failures = json.loads(capfdbinary.readouterr().out)["failures"]
    assert [f["code"] for f in failures] == ["core.bundle.missing_bundle"]


@pytest.mark.parametrize("argv", [[], ["--version"], ["a", "b"]])
def test_bad_usage(argv: list[str], capfd: pytest.CaptureFixture[str]) -> None:
    assert main(argv) == 2
    assert "usage" in capfd.readouterr().err
