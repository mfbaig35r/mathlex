"""Levels, status and the verdict (verdict.md): the vectors, their shape, and edges."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest
from build_verdict_vectors import (
    CASES,
    VECTORS,
    Parts,
    _four_years,
    _wrong_quote,
    build,
)
from build_verdict_vectors import NDA as NDA_TEXT
from build_verdict_vectors import TERM_SHEET as TERM_SHEET_TEXT

from mathlex_kernel import check
from mathlex_kernel.core import bundle, canonical, forms, model, records, rules, verdict
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.failures import ERROR_CLASSES, Failure

Obj = dict[str, Json]


def _verdict(name: str) -> Obj:
    result = check.check(VECTORS / name)
    assert result.verdict is not None, [f.message for f in result.failures]
    return result.verdict


def _document(name: str, document_id: str = "nda") -> Obj:
    documents = cast(list[Obj], _verdict(name)["documents"])
    return next(d for d in documents if d["id"] == document_id)


def _levels(document: Obj) -> dict[str, str]:
    return {
        cast(str, c["claim"]): cast(str, c["level"])
        for c in cast(list[Obj], document["certificates"])
    }


def _codes(items: list[Obj]) -> list[str]:
    return sorted(cast(str, f["code"]) for f in items)


# --------------------------------------------------------------------------
# Vectors
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", CASES)
def test_vector_bytes(name: str) -> None:
    expected = (VECTORS / name / "verdict.json").read_bytes()
    assert check.check(VECTORS / name).canonical == expected


@pytest.mark.parametrize("name", CASES)
def test_vector_validates_against_the_verdict_schema(name: str) -> None:
    data = canonical.loads((VECTORS / name / "verdict.json").read_bytes())
    assert bundle.schemas().validate("urn:mathlex:schemas:verdict:1", data) == []


def test_committed_vectors_match_a_fresh_build(tmp_path: Path) -> None:
    build(tmp_path)
    fresh = {
        p.relative_to(tmp_path).as_posix(): p.read_bytes()
        for p in tmp_path.rglob("*")
        if p.is_file()
    }
    committed = {
        p.relative_to(VECTORS).as_posix(): p.read_bytes()
        for p in VECTORS.rglob("*")
        if p.is_file()
    }
    assert fresh.keys() == committed.keys()
    assert all(fresh[k] == committed[k] for k in fresh), (
        "a committed vector differs from a fresh build"
    )


# --------------------------------------------------------------------------
# What the vectors say
# --------------------------------------------------------------------------


def test_clean_is_final_eligible_with_the_expected_levels() -> None:
    document = _document("clean")
    assert document["status"] == "final_eligible"
    assert document["form_checked"] is True
    assert document["goals"] == []
    assert document["failures"] == []
    assert _levels(document) == {
        "title": "Assumed",
        "party_a": "Matched",
        "counterparty": "Matched",
        "term_years": "Matched",
        "term_unit": "Assumed",
        "governing_law": "Assumed",
        "non_solicit_scope": "Attested",
    }
    whole = _verdict("clean")
    assert whole["rehearsal"] is False
    assert whole["failures"] == []
    relied = cast(Obj, whole["relied_on"])
    # two claim sign-offs, and the approvals of example and of core, which it imports
    assert len(cast(list[Json], relied["signoffs"])) == 4
    assert len(cast(list[Json], relied["assumptions"])) == 2
    assert len(cast(list[Json], relied["attestations"])) == 1
    assert cast(Obj, whole["kernel"])["readers"] == ["text"]


def test_final_requested_on_a_final_eligible_bundle_adds_nothing() -> None:
    assert _verdict("final_requested")["failures"] == []


def test_rehearsal_is_marked() -> None:
    assert _verdict("rehearsal")["rehearsal"] is True


def test_open_value_is_open_with_a_goal_and_fails_the_final() -> None:
    whole = _verdict("open_value")
    document = cast(list[Obj], whole["documents"])[0]
    assert document["status"] == "draft"
    assert _levels(document)["party_a"] == "Open"
    goals = cast(list[Obj], document["goals"])
    assert [g["id"] for g in goals] == ["nda:party_a"]
    assert goals[0]["claim"] == "party_a"
    assert _codes(cast(list[Obj], whole["failures"])) == ["core.verdict.purpose"]


def test_accepted_open_item_becomes_assumed_on_its_signoff() -> None:
    document = _document("accepted_open_item")
    assert document["status"] == "final_eligible"
    certificate = next(
        c for c in cast(list[Obj], document["certificates"]) if c["claim"] == "party_a"
    )
    assert certificate["level"] == "Assumed"
    assert len(cast(list[Json], certificate["signoffs"])) == 1
    assert _codes(cast(list[Obj], certificate["failures"])) == ["core.claim.quote"]
    assert document["goals"] == []


def test_no_source_currency_caps_sourced_claims_at_assumed() -> None:
    document = _document("no_source_currency")
    assert document["status"] == "draft"
    assert _codes(cast(list[Obj], document["failures"])) == [
        "core.record.source_currency"
    ]
    levels = _levels(document)
    assert (
        levels["party_a"] == levels["counterparty"] == levels["term_years"] == "Assumed"
    )
    assert levels["non_solicit_scope"] == "Attested"


def test_unapproved_package_caps_everything_at_assumed() -> None:
    document = _document("unapproved_package")
    assert _codes(cast(list[Obj], document["failures"])) == [
        "core.verdict.unapproved_package"
    ]
    assert set(_levels(document).values()) == {"Assumed"}


def test_obligation_and_rule_become_goals() -> None:
    document = _document("obligation_and_rule")
    goals = cast(list[Obj], document["goals"])
    assert [g["id"] for g in goals] == [
        "nda:counterparty",
        "nda:rule:example.term-at-most-three-years",
    ]
    assert goals[0]["obligation"] == "counterparty"
    assert goals[1]["reason"] == "The confidentiality term is at most three years."
    assert _codes(cast(list[Obj], document["failures"])) == [
        "core.rule.false",
        "core.schema.obligation",
    ]


def test_accepted_rule_is_not_a_goal_and_the_document_is_final_eligible() -> None:
    document = _document("accepted_rule")
    assert document["goals"] == []
    assert document["status"] == "final_eligible"
    assert _codes(cast(list[Obj], document["failures"])) == ["core.rule.false"]


def test_wrong_attestation_answer_is_open() -> None:
    document = _document("wrong_attestation")
    certificate = next(
        c
        for c in cast(list[Obj], document["certificates"])
        if c["claim"] == "non_solicit_scope"
    )
    assert certificate["level"] == "Open"
    assert _codes(cast(list[Obj], certificate["failures"])) == ["core.record.answer"]


def test_unknown_type_is_a_document_failure_and_nothing_is_form_checked() -> None:
    document = _document("unknown_type")
    assert _codes(cast(list[Obj], document["failures"])) == [
        "core.verdict.unknown_type"
    ]
    assert document["form_checked"] is False
    assert document["status"] == "draft"


def test_unreadable_document_leaves_every_claim_open() -> None:
    whole = _verdict("unreadable_document")
    document = cast(list[Obj], whole["documents"])[0]
    assert set(_levels(document).values()) == {"Open"}
    assert _codes(cast(list[Obj], whole["failures"])) == ["core.verdict.reader"]
    assert len(cast(list[Json], document["goals"])) == 7


def test_a_lost_look_is_a_presentation_failure_no_sign_off_accepts() -> None:
    # The form step hands kept-look findings straight through (presentation.md §2): a
    # deviation sign-off covering the same place accepts nothing.
    def text(size: str) -> Obj:
        return {
            "reader": "text",
            "parts": [
                {
                    "name": "body",
                    "blocks": [
                        {
                            "kind": "p",
                            "text": "Signed.",
                            "runs": [{"text": "Signed.", "size": size}],
                        }
                    ],
                }
            ],
        }

    form = model.from_json(text("14"))
    document = model.from_json(text("12"))
    acceptance: Obj = {
        "signoff": "1",
        "covers": {
            "kind": "deviation",
            "document": "nda",
            "at": {"path": ["body", "p", 0]},
            "text": "12",
        },
    }
    verified = bundle.Verified(
        "", {}, {}, {}, {"sha256:" + "1" * 64: acceptance}, (), {}, {}, {}
    )
    run = verdict.Run(verified, {}, {}, {}, {}, set(), [])
    statuses = {
        "sha256:" + "1" * 64: records.Status("sha256:" + "1" * 64, "signoff", ())
    }
    failures = list(
        verdict._form(
            run, "nda", document, form, forms.FormSpec(), [], statuses, ("size",)
        )
    )
    assert [(f.code, f.error_class, f.expected, f.found) for f in failures] == [
        ("core.presentation.form", "presentation", "14", "12")
    ]
    assert run.relied_on["signoffs"] == set()


def test_a_tracked_change_is_a_form_deviation_a_signoff_on_its_accepted_text_accepts() -> (
    None
):
    # D5 and docx.md §8: every tracked change is a deviation at its paragraph, the original
    # text expected and the accepted view's found; a deviation sign-off on that text accepts it.
    draft: Obj = {
        "reader": "docx",
        "parts": [
            {
                "name": "body",
                "blocks": [
                    {
                        "kind": "p",
                        "text": "Notice within 36 hours.",
                        "runs": [{"text": "Notice within 36 hours."}],
                    }
                ],
            }
        ],
        "changes": [
            {
                "path": ["body", "p", 0],
                "original": "Notice within 48 hours.",
                "accepted": "Notice within 36 hours.",
            }
        ],
    }
    document = model.from_json(draft)
    [change] = list(verdict._tracked(document))
    assert (
        change.code,
        change.error_class,
        change.expected,
        change.found,
        change.at,
    ) == (
        "core.form.tracked_change",
        "form_text",
        "Notice within 48 hours.",
        "Notice within 36 hours.",
        {"path": ["body", "p", 0]},
    )

    address = "sha256:" + "2" * 64
    acceptance: Obj = {
        "signoff": "1",
        "covers": {
            "kind": "deviation",
            "document": "nda",
            "at": {"path": ["body", "p", 0]},
            "text": "Notice within 36 hours.",
        },
    }
    verified = bundle.Verified("", {}, {}, {}, {address: acceptance}, (), {}, {}, {})
    run = verdict.Run(verified, {}, {}, {}, {}, set(), [])
    statuses = {address: records.Status(address, "signoff", ())}
    assert (
        list(verdict._accepting(run, "nda", verdict._tracked(document), statuses)) == []
    )
    assert run.relied_on["signoffs"] == {address}
    assert list(verdict._tracked(model.from_json(draft | {"changes": []}))) == []


def test_form_deviation_and_its_acceptance() -> None:
    deviating = _document("form_deviation")
    assert _codes(cast(list[Obj], deviating["failures"])) == ["core.form.deviation"]
    assert deviating["status"] == "draft"
    accepted = _document("accepted_deviation")
    assert accepted["failures"] == []
    assert accepted["status"] == "final_eligible"


def test_document_set_rule_across_documents() -> None:
    whole = _verdict("document_set")
    set_verdict = cast(Obj, whole["set"])
    assert set_verdict["type"] == "example.nda_pair@0.1.0"
    assert set_verdict["status"] == "draft"
    assert _codes(cast(list[Obj], set_verdict["failures"])) == ["core.rule.false"]
    assert [d["status"] for d in cast(list[Obj], whole["documents"])] == [
        "final_eligible",
        "final_eligible",
    ]


def test_set_membership() -> None:
    """schema-rules.md §4: the set admits one or two NDAs; three is too many, though the
    set's own rule (three documents) now holds."""
    whole = _verdict("set_members")
    set_verdict = cast(Obj, whole["set"])
    failures = cast(list[Obj], set_verdict["failures"])
    assert _codes(failures) == ["core.set.member"]
    assert failures[0]["expected"] == "1 to 2"
    assert failures[0]["found"] == "3"
    assert failures[0]["error_class"] == "rule"
    assert set_verdict["status"] == "draft"
    assert [d["status"] for d in cast(list[Obj], whole["documents"])] == [
        "final_eligible"
    ] * 3


