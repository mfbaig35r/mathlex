"""The kernel package imports and reports its version."""

import mathlex_kernel
from mathlex_kernel.__main__ import main


def test_version_is_set() -> None:
    assert mathlex_kernel.__version__ == "0.0.1"


def test_cli_reports_version() -> None:
    assert main(["--version"]) == 0


def test_cli_is_not_yet_implemented() -> None:
    assert main([]) == 2
