"""The guard rules, as pure functions over a directory tree.

Every rule returns a list of :class:`Violation`. An empty list means clean.
The rules know nothing about pytest, so they can also be run from a script.

Rules and where they come from:

- :func:`stdlib_only`: imports only the standard library and the kernel
  itself (ADR 0001).
- :func:`layering`: ``core`` never imports ``readers``; no reader imports
  another reader; a reader imports nothing from ``core`` except the document
  model (ADR 0001, ADR 0004).
- :func:`budgets`: counted lines per component stay within ADR 0001.
- :func:`purity`: no network, clock, environment, randomness or file access,
  except reading the bundle in the bundle module (ADR 0001).
- :func:`vocabulary`: no legal vocabulary in kernel code (charter §8).
- :func:`crlf`, :func:`large_files`, :func:`provenance`: repository hygiene
  and the no-client-data rule (M0 PR 0.3, charter principle 9).
- :func:`unnamed`: no name this repository must never carry, in any tracked
  file's path or bytes or in any part of a zip (``.docx``, ``.xlsx``) (D1).
"""

from __future__ import annotations

import ast
import hashlib
import io
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile, ZipFile

PACKAGE = "mathlex_kernel"

#: Counted lines allowed per component (ADR 0001). A reader without an entry
#: here has no budget, and that is itself a violation: budgets are set by ADR.
BUDGETS: dict[str, int] = {
    "core": 5500,  # ADR 0001 Amendment 3 (M3); 4,500 under Amendment 2; 4,000 under 1; 2,500 at first
    "readers/docx": 1400,  # ADR 0001 Amendment 3 (M3); 900 at first
    "readers/xlsx": 300,
    "readers/text": 150,
    "readers/html": 600,
}

#: The parts of ``core`` a reader may import: the abstract document model it
#: produces, canonical hashing to address embedded object bytes, and the shared
#: OPC container.
#: Readers never import the checks (ADR 0001).
READER_IMPORTABLE_CORE = frozenset(
    {f"{PACKAGE}.core.model", f"{PACKAGE}.core.canonical", f"{PACKAGE}.core.opc"}
)

#: Modules whose presence in the kernel means it is no longer pure.
IMPURE_MODULES = frozenset(
    {
        "socket",
        "ssl",
        "http",
        "urllib",
        "ftplib",
        "smtplib",
        "subprocess",
        "random",
        "secrets",
        "time",
        "shutil",
        "tempfile",
        "glob",
        "fileinput",
    }
)

#: Attribute names that reach the clock or the environment.
IMPURE_ATTRIBUTES = frozenset({"environ", "getenv", "putenv", "now", "utcnow", "today"})

#: Attribute names that touch the file system. Allowed only in the bundle
#: module, which is where the kernel reads the bundle it was given. Path.replace
#: is not listed because str.replace shares the name; rename covers the intent.
FILE_ATTRIBUTES = frozenset(
    {
        "open",
        "read_text",
        "read_bytes",
        "write_text",
        "write_bytes",
        "unlink",
        "mkdir",
        "rmdir",
        "touch",
        "rename",
        "listdir",
        "scandir",
        "walk",
        "remove",
    }
)
FILE_ACCESS_MODULE = "bundle"

LARGE_FILE_LIMIT = 5 * 1024 * 1024
CORPUS_DIR = "corpus"
PROVENANCE_FILE = "corpus/PROVENANCE.md"


@dataclass(frozen=True, order=True)
class Violation:
    """One rule failure, located well enough to fix."""

    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def python_files(root: Path) -> Iterator[Path]:
    """Every ``.py`` file under ``root``, in a stable order, skipping caches."""
    yield from sorted(p for p in root.rglob("*.py") if "__pycache__" not in p.parts)


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _module_name(path: Path, root: Path, package: str) -> str:
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join([package, *parts])