def test_a_set_rule_sees_what_its_documents_types_declare() -> None:
    """ADR 0017: a claim a document's type declares and no document has is the empty
    list to a set rule's ``*:id``; a document whose type did not load adds nothing."""
    member = rules.TypeSchema.from_json(
        {"claims": {"term_years": {"kind": "core.integer"}}}
    )
    pair = rules.TypeSchema.from_json(
        {
            "rules": [
                {
                    "id": "example.no-term-stated",
                    "holds": {
                        "op": "core.eq",
                        "args": [
                            {"op": "core.count", "args": [{"claim": "*:term_years"}]},
                            {"number": "0"},
                        ],
                    },
                }
            ]
        }
    )
    documents: list[Json] = [
        {"id": "a", "type": "example.nda@0.1.0"},
        {"id": "b", "type": "example.unloaded@0.1.0"},
    ]
    irs: dict[str, Obj] = {"a": {"claims": []}, "b": {"claims": []}}
    verified = bundle.Verified(
        "", {"documents": documents}, {}, irs, {}, (), {}, {}, {}
    )
    run = verdict.Run(verified, {}, {}, {}, {}, set(), [])
    run.types["types:example.nda@0.1.0"] = verdict.TypeDef(
        "example", member, records.Policy()
    )
    run.types["sets:example.pair@0.1.0"] = verdict.TypeDef(
        "example", pair, records.Policy()
    )
    whole = verdict._set(run, "example.pair@0.1.0", ["final_eligible"] * 2)
    assert whole["failures"] == []
    assert whole["status"] == "final_eligible"


