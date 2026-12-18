"""Builds the verdict vectors in ``conformance/vectors/verdict/`` (``verdict.md`` §7).

Each case is a complete bundle directory plus ``verdict.json``, the canonical
verdict the kernel must emit for it. Cases start from one clean mutual NDA,
a plain-text document checked against a two-package library, and change one
thing each. Run as a script to regenerate; ``test_verdict.py`` fails if the
committed vectors differ from a fresh build.
"""

from __future__ import annotations

import copy
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from bundle_builder import BundleBuilder

from mathlex_kernel import check
from mathlex_kernel.core import canonical
from mathlex_kernel.core.canonical import Json

VECTORS = Path(__file__).resolve().parents[2] / "conformance" / "vectors" / "verdict"

Obj = dict[str, Json]

OWNER: Obj = {"by": "owner@example.com", "role": "library-owner"}
REVIEWER: Obj = {"by": "reviewer@example.com", "role": "approver"}
ASSOCIATE: Obj = {"by": "associate@example.com", "role": "associate"}
AT = "2026-12-09T15:00:00Z"
AS_OF = "2026-12-09"
TEXT = "text/plain"
TYPE = "example.nda@0.1.0"

NDA = (
    "# Mutual Nondisclosure Agreement\n\n"
    "This Agreement is between Northwind Holdings LLC and Contoso Ltd.\n\n"
    "The confidentiality term is 3 years.\n\n"
    "Governing law: New York.\n\n"
    "Neither party may hire the other's staff during the term.\n"
)
FORM = (
    "# Title\n\n"
    "This Agreement is between Northwind Holdings LLC and Contoso Ltd.\n\n"
    "The confidentiality term is 3 years.\n\n"
    "Governing law: New York.\n\n"
    "Neither party may hire the other's staff during the term.\n"
)
TERM_SHEET = "Term sheet\n\nParty A: Northwind Holdings LLC\n\nParty B: Contoso Ltd.\n\nTerm: 3 years\n"


@dataclass
class Case:
    name: str
    bundle: Obj
    builder: BundleBuilder


#: The authority the vectors' roots name: a ledger that has published its statement
#: (ADR 0015), so the vectors exercise real verdicts; `unstated_authority` is the one
#: without.
LEDGER: Obj = {
    "kind": "ledger",
    "id": "ledger.example.internal",
    "statement": "sha256:" + "5" * 64,
}


