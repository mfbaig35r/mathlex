"""Defined terms and cross-references (K-4; ``kernel/spec/terms.md``).

A document type may name the terms a document defines and the words that
introduce a cross-reference. The kernel checks that every named term the
document uses is defined in it, where the type says or in the quoted form, and
that every cross-reference names a paragraph the document numbers. The
library declares; the kernel knows neither what a term means nor what a
section is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from mathlex_kernel.core import model
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.failures import Failure


@dataclass(frozen=True)
class Spec:
    """The terms a type defines (term -> the anchor of its definition, or None for the
    quoted form), the words that introduce a cross-reference, and the references the
    type knows point outside the document (a statute, a regulation)."""

    terms: dict[str, str | None] = field(default_factory=dict)
    references: tuple[str, ...] = ()
    external: frozenset[str] = frozenset()

    @classmethod
    def from_json(cls, terms: Json, references: Json, external: Json = None) -> Spec:
        """Read the blobs; malformed input is a ``ValueError``."""
        if not isinstance(terms, dict):
            raise ValueError("terms: must be an object keyed by term")
        out: dict[str, str | None] = {}
        for term, entry in terms.items():
            if not isinstance(entry, dict) or set(entry) - {"definition"}:
                raise ValueError(f"terms: {term!r} may carry only a definition anchor")
            anchor = entry.get("definition")
            if anchor is not None and not isinstance(anchor, str):
                raise ValueError(
                    f"terms: the definition of {term!r} must be an anchor name"
                )
            out[str(term)] = anchor
        if not isinstance(references, list) or not all(
            isinstance(word, str) and word for word in references
        ):
            raise ValueError("references: must be a list of words")
        outside = [] if external is None else external
        if not isinstance(outside, list) or not all(
            isinstance(reference, str) and reference for reference in outside
        ):
            raise ValueError("external_references: must be a list of references")
        return cls(
            out,
            tuple(str(word) for word in references),
            frozenset(str(reference) for reference in outside),
        )


def check(document: model.Document, spec: Spec) -> list[Failure]:
    """Every term and reference finding, in document order of their first occurrence."""
    paragraphs = list(model.paragraphs(document))
    failures: list[Failure] = []
    for term, anchor in spec.terms.items():
        bare, quoted = _word(term), _quoted(term)
        used = next((path for path, p in paragraphs if bare.search(p.text)), None)
        if anchor is None:
            defined = any(quoted.search(p.text) for _, p in paragraphs)
        else:
            defined = _has_anchor(document, anchor)
            if not defined:
                failures.append(
                    _fail(
                        "term.definition",
                        f"the type puts the definition of {term!r} at {anchor!r}, which the document does not have",
                        expected=anchor,
                    )
                )
                continue
        if used is not None and not defined:
            failures.append(
                _fail(
                    "term.undefined",
                    f"the document uses {term!r} and never defines it",
                    expected=term,
                    at={"path": list(used)},
                )
            )
    labels = {p.label.rstrip(".") for _, p in paragraphs if p.label}
    seen: set[tuple[str, str]] = set()
    for path, paragraph in paragraphs:
        for word in spec.references:
            for match in _reference(word).finditer(paragraph.text):
                reference, number = match.group(0), match.group("number")
                if (word, number) in seen or f"{word} {number}" in spec.external:
                    continue
                seen.add((word, number))
                if not {reference, number} & labels:
                    failures.append(
                        _fail(
                            "reference.unresolved",
                            f"{reference!r} names no numbered paragraph of the document",
                            expected=reference,
                            at={"path": list(path)},
                        )
                    )
    return failures


def _word(term: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![0-9A-Za-z]){re.escape(term)}(?![0-9A-Za-z])")


def _quoted(term: str) -> re.Pattern[str]:
    return re.compile(rf"[\"“]{re.escape(term)}[\"”]")


def _reference(word: str) -> re.Pattern[str]:
    """``word`` then a number such as ``3``, ``3.03`` or ``3.03(a)(ii)``; the number is the
    dotted part, which is what a numbered paragraph's label carries."""
    return re.compile(
        rf"(?<![0-9A-Za-z]){re.escape(word)} (?P<number>[0-9][0-9A-Za-z]*(?:\.[0-9A-Za-z]+)*)"
        r"(?:\([0-9A-Za-z]+\))*"
    )


def _has_anchor(document: model.Document, name: str) -> bool:
    try:
        document.anchor(name)
    except LookupError:
        return False
    return True


def _fail(code: str, message: str, *, expected: str, at: Json = None) -> Failure:
    return Failure(
        code=f"core.{code}",
        error_class="rule",
        message=message,
        expected=expected,
        at=at,
    )
