"""The kernel is pure: no network, clock, environment, randomness or files (ADR 0001)."""

from pathlib import Path

import pytest

from guards import rules

KERNEL = Path(__file__).resolve().parents[2] / "src" / "mathlex_kernel"


def _plant(root: Path, rel: str, source: str) -> list[str]:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source)
    return [str(v) for v in rules.purity(root)]


def test_kernel_is_pure() -> None:
    assert rules.purity(KERNEL) == []


@pytest.mark.parametrize(
    "source",
    [
        "import socket\n",
        "import urllib.request\n",
        "from http import client\n",
        "import subprocess\n",
        "import random\n",
        "import secrets\n",
        "import time\n",
        "import shutil\n",
    ],
)
def test_impure_import_fails(tmp_path: Path, source: str) -> None:
    found = _plant(tmp_path, "core/x.py", source)
    assert len(found) == 1
    assert "impure" in found[0]


@pytest.mark.parametrize(
    "source",
    [
        "import os\nx = os.environ['HOME']\n",
        "import os\nx = os.getenv('HOME')\n",
        "import datetime\nx = datetime.datetime.now()\n",
        "from datetime import date\nx = date.today()\n",
    ],
)
def test_clock_or_environment_fails(tmp_path: Path, source: str) -> None:
    found = _plant(tmp_path, "core/x.py", source)
    assert any("clock or env" in v for v in found)


def test_open_outside_bundle_module_fails(tmp_path: Path) -> None:
    found = _plant(tmp_path, "core/check.py", "data = open('x').read()\n")
    assert found == ["core/check.py:1: calls open() outside the bundle module"]


def test_path_read_outside_bundle_module_fails(tmp_path: Path) -> None:
    found = _plant(
        tmp_path,
        "readers/docx.py",
        "from pathlib import Path\nPath('x').read_bytes()\n",
    )
    assert found == [
        "readers/docx.py:2: uses .read_bytes (file access) outside the bundle module"
    ]


def test_bundle_module_may_read_files(tmp_path: Path) -> None:
    found = _plant(
        tmp_path,
        "core/bundle.py",
        "from pathlib import Path\n"
        "def load(p: Path) -> bytes:\n"
        "    with open(p, 'rb') as f:\n"
        "        return f.read() + p.read_bytes()\n",
    )
    assert found == []


def test_bundle_module_still_may_not_use_the_clock(tmp_path: Path) -> None:
    found = _plant(
        tmp_path, "core/bundle.py", "import datetime\nd = datetime.date.today()\n"
    )
    assert found == ["core/bundle.py:2: uses .today (clock or env)"]
