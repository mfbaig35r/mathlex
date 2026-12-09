"""No legal vocabulary in kernel code (charter §8)."""

from pathlib import Path

from guards import rules

HERE = Path(__file__).resolve().parent
KERNEL = HERE.parents[1] / "src" / "mathlex_kernel"
WORDS = rules.load_vocabulary(HERE / "vocabulary.txt")


def test_vocabulary_file_has_words() -> None:
    assert "borrower" in WORDS
    assert "freddie" in WORDS
    assert all(w == w.lower() and " " not in w for w in WORDS)


def test_kernel_has_no_legal_vocabulary() -> None:
    assert rules.vocabulary(KERNEL, WORDS) == []


def test_planted_identifier_fails(tmp_path: Path) -> None:
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "x.py").write_text("loan_amount = 1\n")
    found = rules.vocabulary(tmp_path, WORDS)
    assert [str(v) for v in found] == [
        "core/x.py:1: legal vocabulary 'loan_amount' (from 'loan'); "
        "that knowledge belongs in a library package"
    ]


def test_planted_comment_and_string_fail(tmp_path: Path) -> None:
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "x.py").write_text(
        "# the Borrower signs here\nkind = 'party.LENDER'\n"
    )
    found = rules.vocabulary(tmp_path, WORDS)
    assert [(v.line, v.message.split("'")[1]) for v in found] == [
        (1, "Borrower"),
        (2, "LENDER"),
    ]


def test_words_match_only_at_word_start(tmp_path: Path) -> None:
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "x.py").write_text("client = 1\nalien = 2\n")  # not 'lien'
    assert rules.vocabulary(tmp_path, WORDS) == []