def test_unknown_set_type() -> None:
    set_verdict = cast(Obj, _verdict("unknown_set")["set"])
    assert _codes(cast(list[Obj], set_verdict["failures"])) == [
        "core.verdict.unknown_type"
    ]


# --------------------------------------------------------------------------
# Edges the vectors do not reach
# --------------------------------------------------------------------------


def test_a_bundle_that_does_not_load_gives_failures_and_no_verdict(
    tmp_path: Path,
) -> None:
    result = check.check(tmp_path)
    assert result.verdict is None
    assert [f.code for f in result.failures] == ["core.bundle.missing_bundle"]


def test_no_reader_for_a_media_type(tmp_path: Path) -> None:
    parts = Parts()
    parts.b.write(
        tmp_path, parts.bundle(documents=[parts.document(media_type="application/pdf")])
    )
    result = check.check(tmp_path)
    assert result.verdict is not None
    assert _codes(cast(list[Obj], result.verdict["failures"])) == [
        "core.verdict.reader"
    ]


def test_a_type_definition_that_does_not_load(tmp_path: Path) -> None:
    parts = Parts()
    broken_schema = parts.b.add_json({"claims": []})
    manifest = dict(parts.example_manifest_value)
    manifest["types"] = [{"name": "example.nda", "definition": broken_schema}]
    manifest_address = parts.b.add_json(manifest)
    approval = parts.b.add_json(parts.approval("example", "0.1.0", manifest_address))
    records = parts.records()
    records["signoffs"] = [
        parts.title_signoff,
        parts.law_signoff,
        parts.core_approval,
        approval,
    ]
    library: list[Json] = [
        {"package": "core", "version": "1.2.0", "manifest": parts.core_manifest},
        {"package": "example", "version": "0.1.0", "manifest": manifest_address},
    ]
    parts.b.write(tmp_path, parts.bundle(records, library=library))
    document = cast(list[Obj], cast(Obj, check.check(tmp_path).verdict)["documents"])[0]
    assert _codes(cast(list[Obj], document["failures"])) == ["core.verdict.library"]


