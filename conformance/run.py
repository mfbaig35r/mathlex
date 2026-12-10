"""Run any kernel over every bundle under a directory and compare verdict bytes.

Standard library only; the kernel is a subprocess, so it may be written in any
language. See ``conformance/README.md``.

    python conformance/run.py --kernel "python -m mathlex_kernel" conformance/vectors/verdict
    python conformance/run.py --kernel "<command>" --expected expected_verdict.json <bundles dir>
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from pathlib import Path


def bundles(root: Path, expected_name: str) -> list[Path]:
    """Every directory under ``root`` holding a ``bundle.json`` and an expected verdict."""
    return sorted(
        p
        for p in root.iterdir()
        if (p / "bundle.json").is_file() and (p / expected_name).is_file()
    )


def first_difference(a: bytes, b: bytes) -> int:
    for index, (x, y) in enumerate(zip(a, b, strict=False)):
        if x != y:
            return index
    return min(len(a), len(b))


def run(kernel: list[str], root: Path, expected_name: str) -> list[str]:
    """The differences, one line each; empty when every verdict matched."""
    problems: list[str] = []
    for bundle in bundles(root, expected_name):
        expected = (bundle / expected_name).read_bytes().rstrip(b"\n")
        completed = subprocess.run(  # noqa: S603 - the kernel command is the user's
            [*kernel, str(bundle)], capture_output=True, check=False
        )
        actual = completed.stdout.rstrip(b"\n")
        if completed.returncode != 0:
            problems.append(
                f"{bundle.name}: kernel exited {completed.returncode}: "
                f"{completed.stderr.decode('utf-8', 'replace').strip()[:200]}"
            )
        elif actual != expected:
            at = first_difference(actual, expected)
            problems.append(
                f"{bundle.name}: verdict differs at byte {at} "
                f"(kernel {len(actual)} bytes, expected {len(expected)})"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="conformance/run.py",
        description="Compare a kernel's verdicts with the expected bytes.",
    )
    parser.add_argument(
        "--kernel",
        required=True,
        help="the kernel command (split like a shell; on Windows backslashes are kept); "
        "it gets one argument, the bundle directory",
    )
    parser.add_argument(
        "--expected",
        default="verdict.json",
        help="the expected verdict's file name beside each bundle (default verdict.json)",
    )
    parser.add_argument("root", type=Path, help="a directory of bundle directories")
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        sys.stderr.write(f"{args.root} is not a directory\n")
        return 2
    found = bundles(args.root, args.expected)
    if not found:
        sys.stderr.write(f"{args.root} holds no bundle with a {args.expected}\n")
        return 2
    problems = run(
        shlex.split(args.kernel, posix=os.name != "nt"), args.root, args.expected
    )
    for line in problems:
        sys.stdout.write(f"DIFF {line}\n")
    sys.stdout.write(f"{len(found) - len(problems)} of {len(found)} verdicts match\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