class Parts:
    """The clean bundle, built piece by piece so a case can change one piece."""

    def __init__(self) -> None:
        b = self.b = BundleBuilder()
        self.term_sheet = b.add(TERM_SHEET.encode())
        self.nda = b.add(NDA.encode())
        self.form = b.add(FORM.encode())
        self.form_spec = b.add_json({"holes": {"h:Title": "title"}})
        self.policy = b.add_json(
            {
                "signoff_roles": {
                    "claim": ["approver"],
                    "open_item": ["approver"],
                    "deviation": ["approver"],
                    "final_without_verdict": ["approver"],
                    "package": ["library-owner"],
                },
                "assumption_roles": {"core.source_currency": ["associate"]},
            }
        )
        self.schema_value: Obj = {
            "claims": {
                "title": {"kind": "core.text", "required": True},
                "party_a": {"kind": "core.party.name", "required": True},
                "counterparty": {"kind": "core.party.name", "required": True},
                "term_years": {"kind": "core.integer", "required": True},
                "term_unit": {"kind": "core.text", "required": True},
                "governing_law": {"kind": "core.option", "required": True},
                "non_solicit_scope": {"kind": "core.text"},
                "notice_address": {"kind": "core.text"},
            },
            "rules": [
                {
                    "id": "example.term-at-most-three-years",
                    "holds": {
                        "op": "core.le",
                        "args": [{"claim": "term_years"}, {"number": "3"}],
                    },
                    "explain": "The confidentiality term is at most three years.",
                }
            ],
        }
        self.schema = b.add_json(self.schema_value)
        self.set_schema = b.add_json(
            {
                "members": {"example.nda": {"min": 1, "max": 2}},
                "rules": [
                    {
                        "id": "example.three-documents",
                        "holds": {
                            "op": "core.eq",
                            "args": [
                                {"op": "core.count", "args": [{"claim": "*:party_a"}]},
                                {"number": "3"},
                            ],
                        },
                        "explain": "The set has three documents.",
                    }
                ],
            }
        )
        self.core_manifest = b.add_json(
            {"manifest": "1", "package": "core", "version": "1.2.0", "imports": []}
        )
        self.example_manifest_value: Obj = {
            "manifest": "1",
            "package": "example",
            "version": "0.1.0",
            "imports": [
                {"package": "core", "version": "1.2.0", "manifest": self.core_manifest}
            ],
            "types": [
                {
                    "name": "example.nda",
                    "definition": self.schema,
                    "form": self.form,
                    "form_media_type": TEXT,
                    "form_spec": self.form_spec,
                }
            ],
            "sets": [{"name": "example.nda_pair", "definition": self.set_schema}],
            "policy": self.policy,
        }
        self.example_manifest = b.add_json(self.example_manifest_value)
        self.currency = b.add_json(
            {
                "assumption": "1",
                "name": "core.source_currency",
                **ASSOCIATE,
                "at": AT,
                "statement": "The term sheet is the current version.",
                "covers": {},
            }
        )
        self.unit_assumption = b.add_json(
            {
                "assumption": "1",
                "name": "example.term_unit",
                **ASSOCIATE,
                "at": AT,
                "statement": "Confidentiality terms are stated in whole years.",
                "covers": {},
            }
        )
        self.title_signoff = b.add_json(
            self.signoff(
                {
                    "kind": "claim",
                    "document": "nda",
                    "claim": "title",
                    "value": "Mutual Nondisclosure Agreement",
                }
            )
        )
        self.law_signoff = b.add_json(
            self.signoff(
                {
                    "kind": "claim",
                    "document": "nda",
                    "claim": "governing_law",
                    "value": "New York",
                }
            )
        )
        self.attestation_value: Obj = {
            "attestation": "1",
            "model": {"name": "example-model", "version": "2026-06"},
            "template": {"id": "example.non_solicit_scope", "version": "1.0.0"},
            "at": AT,
            "covers": {"document": "nda", "claim": "non_solicit_scope"},
            "source": self.nda,
            "locator": {"path": ["body", "p", 4], "start": 0, "end": 57},
            "question": "Whose staff may neither party hire?",
            "answer": "the other's staff",
            "quote": "may hire the other's staff",
        }
        self.attestation = b.add_json(self.attestation_value)
        self.core_approval = b.add_json(
            self.approval("core", "1.2.0", self.core_manifest)
        )
        self.example_approval = b.add_json(
            self.approval("example", "0.1.0", self.example_manifest)
        )
        self.ir_value = self.make_ir()
        self.ir = b.add_json(self.ir_value)

    @staticmethod
    def signoff(covers: Obj, signer: Obj | None = None, **extra: Json) -> Obj:
        return {
            "signoff": "1",
            **(REVIEWER if signer is None else signer),
            "at": AT,
            "covers": covers,
            "bound": {"type": TYPE},
            **extra,
        }

    @staticmethod
    def approval(package: str, version: str, manifest: str) -> Obj:
        return {
            "signoff": "1",
            **OWNER,
            "at": AT,
            "covers": {
                "kind": "package",
                "package": package,
                "version": version,
                "manifest": manifest,
            },
            "bound": {},
        }

    def make_ir(self) -> Obj:
        def value(
            claim_id: str, kind: str, at: Obj, val: Json, locator: Obj, quote: str
        ) -> Obj:
            return {
                "id": claim_id,
                "type": "value",
                "kind": kind,
                "at": at,
                "value": val,
                "evidence": {
                    "source": self.term_sheet,
                    "locator": locator,
                    "quote": quote,
                },
            }

        return {
            "ir": "1",
            "document_type": TYPE,
            "producer": {"name": "example-drafter", "version": "1.9.0"},
            "claims": [
                {
                    "id": "title",
                    "type": "decided",
                    "kind": "core.text",
                    "at": {"path": ["body", "p", 0]},
                    "value": "Mutual Nondisclosure Agreement",
                    "evidence": {"signoff": self.title_signoff},
                },
                value(
                    "party_a",
                    "core.party.name",
                    {"path": ["body", "p", 1], "start": 26, "end": 48},
                    "Northwind Holdings LLC",
                    {"path": ["body", "p", 1], "start": 9, "end": 31},
                    "Northwind Holdings LLC",
                ),
                value(
                    "counterparty",
                    "core.party.name",
                    {"path": ["body", "p", 1], "start": 53, "end": 65},
                    "Contoso Ltd.",
                    {"path": ["body", "p", 2], "start": 9, "end": 21},
                    "Contoso Ltd.",
                ),
                value(
                    "term_years",
                    "core.integer",
                    {"path": ["body", "p", 2], "start": 28, "end": 29},
                    3,
                    {"path": ["body", "p", 3], "start": 6, "end": 7},
                    "3",
                ),
                {
                    "id": "term_unit",
                    "type": "assumed",
                    "kind": "core.text",
                    "at": {"path": ["body", "p", 2], "start": 30, "end": 35},
                    "value": "years",
                    "evidence": {"assumption": self.unit_assumption},
                },
                {
                    "id": "governing_law",
                    "type": "decided",
                    "kind": "core.option",
                    "at": {"path": ["body", "p", 3], "start": 15, "end": 23},
                    "value": "New York",
                    "evidence": {"signoff": self.law_signoff},
                },
                {
                    "id": "non_solicit_scope",
                    "type": "attested",
                    "kind": "core.text",
                    "at": {"path": ["body", "p", 4], "start": 23, "end": 40},
                    "value": "the other's staff",
                    "evidence": {"attestation": self.attestation},
                },
            ],
        }

    def records(self) -> dict[str, list[str]]:
        return {
            "signoffs": [
                self.title_signoff,
                self.law_signoff,
                self.core_approval,
                self.example_approval,
            ],
            "assumptions": [self.currency, self.unit_assumption],
            "attestations": [self.attestation],
        }

    def trust_root(
        self, records: dict[str, list[str]], *, authority: Obj | None = None
    ) -> str:
        return self.b.add_json(
            {
                "trust_root": "1",
                "authority": authority or LEDGER,
                "issued_at": AT,
                "records": [a for addresses in records.values() for a in addresses],
                "approvers": [
                    {"namespace": "core", **OWNER},
                    {"namespace": "example.*", **OWNER},
                ],
            }
        )

    def bundle(
        self, records: dict[str, list[str]] | None = None, **overrides: Json
    ) -> Obj:
        records = self.records() if records is None else records
        value: Obj = {
            "mathlex_bundle": "1",
            "purpose": "draft",
            "as_of": AS_OF,
            "documents": [
                {
                    "id": "nda",
                    "file": self.nda,
                    "media_type": TEXT,
                    "ir": self.ir,
                    "type": TYPE,
                }
            ],
            "library": [
                {"package": "core", "version": "1.2.0", "manifest": self.core_manifest},
                {
                    "package": "example",
                    "version": "0.1.0",
                    "manifest": self.example_manifest,
                },
            ],
            "sources": [
                {"hash": self.term_sheet, "class": "term_sheet", "media_type": TEXT}
            ],
            "trust_root": self.trust_root(
                records, authority=cast(Obj | None, overrides.pop("authority", None))
            ),
        }
        for key, addresses in records.items():
            value[key] = list(addresses)
        value.update(overrides)
        return value

    def document(self, **changes: Json) -> Obj:
        entry: Obj = {
            "id": "nda",
            "file": self.nda,
            "media_type": TEXT,
            "ir": self.ir,
            "type": TYPE,
        }
        entry.update(changes)
        return entry

    def no_form(self) -> tuple[list[Json], dict[str, list[str]]]:
        """The library with the example type defined without a form, and its approvals."""
        manifest = dict(self.example_manifest_value)
        manifest["types"] = [{"name": "example.nda", "definition": self.schema}]
        address = self.b.add_json(manifest)
        approval = self.b.add_json(self.approval("example", "0.1.0", address))
        records = self.records()
        records["signoffs"] = [
            self.title_signoff,
            self.law_signoff,
            self.core_approval,
            approval,
        ]
        library: list[Json] = [
            {"package": "core", "version": "1.2.0", "manifest": self.core_manifest},
            {"package": "example", "version": "0.1.0", "manifest": address},
        ]
        return library, records

    def with_kind(self, kind: Obj, render: Obj) -> Obj:
        """The clean bundle with ``term_years`` of the kind ``example.years``, which the
        example package defines as ``kind`` with the renderer ``render`` (ADR 0016)."""
        schema = copy.deepcopy(self.schema_value)
        cast(Obj, cast(Obj, schema["claims"])["term_years"])["kind"] = "example.years"
        manifest = dict(self.example_manifest_value)
        manifest["types"] = [
            {**entry, "definition": self.b.add_json(schema)}
            for entry in cast(list[Obj], manifest["types"])
        ]
        manifest["derivations"] = self.b.add_json({"years": render})
        manifest["kinds"] = self.b.add_json({"example.years": kind})
        address = self.b.add_json(manifest)
        records = self.records()
        records["signoffs"] = [
            *(a for a in records["signoffs"] if a != self.example_approval),
            self.b.add_json(self.approval("example", "0.1.0", address)),
        ]

        def change(claims: list[Obj]) -> None:
            _claim(claims, "term_years")["kind"] = "example.years"

        return self.bundle(
            records,
            library=[
                {"package": "core", "version": "1.2.0", "manifest": self.core_manifest},
                {"package": "example", "version": "0.1.0", "manifest": address},
            ],
            documents=[self.document(ir=self.mutated_ir(change))],
        )

    def recited(self, file: str, document_text: str) -> str:
        """The clean attestation, citing another file and the whole of its last paragraph."""
        attestation = dict(self.attestation_value)
        attestation["source"] = file
        last = document_text.strip("\n").split("\n\n")[-1]
        attestation["locator"] = {
            "path": ["body", "p", 4],
            "start": 0,
            "end": len(last),
        }
        return self.b.add_json(attestation)

    def variant(
        self,
        document_text: str,
        sheet_text: str | None = None,
        mutate: Callable[[list[Obj]], None] | None = None,
    ) -> tuple[Obj, str]:
        """Bundle overrides for a changed document: its file, a re-cited attestation,
        its IR, and a changed term sheet when given. Returns the attestation address too."""
        file = self.b.add(document_text.encode())
        attestation = self.recited(file, document_text)
        sheet = None if sheet_text is None else self.b.add(sheet_text.encode())

        def change(claims: list[Obj]) -> None:
            _claim(claims, "non_solicit_scope")["evidence"] = {
                "attestation": attestation
            }
            if sheet is not None:
                for claim in claims:
                    evidence = cast(Obj, claim["evidence"])
                    if evidence.get("source") == self.term_sheet:
                        evidence["source"] = sheet
            if mutate is not None:
                mutate(claims)

        overrides: Obj = {
            "documents": [self.document(file=file, ir=self.mutated_ir(change))]
        }
        if sheet is not None:
            overrides["sources"] = [
                {"hash": sheet, "class": "term_sheet", "media_type": TEXT}
            ]
        return overrides, attestation

    def mutated_ir(self, mutate: Callable[[list[Obj]], None]) -> str:
        value = copy.deepcopy(self.ir_value)
        mutate(cast(list[Obj], value["claims"]))
        return self.b.add_json(value)

    def with_records(self, **extra: list[str]) -> dict[str, list[str]]:
        records = self.records()
        for key, addresses in extra.items():
            records[key] = records.get(key, []) + addresses
        return records