def _named(tmp_path: Path, derivations: Obj, at_most: str) -> Obj:
    """The clean bundle with the example package naming ``derivations`` and a calendar,
    and its rule citing ``at-most`` instead of writing the comparison out (ADR 0016)."""
    parts = Parts()
    schema = dict(parts.schema_value)
    schema["rules"] = [
        {
            "id": "example.term-at-most",
            "holds": {
                "use": {"package": "example", "name": "at-most"},
                "args": {"n": {"number": at_most}},
            },
            "explain": "The confidentiality term is at most the named number of years.",
        }
    ]
    manifest = dict(parts.example_manifest_value)
    manifest["types"] = [
        {**entry, "definition": parts.b.add_json(schema)}
        for entry in cast(list[Obj], manifest["types"])
    ]
    manifest["derivations"] = parts.b.add_json(derivations)
    manifest["data"] = parts.b.add_json(
        {"holidays": {"type": "dates", "value": ["2026-12-25"]}}
    )
    address = parts.b.add_json(manifest)
    records = parts.records()
    records["signoffs"] = [
        a
        for a in records["signoffs"]
        if a != parts.example_approval  # the approval of the old manifest
    ] + [parts.b.add_json(parts.approval("example", "0.1.0", address))]
    library: list[Json] = [
        {"package": "core", "version": "1.2.0", "manifest": parts.core_manifest},
        {"package": "example", "version": "0.1.0", "manifest": address},
    ]
    parts.b.write(tmp_path, parts.bundle(records, library=library))
    return cast(list[Obj], cast(Obj, check.check(tmp_path).verdict)["documents"])[0]


