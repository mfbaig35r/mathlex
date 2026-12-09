"""Command-line entry point for ``mathlex-check``.

The real command arrives in M1 (PR 1.13). Until then it reports the version.
"""

import sys

from mathlex_kernel import __version__


def main(argv: list[str] | None = None) -> int:
    """Run ``mathlex-check``. Returns the process exit code."""
    args = sys.argv[1:] if argv is None else argv
    if args == ["--version"]:
        sys.stdout.write(f"mathlex-check {__version__}\n")
        return 0
    sys.stderr.write("mathlex-check: not yet implemented (M1).\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
