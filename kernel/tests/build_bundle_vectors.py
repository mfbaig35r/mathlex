"""Builds the bundle vectors in ``conformance/vectors/bundle/`` (``bundle.md`` §6).

Each case starts from one clean, fully approved bundle and changes exactly one
thing. Run as a script to regenerate; ``test_bundle.py`` fails if the
committed vectors differ from a fresh build.
"""

from __future__ import annotations

import copy
import json
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from bundle_builder import PREFIX, BundleBuilder

from mathlex_kernel.core.canonical import Json

VECTORS = Path(__file__).resolve().parents[2] / "conformance" / "vectors" / "bundle"

Obj = dict[str, Json]

OWNER: Obj = {"by": "owner@example.com", "role": "library-owner"}
REVIEWER: Obj = {"by": "reviewer@example.com", "role": "approver"}
REHEARSAL: Obj = {"by": "rehearsal", "role": "rehearsal"}
AT = "2026-12-09T15:00:00Z"
AS_OF = "2026-12-09"


@dataclass
class Case:
    """One vector: the bundle to write, what to expect, and an optional post-write step."""

    bundle: Json
    expected: dict[str, Any]
    raw_bundle: bytes | None = None
    after_write: Callable[[Path], None] | None = None
    builder: BundleBuilder = field(default_factory=BundleBuilder)