AT_MOST: Obj = {
    "at-most": {
        "params": ["n"],
        "body": {"op": "core.le", "args": [{"claim": "term_years"}, {"param": "n"}]},
    }
}


def test_a_rule_may_cite_a_name_its_package_defines(tmp_path: Path) -> None:
    """ADR 0016: the cited rule checks exactly as the rule written out did."""
    clean = _document("clean")
    named = _named(tmp_path / "three", AT_MOST, "3")
    assert named["status"] == clean["status"] == "final_eligible"
    assert named["failures"] == []
    assert _levels(named) == _levels(clean)
    tighter = _named(tmp_path / "one", AT_MOST, "1")
    assert _codes(cast(list[Obj], tighter["failures"])) == ["core.rule.false"]


def test_names_that_cite_each_other_in_a_cycle_do_not_load(tmp_path: Path) -> None:
    cycle: Obj = {
        **AT_MOST,
        "a": {
            "params": [],
            "body": {"use": {"package": "example", "name": "b"}, "args": {}},
        },
        "b": {
            "params": [],
            "body": {"use": {"package": "example", "name": "a"}, "args": {}},
        },
    }
    document = _named(tmp_path, cycle, "3")
    assert _codes(cast(list[Obj], document["failures"])) == ["core.verdict.library"]
    message = cast(list[Obj], document["failures"])[0]["message"]
    assert "example:a -> example:b -> example:a" in cast(str, message)


def test_a_form_that_does_not_read(tmp_path: Path) -> None:
    parts = Parts()
    manifest = dict(parts.example_manifest_value)
    broken_form = parts.b.add(b"\x00")
    manifest["types"] = [
        {
            "name": "example.nda",
            "definition": parts.schema,
            "form": broken_form,
            "form_media_type": "text/plain",
            "form_spec": parts.form_spec,
        }
    ]
    manifest_address = parts.b.add_json(manifest)
    approval = parts.b.add_json(parts.approval("example", "0.1.0", manifest_address))
    records = parts.records()
    records["signoffs"] = [
        parts.title_signoff,
        parts.law_signoff,
        parts.core_approval,
        approval,
    ]
    library: list[Json] = [
        {"package": "core", "version": "1.2.0", "manifest": parts.core_manifest},
        {"package": "example", "version": "0.1.0", "manifest": manifest_address},
    ]
    parts.b.write(tmp_path, parts.bundle(records, library=library))
    result = cast(Obj, check.check(tmp_path).verdict)
    assert _codes(cast(list[Obj], result["failures"])) == ["core.verdict.reader"]
    assert cast(list[Obj], result["documents"])[0]["form_checked"] is False