def _imports(
    tree: ast.AST, importer: str, *, is_package: bool
) -> Iterator[tuple[int, str]]:
    """Yield ``(line, absolute dotted name)`` for everything ``tree`` imports.

    ``from a.b import c`` yields ``a.b.c``, because ``c`` may be a submodule
    and the layering rules care about that. Relative imports are resolved
    against ``importer``; a package's ``__init__`` resolves ``.`` to itself.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                base = (node.module or "").split(".")
            else:
                parts = importer.split(".")
                package = parts if is_package else parts[:-1]
                up = node.level - 1
                base = package[: len(package) - up] if up else package
                if node.module:
                    base = [*base, *node.module.split(".")]
            for alias in node.names:
                yield node.lineno, ".".join([*base, alias.name])


def _component(path: Path, root: Path) -> str:
    """Map a kernel file to the component whose budget it counts against.

    Top-level glue (``__init__``, ``__main__``) and ``readers/__init__`` count
    against ``core``: they are trusted code with nowhere else to go.
    """
    parts = path.relative_to(root).parts
    if parts[0] == "readers" and len(parts) > 1 and parts[1] != "__init__.py":
        name = Path(parts[1]).stem if len(parts) == 2 else parts[1]
        return f"readers/{name}"
    return "core"


def _docstring_ranges(tree: ast.Module) -> list[range]:
    ranges: list[range] = []
    for node in ast.walk(tree):
        if not isinstance(
            node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
        ):
            continue
        body = node.body
        if not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            end = first.end_lineno if first.end_lineno is not None else first.lineno
            ranges.append(range(first.lineno, end + 1))
    return ranges


def counted_lines(source: str) -> int:
    """Lines that count against a budget: not blank, not comment, not docstring."""
    tree = ast.parse(source)
    in_docstring = {n for r in _docstring_ranges(tree) for n in r}
    total = 0
    for number, line in enumerate(source.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or number in in_docstring:
            continue
        total += 1
    return total


def tracked_files(repo: Path) -> list[Path]:
    """Files git tracks in ``repo``, as absolute paths."""
    out = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "-z"],
        check=True,
        capture_output=True,
    ).stdout
    return [repo / name for name in out.decode("utf-8").split("\0") if name]


def _is_binary(data: bytes) -> bool:
    return b"\0" in data[:8192]


# --------------------------------------------------------------------------
# Rules over the kernel package
# --------------------------------------------------------------------------


def stdlib_only(root: Path, package: str = PACKAGE) -> list[Violation]:
    """Every import is from the standard library or the kernel itself."""
    allowed = frozenset(sys.stdlib_module_names) | {package}
    found: list[Violation] = []
    for file in python_files(root):
        tree = ast.parse(file.read_text("utf-8"))
        importer = _module_name(file, root, package)
        for line, module in _imports(
            tree, importer, is_package=file.name == "__init__.py"
        ):
            if module.split(".")[0] not in allowed:
                found.append(
                    Violation(
                        _relative(file, root),
                        line,
                        f"imports {module!r}, which is outside the standard library",
                    )
                )
    return found


def layering(root: Path, package: str = PACKAGE) -> list[Violation]:
    """core never imports readers; readers import only the model from core."""
    found: list[Violation] = []
    readers_prefix = f"{package}.readers."
    core_prefix = f"{package}.core"
    for file in python_files(root):
        rel = file.relative_to(root).parts
        importer = _module_name(file, root, package)
        tree = ast.parse(file.read_text("utf-8"))
        for line, module in _imports(
            tree, importer, is_package=file.name == "__init__.py"
        ):
            if rel[0] == "core" and module.startswith(readers_prefix.rstrip(".")):
                found.append(
                    Violation(
                        _relative(file, root),
                        line,
                        f"core imports {module!r} (a reader)",
                    )
                )
            if rel[0] == "readers" and len(rel) > 1 and rel[1] != "__init__.py":
                this_reader = readers_prefix + Path(rel[1]).stem
                if module.startswith(readers_prefix) and not module.startswith(
                    this_reader
                ):
                    found.append(
                        Violation(
                            _relative(file, root),
                            line,
                            f"reader imports {module!r} (another reader)",
                        )
                    )
                if (
                    module.startswith(core_prefix)
                    and module not in READER_IMPORTABLE_CORE
                    and not any(
                        module.startswith(ok + ".") for ok in READER_IMPORTABLE_CORE
                    )
                ):
                    found.append(
                        Violation(
                            _relative(file, root),
                            line,
                            f"reader imports {module!r}; readers may import only "
                            f"{sorted(READER_IMPORTABLE_CORE)}",
                        )
                    )
    return found


def budgets(
    root: Path, limits: dict[str, int] | None = None
) -> tuple[dict[str, int], list[Violation]]:
    """Counted lines per component, and the components over budget."""
    limits = BUDGETS if limits is None else limits
    counts: dict[str, int] = {}
    for file in python_files(root):
        component = _component(file, root)
        counts[component] = counts.get(component, 0) + counted_lines(
            file.read_text("utf-8")
        )
    found: list[Violation] = []
    for component, count in sorted(counts.items()):
        limit = limits.get(component)
        if limit is None:
            found.append(
                Violation(
                    component, 0, f"{count} lines and no budget; budgets are set by ADR"
                )
            )
        elif count > limit:
            found.append(
                Violation(component, 0, f"{count} lines, over its budget of {limit}")
            )
    return counts, found


def purity(root: Path, package: str = PACKAGE) -> list[Violation]:
    """No network, clock, environment, randomness, or file access outside bundle."""
    found: list[Violation] = []
    for file in python_files(root):
        rel = _relative(file, root)
        is_bundle_module = file.stem == FILE_ACCESS_MODULE
        tree = ast.parse(file.read_text("utf-8"))
        importer = _module_name(file, root, package)
        for line, module in _imports(
            tree, importer, is_package=file.name == "__init__.py"
        ):
            if module.split(".")[0] in IMPURE_MODULES:
                found.append(
                    Violation(rel, line, f"imports {module!r}, which is impure")
                )
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                if node.attr in IMPURE_ATTRIBUTES:
                    found.append(
                        Violation(rel, node.lineno, f"uses .{node.attr} (clock or env)")
                    )
                elif node.attr in FILE_ATTRIBUTES and not is_bundle_module:
                    found.append(
                        Violation(
                            rel,
                            node.lineno,
                            f"uses .{node.attr} (file access) outside the bundle module",
                        )
                    )
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "open"
                and not is_bundle_module
            ):
                found.append(
                    Violation(
                        rel, node.lineno, "calls open() outside the bundle module"
                    )
                )
    return found


def load_vocabulary(path: Path) -> list[str]:
    """Words from a vocabulary file: one per line, ``#`` comments allowed."""
    words: list[str] = []
    for raw in path.read_text("utf-8").splitlines():
        word = raw.split("#", 1)[0].strip().lower()
        if word:
            words.append(word)
    return words