# --------------------------------------------------------------------------
# Cases
# --------------------------------------------------------------------------


def _claim(claims: list[Obj], claim_id: str) -> Obj:
    return next(c for c in claims if c["id"] == claim_id)


def _wrong_quote(claims: list[Obj]) -> None:
    cast(Obj, _claim(claims, "party_a")["evidence"])["quote"] = (
        "Northwind Holdings Inc."
    )


def _four_years(claims: list[Obj]) -> None:
    term = _claim(claims, "term_years")
    term["value"] = 4
    cast(Obj, term["evidence"])["quote"] = "4"


def _drop_counterparty(claims: list[Obj]) -> None:
    claims.remove(_claim(claims, "counterparty"))


def _wrong_answer(claims: list[Obj]) -> None:
    claim = _claim(claims, "non_solicit_scope")
    claim["value"] = "the other's"
    cast(Obj, claim["at"])["end"] = 34


def clean(p: Parts) -> Obj:
    return p.bundle()


def final_requested(p: Parts) -> Obj:
    return p.bundle(purpose="final")


def rehearsal(p: Parts) -> Obj:
    return p.bundle(authority={"kind": "rehearsal", "id": "rehearsal"})


#: The term sheet, declared a text layer of a (pretend) scan: ADR 0004, D5.
SCAN = "sha256:" + "6" * 64
LAYER: Obj = {
    "of": SCAN,
    "method": {"engine": "tesseract", "version": "5.5.5", "settings": "eng, psm 3"},
}


