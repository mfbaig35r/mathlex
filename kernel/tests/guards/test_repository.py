"""Repository hygiene: LF only, no large files outside corpus/, corpus provenance, no names."""

import hashlib
import io
import subprocess
import zipfile
from pathlib import Path

from guards import rules

REPO = Path(__file__).resolve().parents[3]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
    )


def _repo_with(tmp_path: Path, files: dict[str, bytes]) -> Path:
    _git(tmp_path, "init", "-q")
    for rel, data in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    _git(tmp_path, "add", "-A")
    return tmp_path


def test_repository_has_no_crlf() -> None:
    assert rules.crlf(REPO) == []


def test_repository_has_no_large_files_outside_corpus() -> None:
    assert rules.large_files(REPO) == []


def test_corpus_files_are_all_listed() -> None:
    assert rules.provenance(REPO) == []


def test_repository_names_nothing_it_must_not() -> None:
    assert rules.unnamed(REPO) == []


#: A stand-in name, so the test plants nothing real.
PLANTED = frozenset({(7, hashlib.sha256(b"planted").hexdigest())})


def _docx(parts: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as package:
        for name, data in parts.items():
            package.writestr(name, data)
    return buffer.getvalue()


def test_planted_names_fail_in_files_paths_and_zip_parts(tmp_path: Path) -> None:
    repo = _repo_with(
        tmp_path,
        {
            "docs/a.md": b"made by PLANTED\n",
            "docs/planted-notes.txt": b"clean\n",
            "corpus/a.docx": _docx(
                {
                    "docProps/custom.xml": b'<property name="PlantedStatus"/>',
                    "_rels/.rels": b'Id="rIdPlantedcustomproperties"',
                    "word/media/planted-1.png": b"\x89PNG",
                    "word/document.xml": b"<w:t>transplanted, implanted</w:t>",
                }
            ),
            "corpus/clean.docx": _docx({"word/document.xml": b"<w:t>plant</w:t>"}),
        },
    )
    assert sorted(str(v) for v in rules.unnamed(repo, PLANTED)) == [
        "corpus/a.docx:0: names what must not be named (part _rels/.rels)",
        "corpus/a.docx:0: names what must not be named (part docProps/custom.xml)",
        "corpus/a.docx:0: names what must not be named (part word/media/planted-1.png)",
        "docs/a.md:0: names what must not be named",
        "docs/planted-notes.txt:0: the path names what must not be named",
    ]


def test_planted_crlf_fails(tmp_path: Path) -> None:
    repo = _repo_with(tmp_path, {"a.md": b"one\ntwo\r\nthree\n", "b.bin": b"\0\r\n"})
    assert [str(v) for v in rules.crlf(repo)] == ["a.md:2: CRLF line ending"]


def test_planted_large_file_fails_outside_corpus_only(tmp_path: Path) -> None:
    big = b"x" * 11
    repo = _repo_with(tmp_path, {"docs/big.bin": big, "corpus/big.bin": big})
    found = rules.large_files(repo, limit=10)
    assert [str(v) for v in found] == [
        "docs/big.bin:0: 11 bytes, over the 10-byte limit"
    ]


def test_unlisted_corpus_file_fails(tmp_path: Path) -> None:
    manifest = (
        b"# Provenance\n\n| Path | Kind | Source |\n|---|---|---|\n"
        b"| `corpus/listed.txt` | synthetic | invented |\n"
    )
    repo = _repo_with(
        tmp_path,
        {
            "corpus/PROVENANCE.md": manifest,
            "corpus/listed.txt": b"ok\n",
            "corpus/unlisted.txt": b"who knows\n",
        },
    )
    assert [str(v) for v in rules.provenance(repo)] == [
        "corpus/unlisted.txt:0: not listed in corpus/PROVENANCE.md as public or synthetic"
    ]


def test_corpus_without_manifest_fails(tmp_path: Path) -> None:
    repo = _repo_with(tmp_path, {"corpus/x.txt": b"x\n"})
    assert [str(v) for v in rules.provenance(repo)] == [
        "corpus/PROVENANCE.md:0: missing, but corpus/ has files"
    ]


def test_empty_corpus_needs_no_manifest(tmp_path: Path) -> None:
    repo = _repo_with(tmp_path, {"README.md": b"x\n"})
    assert rules.provenance(repo) == []