def test_a_record_the_roster_does_not_list_cannot_back_a_claim(tmp_path: Path) -> None:
    parts = Parts()
    records = parts.records()
    records["signoffs"] = [
        parts.title_signoff,
        parts.core_approval,
        parts.example_approval,
    ]
    value = parts.bundle(records)
    value["signoffs"] = [
        parts.title_signoff,
        parts.law_signoff,
        parts.core_approval,
        parts.example_approval,
    ]
    parts.b.write(tmp_path, value)
    result = cast(Obj, check.check(tmp_path).verdict)
    assert result["unrostered"] == [parts.law_signoff]
    document = cast(list[Obj], result["documents"])[0]
    certificate = next(
        c
        for c in cast(list[Obj], document["certificates"])
        if c["claim"] == "governing_law"
    )
    assert _codes(cast(list[Obj], certificate["failures"])) == ["core.verdict.record"]


def test_an_unreadable_source_fails_the_claims_that_cite_it(tmp_path: Path) -> None:
    parts = Parts()
    sources: list[Json] = [
        {
            "hash": parts.term_sheet,
            "class": "term_sheet",
            "media_type": "application/pdf",
        }
    ]
    parts.b.write(tmp_path, parts.bundle(sources=sources))
    result = cast(Obj, check.check(tmp_path).verdict)
    assert _codes(cast(list[Obj], result["failures"])) == ["core.verdict.reader"]
    document = cast(list[Obj], result["documents"])[0]
    assert _levels(document)["party_a"] == "Open"
    certificate = next(
        c for c in cast(list[Obj], document["certificates"]) if c["claim"] == "party_a"
    )
    assert _codes(cast(list[Obj], certificate["failures"])) == ["core.claim.source"]


def test_a_claim_without_a_value_has_no_value_in_its_certificate(
    tmp_path: Path,
) -> None:
    parts = Parts()

    def add_copied(claims: list[Obj]) -> None:
        claims.append(
            {
                "id": "closing_words",
                "type": "copied",
                "kind": "core.text",
                "at": {"path": ["body", "p", 4]},
                "evidence": {
                    "source": parts.term_sheet,
                    "locator": {"path": ["body", "p", 0]},
                },
            }
        )

    parts.b.write(
        tmp_path,
        parts.bundle(documents=[parts.document(ir=parts.mutated_ir(add_copied))]),
    )
    document = cast(list[Obj], cast(Obj, check.check(tmp_path).verdict)["documents"])[0]
    certificate = next(
        c
        for c in cast(list[Obj], document["certificates"])
        if c["claim"] == "closing_words"
    )
    assert "value" not in certificate
    assert certificate["level"] == "Open"
    assert _codes(cast(list[Obj], document["failures"])) == ["core.schema.unknown"]


def test_capped_by_names_every_reason() -> None:
    def caps(name: str) -> dict[str, list[str]]:
        document = _document(name)
        return {
            cast(str, c["claim"]): cast(list[str], c["capped_by"])
            for c in cast(list[Obj], document["certificates"])
        }

    assert all(v == [] for v in caps("clean").values())
    currency = caps("no_source_currency")
    assert currency["party_a"] == ["source_currency"]
    assert currency["title"] == []
    assert set(caps("unapproved_package")["party_a"]) == {"unapproved_package"}
    assert caps("accepted_open_item")["party_a"] == ["accepted_open_item"]


def test_goal_id_for_other_failures_is_none() -> None:
    assert (
        verdict._goal_id("nda", Failure("core.schema.kind", "spec_or_mapping", "m"))
        is None
    )


def test_vector_folders_hold_only_bundle_files() -> None:
    for name in CASES:
        files = {p.name for p in (VECTORS / name).iterdir()}
        assert files == {"bundle.json", "blobs", "verdict.json"}, name


def test_every_vector_verdict_is_canonical() -> None:
    for name in CASES:
        data = (VECTORS / name / "verdict.json").read_bytes()
        assert canonical.dumps(json.loads(data)) == data


def test_result_canonical_of_a_failed_check_is_null() -> None:
    result = verdict.Result(None, ())
    assert result.canonical == b"null"


def test_levels_cover_every_check_level() -> None:
    assert set(verdict.LEVELS) == {"Matched", "Attested", "Assumed", "Open"}