def _layered(p: Parts, records: dict[str, list[str]] | None = None) -> Obj:
    return p.bundle(
        records,
        sources=[
            {
                "hash": p.term_sheet,
                "class": "term_sheet",
                "media_type": TEXT,
                "layer": LAYER,
            }
        ],
    )


def _party_a_locator(p: Parts) -> Json:
    ir = cast(Obj, canonical.loads(p.b.blobs[p.ir]))
    claim = _claim(cast(list[Obj], ir["claims"]), "party_a")
    return cast(Obj, claim["evidence"])["locator"]


def text_layer_unconfirmed(p: Parts) -> Obj:
    """Every claim citing the layer stops at Assumed (capped_by text_layer)."""
    return _layered(p)


def text_layer_confirmed(p: Parts) -> Obj:
    """A sign-off confirms the layer at party_a's locator: that claim is not capped."""
    confirmation = p.b.add_json(
        p.signoff(
            {
                "kind": "text_layer",
                "document": "nda",
                "source": p.term_sheet,
                "locators": [_party_a_locator(p)],
            }
        )
    )
    return _layered(p, p.with_records(signoffs=[confirmation]))


def text_layer_lapsed_confirmation(p: Parts) -> Obj:
    """The confirmation lapsed before the as-of date: it confirms nothing, and
    party_a reports it, so the claim is Open (never a silent lapse)."""
    confirmation = p.b.add_json(
        p.signoff(
            {
                "kind": "text_layer",
                "document": "nda",
                "source": p.term_sheet,
                "locators": [_party_a_locator(p)],
            },
            valid_until="2026-01-01",
        )
    )
    return _layered(p, p.with_records(signoffs=[confirmation]))


