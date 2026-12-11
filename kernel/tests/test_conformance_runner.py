"""The conformance runner agrees with the reference kernel, and reports what differs."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RUNNER = REPO / "conformance" / "run.py"
VERDICTS = REPO / "conformance" / "vectors" / "verdict"
CORPUS = REPO / "conformance" / "vectors" / "corpus"
#: Forward slashes so the command splits the same way on every operating system.
KERNEL = f"{Path(sys.executable).as_posix()} -m mathlex_kernel"


def _run(*args: str) -> tuple[int, str, str]:
    completed = subprocess.run(  # noqa: S603 - a fixed argv of our own files
        [sys.executable, str(RUNNER), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode, completed.stdout, completed.stderr


def test_the_reference_kernel_passes_every_verdict_vector() -> None:
    code, out, err = _run("--kernel", KERNEL, str(VERDICTS))
    assert code == 0, (out, err)
    assert out.endswith("verdicts match\n")
    assert "DIFF" not in out
    assert out.split(" of ")[0] == str(len(list(VERDICTS.iterdir())))


def test_the_reference_kernel_passes_every_corpus_vector() -> None:
    code, out, err = _run("--kernel", KERNEL, str(CORPUS))
    assert code == 0, (out, err)
    assert "DIFF" not in out
    assert out.split(" of ")[0] == str(len(list(CORPUS.iterdir())))
    assert len(list(CORPUS.iterdir())) >= 40


def test_a_changed_expectation_is_reported_with_its_offset(tmp_path: Path) -> None:
    case = tmp_path / "clean"
    shutil.copytree(VERDICTS / "clean", case)
    expected = case / "verdict.json"
    data = expected.read_bytes()
    expected.write_bytes(data[:10] + b"X" + data[11:])
    code, out, err = _run("--kernel", KERNEL, str(tmp_path))
    assert code == 1, err
    assert "DIFF clean: verdict differs at byte 10" in out
    assert out.endswith("0 of 1 verdicts match\n")


def test_a_kernel_that_fails_is_reported(tmp_path: Path) -> None:
    shutil.copytree(VERDICTS / "clean", tmp_path / "clean")
    (tmp_path / "clean" / "bundle.json").write_bytes(b"{")
    code, out, err = _run("--kernel", KERNEL, str(tmp_path))
    assert code == 1, err
    assert "kernel exited 1" in out


def test_usage_errors(tmp_path: Path) -> None:
    code, _, err = _run("--kernel", KERNEL, str(tmp_path / "nowhere"))
    assert code == 2
    assert "is not a directory" in err
    code, _, err = _run("--kernel", KERNEL, str(tmp_path))
    assert code == 2
    assert "holds no bundle" in err
