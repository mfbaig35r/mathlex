"""The goal list says everything that keeps a document from a final (verdict.md §5,
HR-3; M4 walk-through, finding 1): across every verdict the conformance vectors hold,
a document is a draft exactly when its goal list is not empty, and a goal's reason
names every failure behind it."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

VECTORS = Path(__file__).resolve().parents[2] / "conformance" / "vectors"
VERDICTS = sorted(
    p
    for folder in ("verdict", "corpus")
    for p in (VECTORS / folder).glob("*/verdict.json")
)


def _documents() -> list[tuple[str, dict[str, Any]]]:
    found = []
    for path in VERDICTS:
        verdict = json.loads(path.read_text("utf-8"))
        for document in verdict["documents"]:
            found.append((f"{path.parent.name}/{document['id']}", document))
    return found


@pytest.mark.parametrize(
    ("where", "document"), _documents(), ids=lambda v: v if isinstance(v, str) else ""
)
def test_a_draft_always_says_why(where: str, document: dict[str, Any]) -> None:
    assert (document["status"] == "draft") == bool(document["goals"]), where


def test_every_failure_behind_an_open_claim_is_in_its_goal() -> None:
    checked = 0
    for where, document in _documents():
        goals = {g["id"]: g for g in document["goals"]}
        for certificate in document["certificates"]:
            if certificate["level"] != "Open":
                continue
            goal = goals[f"{document['id']}:{certificate['claim']}"]
            for failure in certificate["failures"]:
                assert failure["message"] in goal["reason"], where
            checked += 1
    assert checked > 0