def text_layer_reconfirmed(p: Parts) -> Obj:
    """A current confirmation and an earlier one that lapsed, for the same locator:
    the current one counts, and the lapsed one is not reported."""
    covers: Obj = {
        "kind": "text_layer",
        "document": "nda",
        "source": p.term_sheet,
        "locators": [_party_a_locator(p)],
    }
    current = p.b.add_json(p.signoff(covers))
    lapsed = p.b.add_json(p.signoff(covers, valid_until="2026-01-01"))
    return _layered(p, p.with_records(signoffs=[current, lapsed]))


def text_layer_wrong_source(p: Parts) -> Obj:
    """A confirmation of a layer the bundle does not have binds to nothing: not in
    force, and party_a says so."""
    confirmation = p.b.add_json(
        p.signoff(
            {
                "kind": "text_layer",
                "document": "nda",
                "source": SCAN,
                "locators": [_party_a_locator(p)],
            }
        )
    )
    return _layered(p, p.with_records(signoffs=[confirmation]))


def unstated_authority(p: Parts) -> Obj:
    """A ledger that has published no statement: a rehearsal in all but name."""
    return p.bundle(authority={"kind": "ledger", "id": "ledger.example.internal"})


def open_value(p: Parts) -> Obj:
    return p.bundle(
        purpose="final", documents=[p.document(ir=p.mutated_ir(_wrong_quote))]
    )


