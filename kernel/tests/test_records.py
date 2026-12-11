"""Records (records.md): the vectors, plus what a claim may rest on."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, cast

import pytest

from mathlex_kernel.core import records
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.failures import Failure
from mathlex_kernel.readers import text

VECTORS = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "conformance"
        / "vectors"
        / "records"
        / "cases.json"
    ).read_text("utf-8")
)
CASES: list[dict[str, Any]] = VECTORS["cases"]


def _address(name: str) -> str:
    return "sha256:" + name.encode().hex().ljust(64, "0")[:64]


def _substitute(value: Json, names: set[str]) -> Json:
    if isinstance(value, str) and value in names:
        return _address(value)
    if isinstance(value, list):
        return [_substitute(item, names) for item in value]
    if isinstance(value, dict):
        return {key: _substitute(item, names) for key, item in value.items()}
    return value


def _context(
    case: dict[str, Any],
) -> tuple[dict[str, dict[str, Json]], records.Context]:
    names = (
        set(case["records"])
        | set(case["sources"])
        | set(case["manifests"])
        | {"FILE", "FILE2", "IR", "IR2", "OTHER"}
    )
    record_map = {
        _address(name): cast(dict[str, Json], _substitute(copy.deepcopy(record), names))
        for name, record in case["records"].items()
    }
    documents = {
        doc_id: records.DocumentInfo(
            info["type"], _address(info["file"]), _address(info["ir"])
        )
        for doc_id, info in case["documents"].items()
    }
    source_documents = {
        _address(n): text.read(t.encode()) for n, t in case["sources"].items()
    }
    context = records.Context(
        as_of=case["as_of"],
        documents=documents,
        sources=frozenset(source_documents),
        manifests=frozenset(_address(m) for m in case["manifests"]),
        policy=records.Policy.from_json(case.get("policy", {})),
        source_documents=source_documents,
    )
    return record_map, context


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector(case: dict[str, Any]) -> None:
    record_map, context = _context(case)
    statuses = records.evaluate(record_map, context)
    got = {
        name: {
            "in_force": statuses[_address(name)].in_force,
            "codes": sorted(f.code for f in statuses[_address(name)].failures),
        }
        for name in case["expected"]["records"]
    }
    assert got == case["expected"]["records"]
    used = case.get("used_sources", {})
    for doc_id, expected in case["expected"]["source_currency"].items():
        failure = records.source_currency(
            doc_id, [_address(s) for s in used.get(doc_id, [])], record_map, statuses
        )
        assert (None if isinstance(failure, str) else failure.code) == expected, doc_id


def test_revocations_have_no_status_of_their_own() -> None:
    case = next(c for c in CASES if c["name"].startswith("revoked"))
    record_map, context = _context(case)
    statuses = records.evaluate(record_map, context)
    assert _address("revoke_law") not in statuses
    assert statuses[_address("law")].failures[0].found == _address("revoke_law")


def _in_force(
    kind: str, record: dict[str, Json]
) -> tuple[dict[str, Json], records.Status]:
    return record, records.Status("sha256:" + "a" * 64, kind, ())


def _not_in_force(
    kind: str, record: dict[str, Json]
) -> tuple[dict[str, Json], records.Status]:
    failure = Failure("core.record.lapsed", "stale_source", "lapsed")
    return record, records.Status("sha256:" + "b" * 64, kind, (failure,))


def test_covering_signoff() -> None:
    record: dict[str, Json] = {
        "signoff": "1",
        "covers": {
            "kind": "claim",
            "document": "nda",
            "claim": "law",
            "value": "New York",
        },
    }
    assert (
        records.covering_signoff(
            *_in_force("signoff", record), "nda", "law", "New York"
        )
        is None
    )
    other_doc = records.covering_signoff(
        *_in_force("signoff", record), "note", "law", "New York"
    )
    assert other_doc is not None
    assert other_doc.code == "core.record.coverage"
    other_value = records.covering_signoff(
        *_in_force("signoff", record), "nda", "law", "Delaware"
    )
    assert other_value is not None
    assert other_value.expected == "New York"
    assert other_value.found == "Delaware"
    typed: dict[str, Json] = {
        "signoff": "1",
        "covers": {"kind": "claim", "document": "nda", "claim": "n", "value": 1},
    }
    bool_vs_int = records.covering_signoff(
        *_in_force("signoff", typed), "nda", "n", True
    )
    assert bool_vs_int is not None
    assert bool_vs_int.code == "core.record.coverage"
    lapsed = records.covering_signoff(
        *_not_in_force("signoff", record), "nda", "law", "New York"
    )
    assert lapsed is not None
    assert lapsed.code == "core.record.not_in_force"


def test_covering_assumption() -> None:
    scoped: dict[str, Json] = {"assumption": "1", "covers": {"documents": ["nda"]}}
    everywhere: dict[str, Json] = {"assumption": "1", "covers": {}}
    assert (
        records.covering_assumption(*_in_force("assumption", scoped), "nda", "m")
        is None
    )
    assert (
        records.covering_assumption(*_in_force("assumption", everywhere), "note", "m")
        is None
    )
    other = records.covering_assumption(*_in_force("assumption", scoped), "note", "m")
    assert other is not None
    assert other.code == "core.record.coverage"
    lapsed = records.covering_assumption(
        *_not_in_force("assumption", scoped), "nda", "m"
    )
    assert lapsed is not None
    assert lapsed.code == "core.record.not_in_force"


def test_covering_attestation() -> None:
    record: dict[str, Json] = {
        "attestation": "1",
        "covers": {"document": "nda", "claim": "c"},
        "answer": False,
    }
    assert (
        records.covering_attestation(
            *_in_force("attestation", record), "nda", "c", False
        )
        is None
    )
    wrong_claim = records.covering_attestation(
        *_in_force("attestation", record), "nda", "d", False
    )
    assert wrong_claim is not None
    assert wrong_claim.code == "core.record.coverage"
    wrong_answer = records.covering_attestation(
        *_in_force("attestation", record), "nda", "c", True
    )
    assert wrong_answer is not None
    assert wrong_answer.code == "core.record.answer"
    assert wrong_answer.expected == "false"
    lapsed = records.covering_attestation(
        *_not_in_force("attestation", record), "nda", "c", False
    )
    assert lapsed is not None
    assert lapsed.error_class == "value_vs_source"


def test_deviation_signoffs_and_accepted_goals() -> None:
    deviation = Failure(
        "core.form.deviation",
        "form_text",
        "m",
        found="Edited text",
        at={"path": ["body", "p", 2]},
    )
    matching: dict[str, Json] = {
        "signoff": "1",
        "covers": {
            "kind": "deviation",
            "document": "nda",
            "at": {"path": ["body", "p", 2]},
            "text": "Edited text",
        },
    }
    elsewhere: dict[str, Json] = {
        "signoff": "1",
        "covers": {
            "kind": "deviation",
            "document": "nda",
            "at": {"path": ["body", "p", 3]},
            "text": "Edited text",
        },
    }
    goal: dict[str, Json] = {
        "signoff": "1",
        "covers": {
            "kind": "open_item",
            "document": "nda",
            "goal": "nda:has_non_solicit",
        },
    }
    stale: dict[str, Json] = {
        "signoff": "1",
        "covers": {"kind": "open_item", "document": "nda", "goal": "other"},
    }
    assumption: dict[str, Json] = {"assumption": "1", "covers": {}}
    record_map = {
        "sha256:" + c * 64: r
        for c, r in zip(
            "12345", (matching, elsewhere, goal, stale, assumption), strict=True
        )
    }
    statuses = {
        "sha256:" + "1" * 64: records.Status("sha256:" + "1" * 64, "signoff", ()),
        "sha256:" + "2" * 64: records.Status("sha256:" + "2" * 64, "signoff", ()),
        "sha256:" + "3" * 64: records.Status("sha256:" + "3" * 64, "signoff", ()),
        "sha256:" + "4" * 64: records.Status(
            "sha256:" + "4" * 64,
            "signoff",
            (Failure("core.record.lapsed", "stale_source", "m"),),
        ),
        "sha256:" + "5" * 64: records.Status("sha256:" + "5" * 64, "assumption", ()),
    }
    found = records.deviation_signoff(deviation, "nda", record_map, statuses)
    assert found is not None
    assert found.address == "sha256:" + "1" * 64
    assert records.deviation_signoff(deviation, "note", record_map, statuses) is None
    accepted = records.accepted_goals("nda", record_map, statuses)
    assert accepted["nda:has_non_solicit"].address == "sha256:" + "3" * 64

    # A missing part has no location: it is accepted at its part name, with no text.
    missing = Failure("core.form.missing_part", "form_text", "m", expected="footer:2")
    at_part: dict[str, Json] = {
        "signoff": "1",
        "covers": {
            "kind": "deviation",
            "document": "nda",
            "at": {"path": ["footer:2"]},
            "text": "",
        },
    }
    part_map = {**record_map, "sha256:" + "6" * 64: at_part}
    part_statuses = {
        **statuses,
        "sha256:" + "6" * 64: records.Status("sha256:" + "6" * 64, "signoff", ()),
    }
    accepted_part = records.deviation_signoff(missing, "nda", part_map, part_statuses)
    assert accepted_part is not None
    assert accepted_part.address == "sha256:" + "6" * 64
    assert records.deviation_signoff(missing, "nda", record_map, statuses) is None
    assert accepted["nda:has_non_solicit"].in_force
    assert not accepted["other"].in_force  # a lapsed acceptance is returned, not hidden
    assert records.accepted_goals("note", record_map, statuses) == {}


@pytest.mark.parametrize(
    ("data", "fragment"),
    [
        ([], "policy must be an object"),
        ({"signoff_roles": []}, "signoff_roles must be an object"),
        ({"assumption_roles": {"x": "approver"}}, "must be a list of roles"),
    ],
)
def test_malformed_policies_are_refused(data: Json, fragment: str) -> None:
    with pytest.raises(ValueError, match=fragment):
        records.Policy.from_json(data)


def test_kind_of() -> None:
    assert records.kind_of({"attestation": "1"}) == "attestation"


def test_two_lapsed_acceptances_of_one_goal_keep_the_first() -> None:
    first: dict[str, Json] = {
        "signoff": "1",
        "covers": {"kind": "open_item", "document": "nda", "goal": "nda:x"},
    }
    second: dict[str, Json] = dict(first)
    lapsed = Failure("core.record.lapsed", "stale_source", "m")
    record_map = {"sha256:" + "6" * 64: first, "sha256:" + "7" * 64: second}
    statuses = {
        "sha256:" + "6" * 64: records.Status(
            "sha256:" + "6" * 64, "signoff", (lapsed,)
        ),
        "sha256:" + "7" * 64: records.Status(
            "sha256:" + "7" * 64, "signoff", (lapsed,)
        ),
    }
    accepted = records.accepted_goals("nda", record_map, statuses)
    assert accepted["nda:x"].address == "sha256:" + "6" * 64