def vocabulary(root: Path, words: list[str]) -> list[Violation]:
    """No legal vocabulary anywhere in kernel source: identifiers, strings, comments."""
    patterns = [(w, re.compile(rf"\b{re.escape(w)}\w*", re.IGNORECASE)) for w in words]
    found: list[Violation] = []
    for file in python_files(root):
        for number, line in enumerate(file.read_text("utf-8").splitlines(), start=1):
            for word, pattern in patterns:
                match = pattern.search(line)
                if match:
                    found.append(
                        Violation(
                            _relative(file, root),
                            number,
                            f"legal vocabulary {match.group(0)!r} (from {word!r}); "
                            "that knowledge belongs in a library package",
                        )
                    )
    return found


# --------------------------------------------------------------------------
# Rules over the repository
# --------------------------------------------------------------------------


def crlf(repo: Path) -> list[Violation]:
    """No CRLF in any tracked text file."""
    found: list[Violation] = []
    for file in tracked_files(repo):
        data = file.read_bytes()
        if _is_binary(data):
            continue
        if b"\r\n" in data:
            line = data.split(b"\r\n", 1)[0].count(b"\n") + 1
            found.append(Violation(_relative(file, repo), line, "CRLF line ending"))
    return found


def large_files(repo: Path, limit: int = LARGE_FILE_LIMIT) -> list[Violation]:
    """No tracked file over the limit, outside the corpus."""
    found: list[Violation] = []
    for file in tracked_files(repo):
        rel = _relative(file, repo)
        if rel.startswith(CORPUS_DIR + "/"):
            continue
        size = file.stat().st_size
        if size > limit:
            found.append(
                Violation(rel, 0, f"{size} bytes, over the {limit}-byte limit")
            )
    return found


def listed_in_provenance(text: str) -> set[str]:
    """Paths named in the first column of PROVENANCE.md's table."""
    listed: set[str] = set()
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        first = line.split("|")[1].strip().strip("`")
        if first and first != "Path" and not set(first) <= {"-", ":"}:
            listed.add(first)
    return listed