def accepted_open_item(p: Parts) -> Obj:
    acceptance = p.b.add_json(
        p.signoff({"kind": "open_item", "document": "nda", "goal": "nda:party_a"})
    )
    return p.bundle(
        p.with_records(signoffs=[acceptance]),
        documents=[p.document(ir=p.mutated_ir(_wrong_quote))],
    )


def no_source_currency(p: Parts) -> Obj:
    records = p.records()
    records["assumptions"] = [p.unit_assumption]
    return p.bundle(records)


def unapproved_package(p: Parts) -> Obj:
    records = p.records()
    records["signoffs"] = [p.title_signoff, p.law_signoff, p.core_approval]
    return p.bundle(records)


def obligation_and_rule(p: Parts) -> Obj:
    """A required claim missing and a rule that does not hold, on the type without its form."""
    library, records = p.no_form()

    def mutate(claims: list[Obj]) -> None:
        _four_years(claims)
        _drop_counterparty(claims)

    overrides, attestation = p.variant(
        NDA.replace("3 years", "4 years"),
        TERM_SHEET.replace("3 years", "4 years"),
        mutate,
    )
    records["attestations"] = [attestation]
    return p.bundle(records, library=library, **overrides)


def accepted_rule(p: Parts) -> Obj:
    library, records = p.no_form()
    acceptance = p.b.add_json(
        p.signoff(
            {
                "kind": "open_item",
                "document": "nda",
                "goal": "nda:rule:example.term-at-most-three-years",
            }
        )
    )
    overrides, attestation = p.variant(
        NDA.replace("3 years", "4 years"),
        TERM_SHEET.replace("3 years", "4 years"),
        _four_years,
    )
    records["signoffs"] = records["signoffs"] + [acceptance]
    records["attestations"] = [attestation]
    return p.bundle(records, library=library, **overrides)


def wrong_attestation(p: Parts) -> Obj:
    return p.bundle(documents=[p.document(ir=p.mutated_ir(_wrong_answer))])


def unknown_type(p: Parts) -> Obj:
    return p.bundle(documents=[p.document(type="example.lease@0.1.0")])


def unreadable_document(p: Parts) -> Obj:
    broken = p.b.add(b"\x00 not text")
    return p.bundle(documents=[p.document(file=broken)])


def form_deviation(p: Parts) -> Obj:
    overrides, attestation = p.variant(NDA.replace("during the term", "for two years"))
    records = p.records()
    records["attestations"] = [attestation]
    return p.bundle(records, **overrides)


def accepted_deviation(p: Parts) -> Obj:
    overrides, attestation = p.variant(NDA.replace("during the term", "for two years"))
    acceptance = p.b.add_json(
        p.signoff(
            {
                "kind": "deviation",
                "document": "nda",
                "at": {"path": ["body", "p", 4]},
                "text": "Neither party may hire the other's staff for two years.",
            }
        )
    )
    records = p.with_records(signoffs=[acceptance])
    records["attestations"] = [attestation]
    return p.bundle(records, **overrides)


def document_set(p: Parts, count: int = 2) -> Obj:
    """Clean documents of the same type: two, which the set admits but its rule wants
    three of; or three, which its rule wants but its membership does not admit."""
    documents: list[Json] = [p.document()]
    signoffs: list[str] = []
    for name in ["other", "third"][: count - 1]:
        title = p.b.add_json(
            p.signoff(
                {
                    "kind": "claim",
                    "document": name,
                    "claim": "title",
                    "value": "Mutual Nondisclosure Agreement",
                }
            )
        )
        law = p.b.add_json(
            p.signoff(
                {
                    "kind": "claim",
                    "document": name,
                    "claim": "governing_law",
                    "value": "New York",
                }
            )
        )
        signoffs += [title, law]

        def mutate(claims: list[Obj], title: str = title, law: str = law) -> None:
            claims.remove(_claim(claims, "non_solicit_scope"))
            _claim(claims, "title")["evidence"] = {"signoff": title}
            _claim(claims, "governing_law")["evidence"] = {"signoff": law}

        documents.append(
            {
                "id": name,
                "file": p.nda,
                "media_type": TEXT,
                "ir": p.mutated_ir(mutate),
                "type": TYPE,
            }
        )
    return p.bundle(
        p.with_records(signoffs=signoffs),
        documents=documents,
        set_type="example.nda_pair@0.1.0",
    )


