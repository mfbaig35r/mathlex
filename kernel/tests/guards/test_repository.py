"""Repository hygiene: LF only, no large files outside corpus/, corpus provenance."""

import subprocess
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