def test_closes_with_covers_every_error_class() -> None:
    assert set(verdict.CLOSES_WITH) == set(ERROR_CLASSES)


def test_vector_cases_are_documented() -> None:
    spec = (VECTORS.parents[2] / "kernel" / "spec" / "verdict.md").read_text("utf-8")
    for name in CASES:
        assert f"`{name}`" in spec, name


def test_a_lapsed_deviation_signoff_is_reported_beside_the_deviation(
    tmp_path: Path,
) -> None:
    parts = Parts()
    overrides, attestation = parts.variant(
        NDA_TEXT.replace("during the term", "for two years")
    )
    acceptance = parts.b.add_json(
        parts.signoff(
            {
                "kind": "deviation",
                "document": "nda",
                "at": {"path": ["body", "p", 4]},
                "text": "Neither party may hire the other's staff for two years.",
            },
            valid_until="2020-01-01",
        )
    )
    records = parts.with_records(signoffs=[acceptance])
    records["attestations"] = [attestation]
    parts.b.write(tmp_path, parts.bundle(records, **overrides))
    document = cast(list[Obj], cast(Obj, check.check(tmp_path).verdict)["documents"])[0]
    assert _codes(cast(list[Obj], document["failures"])) == [
        "core.form.deviation",
        "core.record.lapsed",
    ]
    assert document["status"] == "draft"


def test_a_lapsed_open_item_acceptance_leaves_the_claim_open_and_says_why(
    tmp_path: Path,
) -> None:
    parts = Parts()
    acceptance = parts.b.add_json(
        parts.signoff(
            {"kind": "open_item", "document": "nda", "goal": "nda:party_a"},
            valid_until="2020-01-01",
        )
    )
    parts.b.write(
        tmp_path,
        parts.bundle(
            parts.with_records(signoffs=[acceptance]),
            documents=[parts.document(ir=parts.mutated_ir(_wrong_quote))],
        ),
    )
    document = cast(list[Obj], cast(Obj, check.check(tmp_path).verdict)["documents"])[0]
    certificate = next(
        c for c in cast(list[Obj], document["certificates"]) if c["claim"] == "party_a"
    )
    assert certificate["level"] == "Open"
    assert _codes(cast(list[Obj], certificate["failures"])) == [
        "core.claim.quote",
        "core.record.lapsed",
    ]
    assert [g["id"] for g in cast(list[Obj], document["goals"])] == ["nda:party_a"]


def test_a_lapsed_acceptance_of_a_rule_keeps_the_goal_and_says_why(
    tmp_path: Path,
) -> None:
    parts = Parts()
    library, records = parts.no_form()
    acceptance = parts.b.add_json(
        parts.signoff(
            {
                "kind": "open_item",
                "document": "nda",
                "goal": "nda:rule:example.term-at-most-three-years",
            },
            valid_until="2020-01-01",
        )
    )
    overrides, attestation = parts.variant(
        NDA_TEXT.replace("3 years", "4 years"),
        TERM_SHEET_TEXT.replace("3 years", "4 years"),
        _four_years,
    )
    records["signoffs"] = [*records["signoffs"], acceptance]
    records["attestations"] = [attestation]
    parts.b.write(tmp_path, parts.bundle(records, library=library, **overrides))
    document = cast(list[Obj], cast(Obj, check.check(tmp_path).verdict)["documents"])[0]
    assert [g["id"] for g in cast(list[Obj], document["goals"])] == [
        "nda:rule:example.term-at-most-three-years"
    ]
    assert _codes(cast(list[Obj], document["failures"])) == [
        "core.record.lapsed",
        "core.rule.false",
    ]


def test_an_override_is_listed_and_relied_on_and_changes_nothing() -> None:
    document = _document("final_without_verdict")
    assert document["status"] == "final_eligible"
    overrides = cast(list[str], document["overrides"])
    assert len(overrides) == 1
    whole = _verdict("final_without_verdict")
    assert overrides[0] in cast(list[str], cast(Obj, whole["relied_on"])["signoffs"])
    assert _levels(document) == _levels(_document("clean"))
    assert _document("clean")["overrides"] == []
