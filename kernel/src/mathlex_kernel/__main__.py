"""``mathlex-check BUNDLE``: the kernel's verdict for one bundle, as canonical JSON.

Exit status 0 when a verdict was emitted (whatever its statuses say), 1 when the
bundle did not load (the failures are emitted instead), 2 on bad usage.
"""

import sys
from pathlib import Path

from mathlex_kernel.check import check
from mathlex_kernel.core import canonical


def main(argv: list[str] | None = None) -> int:
    """Run ``mathlex-check``. Returns the process exit code."""
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0].startswith("-"):
        sys.stderr.write("usage: mathlex-check BUNDLE\n")
        return 2
    result = check(Path(args[0]))
    if result.verdict is None:
        failures = [failure.to_json() for failure in result.failures]
        sys.stdout.buffer.write(canonical.dumps({"failures": failures}) + b"\n")
        return 1
    sys.stdout.buffer.write(result.canonical + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