def provenance(repo: Path) -> list[Violation]:
    """Every tracked file under corpus/ is listed in corpus/PROVENANCE.md.

    A row whose path ends in ``/`` lists a whole folder: every file beneath it
    shares that kind and source (a generated case, for instance).
    """
    manifest = repo / PROVENANCE_FILE
    corpus = [
        f
        for f in tracked_files(repo)
        if _relative(f, repo).startswith(CORPUS_DIR + "/") and f != manifest
    ]
    if not corpus:
        return []
    if not manifest.exists():
        return [Violation(PROVENANCE_FILE, 0, "missing, but corpus/ has files")]
    listed = listed_in_provenance(manifest.read_text("utf-8"))
    folders = tuple(entry for entry in listed if entry.endswith("/"))
    return [
        Violation(
            _relative(f, repo),
            0,
            f"not listed in {PROVENANCE_FILE} as public or synthetic",
        )
        for f in corpus
        if _relative(f, repo) not in listed
        and not _relative(f, repo).startswith(folders)
    ]


#: The names this repository must never carry, as (length, SHA-256 of the lowercased
#: name), so the guard itself never spells them. The hashes keep a name out of a plain
#: read or a search; they are not secret, and a short name is easily recovered from one.
UNNAMEABLE: frozenset[tuple[int, str]] = frozenset(
    {
        (4, "d6d6433edf4e119eb07131287e3539a0ca617215a7849e9546c6028d562e14cd"),
        (6, "aacd63902e8368143bc81218bd3356e7d6daf36ec3082f78cc8fe7c1ca8d6b2d"),
        (7, "ae29f48ad9159e725ce0e9d637d991e0ae5e2b4368c04a7ba2bec3ae46acc0b4"),
        (7, "f90859c46b456f457db46535b3e635f27a200bfc438f334cb2a73b2d8f981d95"),
        (8, "24415532349ddf70d3550bba448ed17c6faa8b74933206b562a15488f38162ee"),
        (9, "a8407220cbbe2cec6764bb907d33f2658ccb7f1b95077790e8d393677ef7b598"),
    }
)

#: Words as a name is written: a run of capitals not followed by a lower-case letter,
#: or an optional capital and lower-case letters. ``rIdNameProps`` is r, Id, Name, Props.
_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")


def _words(data: bytes) -> set[str]:
    return {word.lower() for word in _WORDS.findall(data.decode("latin-1"))}


def _parts(data: bytes) -> list[tuple[str, bytes]]:
    """A file's bytes, or for a zip every part's name and uncompressed bytes instead."""
    try:
        with ZipFile(io.BytesIO(data)) as package:
            return [(info.filename, package.read(info)) for info in package.infolist()]
    except BadZipFile:
        return [("", data)]


def carries_name(data: bytes, names: frozenset[tuple[int, str]] = UNNAMEABLE) -> bool:
    """Whether ``data``, or for a zip any part's name or bytes, has a word starting with a name."""
    lengths = sorted({length for length, _ in names})
    digests = {digest for _, digest in names}
    return any(
        hashlib.sha256(word[:length].encode()).hexdigest() in digests
        for part, content in _parts(data)
        for word in _words(part.encode()) | _words(content)
        for length in lengths
        if len(word) >= length
    )


def unnamed(
    repo: Path, names: frozenset[tuple[int, str]] = UNNAMEABLE
) -> list[Violation]:
    """No tracked file names what this repository must never name.

    A word is caught when it starts with a name (so ``NameStatus`` and
    ``Namecustomproperties`` are caught); the file's path, its bytes and, for a zip,
    every part's name and bytes are read. One violation per file and part.
    """
    seen: dict[str, bool] = {}

    def named(data: bytes) -> bool:
        key = hashlib.sha256(data).hexdigest()
        if key not in seen:
            seen[key] = carries_name(data, names)
        return seen[key]

    found: list[Violation] = []
    for file in tracked_files(repo):
        rel = _relative(file, repo)
        if named(rel.encode()):
            found.append(Violation(rel, 0, "the path names what must not be named"))
        for part, data in _parts(file.read_bytes()):
            if named(data) or named(part.encode()):
                where = f" (part {part})" if part else ""
                found.append(Violation(rel, 0, f"names what must not be named{where}"))
    return found