class Parts:
    """The clean bundle, built piece by piece so a case can change one piece."""

    def __init__(self, builder: BundleBuilder) -> None:
        self.b = builder
        self.term_sheet = builder.add(
            b"Term sheet\n\nParty A: Northwind Holdings LLC\nTerm: 3 years\n"
        )
        self.notes = builder.add(b"Prior draft notes.\n")
        self.nda_file = builder.add(
            b"MUTUAL NONDISCLOSURE AGREEMENT\n\nBetween Northwind Holdings LLC and ...\n"
        )
        self.core_manifest_value: Obj = {
            "manifest": "1",
            "package": "core",
            "version": "1.2.0",
            "imports": [],
        }
        self.core_manifest = builder.add_json(self.core_manifest_value)
        self.example_manifest_value: Obj = {
            "manifest": "1",
            "package": "example",
            "version": "0.1.0",
            "imports": [
                {"package": "core", "version": "1.2.0", "manifest": self.core_manifest}
            ],
        }
        self.example_manifest = builder.add_json(self.example_manifest_value)
        self.assumption = builder.add_json(
            {
                "assumption": "1",
                "name": "core.source_currency",
                "by": "associate@example.com",
                "role": "associate",
                "at": AT,
                "statement": "These sources are the current versions.",
                "covers": {
                    "documents": ["nda"],
                    "sources": [self.term_sheet, self.notes],
                },
            }
        )
        self.law_signoff = builder.add_json(
            {
                "signoff": "1",
                **REVIEWER,
                "at": AT,
                "covers": {
                    "kind": "claim",
                    "document": "nda",
                    "claim": "governing_law",
                    "value": "New York",
                },
                "bound": {"type": "example.nda@0.1.0", "sources": [self.term_sheet]},
            }
        )
        self.core_approval = builder.add_json(
            self.approval("core", "1.2.0", self.core_manifest)
        )
        self.example_approval = builder.add_json(
            self.approval("example", "0.1.0", self.example_manifest)
        )
        self.ir_value = self.make_ir()
        self.ir = builder.add_json(self.ir_value)
        self.records: list[Json] = [
            self.law_signoff,
            self.core_approval,
            self.example_approval,
            self.assumption,
        ]

    @staticmethod
    def approval(
        package: str,
        version: str,
        manifest: str,
        *,
        signer: Obj | None = None,
        **extra: Json,
    ) -> Obj:
        return {
            "signoff": "1",
            **(OWNER if signer is None else signer),
            "at": AT,
            "covers": {
                "kind": "package",
                "package": package,
                "version": version,
                "manifest": manifest,
            },
            "bound": {},
            **extra,
        }

    def make_ir(self) -> Obj:
        return {
            "ir": "1",
            "document_type": "example.nda@0.1.0",
            "producer": {"name": "example-drafter", "version": "1.9.0"},
            "claims": [
                {
                    "id": "party_a",
                    "type": "value",
                    "kind": "core.party.name",
                    "at": {"path": ["body", "p", 2], "start": 8, "end": 30},
                    "value": "Northwind Holdings LLC",
                    "evidence": {
                        "source": self.term_sheet,
                        "locator": {"path": ["body", "p", 2], "start": 9, "end": 31},
                        "quote": "Northwind Holdings LLC",
                    },
                },
                {
                    "id": "governing_law",
                    "type": "decided",
                    "kind": "core.option",
                    "at": {"path": ["body", "p", 5], "start": 0, "end": 8},
                    "value": "New York",
                    "evidence": {"signoff": self.law_signoff},
                },
                {
                    "id": "mutual",
                    "type": "assumed",
                    "kind": "core.flag",
                    "at": {"path": ["body", "p", 0], "start": 0, "end": 6},
                    "value": True,
                    "evidence": {"assumption": self.assumption},
                },
            ],
        }

    def trust_root(
        self,
        *,
        authority: Obj | None = None,
        roster: list[Json] | None = None,
        approvers: list[Json] | None = None,
    ) -> str:
        default_approvers: list[Json] = [
            {"namespace": "core", **OWNER},
            {"namespace": "example.*", **OWNER},
        ]
        return self.b.add_json(
            {
                "trust_root": "1",
                "authority": authority
                or {
                    "kind": "ledger",
                    "id": "ledger.example.internal",
                    "statement": "sha256:" + "5" * 64,
                },
                "issued_at": AT,
                "records": self.records if roster is None else roster,
                "approvers": default_approvers if approvers is None else approvers,
            }
        )

    def bundle(self, trust_root: str, **overrides: Json) -> Obj:
        value: Obj = {
            "mathlex_bundle": "1",
            "purpose": "draft",
            "as_of": AS_OF,
            "documents": [
                {
                    "id": "nda",
                    "file": self.nda_file,
                    "media_type": "text/plain",
                    "ir": self.ir,
                    "type": "example.nda@0.1.0",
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
                {
                    "hash": self.term_sheet,
                    "class": "term_sheet",
                    "media_type": "text/plain",
                },
                {
                    "hash": self.notes,
                    "class": "prior_draft",
                    "media_type": "text/plain",
                },
            ],
            "signoffs": [self.law_signoff, self.core_approval, self.example_approval],
            "assumptions": [self.assumption],
            "trust_root": trust_root,
        }
        value.update(overrides)
        return value

    def bundle_with_ir(self, ir_address: str) -> Obj:
        """The clean bundle, with the document pointing at another IR blob."""
        value = self.bundle(self.trust_root())
        documents = cast(list[Json], copy.deepcopy(value["documents"]))
        cast(Obj, documents[0])["ir"] = ir_address
        value["documents"] = documents
        return value

    def mutated_ir(self, mutate: Callable[[list[Obj]], None]) -> str:
        """A copy of the clean IR with its claims changed, added as a blob."""
        value = copy.deepcopy(self.ir_value)
        mutate(cast(list[Obj], value["claims"]))
        return self.b.add_json(value)

    def library(
        self, example_manifest: str, example_version: str = "0.1.0"
    ) -> list[Json]:
        return [
            {"package": "core", "version": "1.2.0", "manifest": self.core_manifest},
            {
                "package": "example",
                "version": example_version,
                "manifest": example_manifest,
            },
        ]


def expect(
    *,
    loads: bool,
    failures: list[str] | None = None,
    rehearsal: bool | None = None,
    unrostered: list[str] | None = None,
    approved: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "loads": loads,
        "rehearsal": rehearsal if loads else None,
        "failures": sorted(failures or []),
        "unrostered": sorted(unrostered or []) if loads else [],
        "approved": sorted(approved or []) if loads else [],
    }


CLEAN = expect(loads=True, rehearsal=False, approved=["core", "example"])
FATAL = {
    code: expect(loads=False, failures=[f"core.bundle.{code}"])
    for code in (
        "missing_bundle",
        "syntax",
        "unsupported_version",
        "schema",
        "missing_blob",
        "hash_mismatch",
        "not_canonical",
        "reference",
        "library_closure",
        "manifest_mismatch",
    )
}
CORE_ONLY = expect(loads=True, rehearsal=False, approved=["core"])


def _delete_blob(address: str) -> Callable[[Path], None]:
    def go(root: Path) -> None:
        (root / "blobs" / address[len(PREFIX) :]).unlink()

    return go


def _corrupt_blob(address: str) -> Callable[[Path], None]:
    def go(root: Path) -> None:
        (root / "blobs" / address[len(PREFIX) :]).write_bytes(b"not the bytes hashed\n")

    return go


def _set_confidence(claims: list[Obj]) -> None:
    claims[0]["confidence"] = "0.99"


def _dangling_source(claims: list[Obj]) -> None:
    cast(Obj, claims[0]["evidence"])["source"] = "sha256:" + "9" * 64


def _cite_assumption_as_signoff(claims: list[Obj]) -> None:
    evidence = cast(Obj, claims[2]["evidence"])
    claims[1]["evidence"] = {"signoff": evidence["assumption"]}


def _approval_case(p: Parts, approval: str, *, manifest: str | None = None) -> Obj:
    """The clean bundle with the example approval replaced by ``approval``."""
    p.records = [p.law_signoff, p.core_approval, approval, p.assumption]
    overrides: Obj = {"signoffs": [p.law_signoff, p.core_approval, approval]}
    if manifest is not None:
        overrides["library"] = p.library(manifest)
    return p.bundle(p.trust_root(), **overrides)


def _case(name: str) -> Case:
    b = BundleBuilder()
    p = Parts(b)
    cases: dict[str, Callable[[], Case]] = {
        "clean": lambda: Case(p.bundle(p.trust_root()), CLEAN, builder=b),
        "rehearsal": lambda: _rehearsal(p, b),
        "approval-wildcard-namespace": lambda: Case(
            p.bundle(p.trust_root(approvers=[{"namespace": "*", **OWNER}])),
            CLEAN,
            builder=b,
        ),
        "missing-bundle-json": lambda: Case(
            {},
            FATAL["missing_bundle"],
            builder=BundleBuilder(),
            after_write=lambda root: (root / "bundle.json").unlink(),
        ),
        "syntax": lambda: Case(
            p.bundle(p.trust_root()),
            FATAL["syntax"],
            raw_bundle=b"{ not json",
            builder=b,
        ),
        "unsupported-version": lambda: Case(
            p.bundle(p.trust_root(), mathlex_bundle="2"),
            FATAL["unsupported_version"],
            builder=b,
        ),
        "bundle-schema": lambda: Case(
            p.bundle(p.trust_root(), check_level="Matched"), FATAL["schema"], builder=b
        ),
        "missing-blob": lambda: Case(
            p.bundle(p.trust_root()),
            FATAL["missing_blob"],
            after_write=_delete_blob(p.notes),
            builder=b,
        ),
        "hash-mismatch": lambda: Case(
            p.bundle(p.trust_root()),
            FATAL["hash_mismatch"],
            after_write=_corrupt_blob(p.term_sheet),
            builder=b,
        ),
        "not-canonical-ir": lambda: Case(
            p.bundle_with_ir(b.add(json.dumps(p.ir_value, indent=2).encode("utf-8"))),
            FATAL["not_canonical"],
            builder=b,
        ),
        "ir-schema": lambda: Case(
            p.bundle_with_ir(p.mutated_ir(_set_confidence)), FATAL["schema"], builder=b
        ),
        "record-schema": lambda: _record_schema(p, b),
        "manifest-schema": lambda: Case(
            p.bundle(
                p.trust_root(),
                library=p.library(
                    b.add_json({**p.example_manifest_value, "owners": []})
                ),
            ),
            FATAL["schema"],
            builder=b,
        ),
        "unrostered-signoff": lambda: Case(
            p.bundle(
                p.trust_root(roster=[p.core_approval, p.example_approval, p.assumption])
            ),
            expect(
                loads=True,
                rehearsal=False,
                failures=["core.bundle.unrostered_record"],
                unrostered=[p.law_signoff],
                approved=["core", "example"],
            ),
            builder=b,
        ),
        "dangling-source": lambda: Case(
            p.bundle_with_ir(p.mutated_ir(_dangling_source)),
            FATAL["reference"],
            builder=b,
        ),
        "wrong-record-kind": lambda: Case(
            p.bundle_with_ir(p.mutated_ir(_cite_assumption_as_signoff)),
            FATAL["reference"],
            builder=b,
        ),
        "library-closure": lambda: _library_closure(p, b),
        "duplicate-package": lambda: Case(
            p.bundle(
                p.trust_root(),
                library=[
                    p.library(p.example_manifest)[0],
                    *p.library(p.example_manifest),
                ],
            ),
            FATAL["library_closure"],
            builder=b,
        ),
        "manifest-mismatch": lambda: Case(
            p.bundle(p.trust_root(), library=p.library(p.example_manifest, "0.2.0")),
            FATAL["manifest_mismatch"],
            builder=b,
        ),
        "unapproved-package": lambda: _unapproved(p, b),
        "approval-wrong-signer": lambda: Case(
            _approval_case(
                p,
                b.add_json(
                    p.approval(
                        "example",
                        "0.1.0",
                        p.example_manifest,
                        signer={"by": "stranger@example.com", "role": "library-owner"},
                    )
                ),
            ),
            CORE_ONLY,
            builder=b,
        ),
        "approval-revoked": lambda: _revoked(p, b),
        "approval-expired": lambda: Case(
            _approval_case(
                p,
                b.add_json(
                    p.approval(
                        "example", "0.1.0", p.example_manifest, valid_until="2026-11-30"
                    )
                ),
            ),
            CORE_ONLY,
            builder=b,
        ),
        "owners-narrowing": lambda: _owners_narrowing(p, b),
    }
    return cases[name]()


def _rehearsal(p: Parts, b: BundleBuilder) -> Case:
    core = b.add_json(p.approval("core", "1.2.0", p.core_manifest, signer=REHEARSAL))
    example = b.add_json(
        p.approval("example", "0.1.0", p.example_manifest, signer=REHEARSAL)
    )
    p.records = [p.law_signoff, p.assumption, core, example]
    root = p.trust_root(
        authority={"kind": "rehearsal", "id": "rehearsal"},
        approvers=[{"namespace": "*", **REHEARSAL}],
    )
    bundle = p.bundle(root, signoffs=[p.law_signoff, core, example])
    return Case(
        bundle,
        expect(loads=True, rehearsal=True, approved=["core", "example"]),
        builder=b,
    )


def _record_schema(p: Parts, b: BundleBuilder) -> Case:
    broken = b.add_json(
        {
            "signoff": "1",
            "by": "x",
            "role": "y",
            "at": AT,
            "covers": {
                "kind": "claim",
                "document": "nda",
                "claim": "governing_law",
                "value": "New York",
            },
        }
    )
    p.records = [*p.records, broken]
    bundle = p.bundle(
        p.trust_root(),
        signoffs=[p.law_signoff, p.core_approval, p.example_approval, broken],
    )
    return Case(bundle, FATAL["schema"], builder=b)


def _library_closure(p: Parts, b: BundleBuilder) -> Case:
    other_core = b.add_json(
        {"manifest": "1", "package": "core", "version": "1.3.0", "imports": []}
    )
    example_value = copy.deepcopy(p.example_manifest_value)
    example_value["imports"] = [
        {"package": "core", "version": "1.3.0", "manifest": other_core}
    ]
    example = b.add_json(example_value)
    approval = b.add_json(p.approval("example", "0.1.0", example))
    return Case(
        _approval_case(p, approval, manifest=example),
        FATAL["library_closure"],
        builder=b,
    )


def _unapproved(p: Parts, b: BundleBuilder) -> Case:
    p.records = [p.law_signoff, p.core_approval, p.assumption]
    bundle = p.bundle(p.trust_root(), signoffs=[p.law_signoff, p.core_approval])
    return Case(bundle, CORE_ONLY, builder=b)


def _revoked(p: Parts, b: BundleBuilder) -> Case:
    revocation = b.add_json(
        {
            "revocation": "1",
            **OWNER,
            "at": "2026-12-09T16:00:00Z",
            "revokes": p.example_approval,
            "reason": "Approved the wrong manifest.",
        }
    )
    p.records = [*p.records, revocation]
    return Case(
        p.bundle(p.trust_root(), revocations=[revocation]), CORE_ONLY, builder=b
    )


def _owners_narrowing(p: Parts, b: BundleBuilder) -> Case:
    narrowed_value = copy.deepcopy(p.example_manifest_value)
    narrowed_value["owners"] = [
        {"by": "someone-else@example.com", "role": "library-owner"}
    ]
    narrowed = b.add_json(narrowed_value)
    approval = b.add_json(p.approval("example", "0.1.0", narrowed))
    return Case(_approval_case(p, approval, manifest=narrowed), CORE_ONLY, builder=b)


CASES = [
    "clean",
    "rehearsal",
    "approval-wildcard-namespace",
    "missing-bundle-json",
    "syntax",
    "unsupported-version",
    "bundle-schema",
    "missing-blob",
    "hash-mismatch",
    "not-canonical-ir",
    "ir-schema",
    "record-schema",
    "manifest-schema",
    "unrostered-signoff",
    "dangling-source",
    "wrong-record-kind",
    "library-closure",
    "duplicate-package",
    "manifest-mismatch",
    "unapproved-package",
    "approval-wrong-signer",
    "approval-revoked",
    "approval-expired",
    "owners-narrowing",
]


def build(root: Path) -> None:
    """Write every case under ``root``, replacing what is there."""
    if root.exists():
        shutil.rmtree(root)
    for name in CASES:
        case = _case(name)
        folder = root / name
        case.builder.write(folder, case.bundle, raw_bundle=case.raw_bundle)
        if case.after_write is not None:
            case.after_write(folder)
        (folder / "expected.json").write_bytes(
            (json.dumps(case.expected, indent=2, sort_keys=True) + "\n").encode("utf-8")
        )


def main() -> int:
    build(VECTORS)
    sys.stdout.write(f"wrote {len(CASES)} bundle vectors to {VECTORS}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