def set_members(p: Parts) -> Obj:
    return document_set(p, 3)


def final_without_verdict(p: Parts) -> Obj:
    """A clean document with an in-force override sign-off (D3), listed in overrides."""
    override = p.b.add_json(
        p.signoff(
            {
                "kind": "final_without_verdict",
                "document": "nda",
                "reason": "Client instructed delivery before the term sheet was countersigned.",
            }
        )
    )
    return p.bundle(p.with_records(signoffs=[override]))


DIGITS: Obj = {
    "params": ["value"],
    "body": {
        "op": "core.format",
        "args": [{"param": "value"}],
        "opts": {"pattern": "{n}", "names": ["n"]},
    },
}


def named_kind(p: Parts) -> Obj:
    """ADR 0016: a kind the package defines, rendered by its own derivation."""
    return p.with_kind({"type": "number", "render": "years"}, DIGITS)


def kind_renders_otherwise(p: Parts) -> Obj:
    """The kind's renderer writes the number in words; the document shows digits."""
    words: Obj = {
        "params": ["value"],
        "body": {"op": "core.integer_words", "args": [{"param": "value"}]},
    }
    return p.with_kind({"type": "number", "render": "years"}, words)


def kind_misread(p: Parts) -> Obj:
    """The kind says its values are dates; 3 is not one."""
    return p.with_kind({"type": "date"}, DIGITS)


def blank_assumed(p: Parts) -> Obj:
    """The term's unit left blank: its assumption stands, and there is nothing to show."""

    def blank(claims: list[Obj]) -> None:
        _claim(claims, "term_unit")["value"] = None

    return p.bundle(documents=[p.document(ir=p.mutated_ir(blank))])


def unknown_set(p: Parts) -> Obj:
    return p.bundle(set_type="example.closing_set@0.1.0")


CASES: dict[str, Callable[[Parts], Obj]] = {
    "clean": clean,
    "final_requested": final_requested,
    "rehearsal": rehearsal,
    "unstated_authority": unstated_authority,
    "text_layer_unconfirmed": text_layer_unconfirmed,
    "text_layer_confirmed": text_layer_confirmed,
    "text_layer_lapsed_confirmation": text_layer_lapsed_confirmation,
    "text_layer_reconfirmed": text_layer_reconfirmed,
    "text_layer_wrong_source": text_layer_wrong_source,
    "open_value": open_value,
    "accepted_open_item": accepted_open_item,
    "no_source_currency": no_source_currency,
    "unapproved_package": unapproved_package,
    "obligation_and_rule": obligation_and_rule,
    "accepted_rule": accepted_rule,
    "wrong_attestation": wrong_attestation,
    "unknown_type": unknown_type,
    "unreadable_document": unreadable_document,
    "form_deviation": form_deviation,
    "accepted_deviation": accepted_deviation,
    "document_set": document_set,
    "set_members": set_members,
    "unknown_set": unknown_set,
    "blank_assumed": blank_assumed,
    "named_kind": named_kind,
    "kind_renders_otherwise": kind_renders_otherwise,
    "kind_misread": kind_misread,
    "final_without_verdict": final_without_verdict,
}


def build(root: Path) -> None:
    """Write every case under ``root``: the bundle, then the verdict the kernel gives it."""
    for name, make in CASES.items():
        parts = Parts()
        folder = root / name
        if folder.exists():
            shutil.rmtree(folder)
        parts.b.write(folder, make(parts))
        result = check.check(folder)
        assert result.verdict is not None, (name, [f.message for f in result.failures])
        (folder / "verdict.json").write_bytes(result.canonical)


def main() -> int:
    build(VECTORS)
    sys.stdout.write(f"wrote {len(CASES)} verdict vectors to {VECTORS}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
