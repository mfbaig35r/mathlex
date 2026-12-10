"""Builds the corpus cases under ``corpus/synthetic/`` and the forms under
``corpus/library`` (M1 PR 1.14).

Every case is data: a ``case.json``, the documents and sources it names (text,
docx, xlsx), the claim IR and the records. ``mathlex corpus run`` builds each
into a bundle with a rehearsal trust root, checks it, and compares the verdict
bytes with ``expected_verdict.json`` (written by ``--update``). Run this
module to regenerate the inputs; ``test_corpus_sources.py`` fails when the
committed inputs differ from a fresh build.

Two synthetic deals only (CLAUDE.md): Cedar Hollow and Juniper Ridge. Nothing
here comes from any real document.
"""

from __future__ import annotations

import copy
import json
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from docx_builder import DocxBuilder, drawing_image, p, r, run, sdt, tbl, tc, tr
from xlsx_builder import XlsxBuilder, c, f, row

from mathlex_kernel.core.canonical import Json

Obj = dict[str, Json]

REPO = Path(__file__).resolve().parents[2]
CORPUS = REPO / "corpus"
SYNTHETIC = CORPUS / "synthetic"
EXAMPLE = CORPUS / "library" / "example" / "0.1.0"

TEXT = "text/plain"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
AT = "2026-12-09T15:00:00Z"
AS_OF = "2026-12-09"
REVIEWER: Obj = {"by": "reviewer@example.com", "role": "approver"}
ASSOCIATE: Obj = {"by": "associate@example.com", "role": "associate"}
NDA_TYPE = "example.nda@0.1.0"
LEASE_TYPE = "example.lease_summary@0.1.0"
SET_TYPE = "example.closing_set@0.1.0"

#: Two tiny, distinct, valid-enough PNG byte strings. The kernel hashes objects; it never decodes them.
PNG_A = b"\x89PNG\r\n\x1a\n" + b"site-plan-a" * 3
PNG_B = b"\x89PNG\r\n\x1a\n" + b"site-plan-b" * 3


def dump(path: Path, value: Json) -> None:
    path.write_bytes(
        (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )


def span(path: list[Json], start: int, end: int) -> Obj:
    return {"path": path, "start": start, "end": end}


def signoff(
    covers: Obj, *, signer: Obj | None = None, bound: Obj | None = None, **extra: Json
) -> Obj:
    return {
        "signoff": "1",
        **(REVIEWER if signer is None else signer),
        "at": AT,
        "covers": covers,
        "bound": {} if bound is None else bound,
        **extra,
    }


def currency(documents: list[str], sources: list[str]) -> Obj:
    return {
        "assumption": "1",
        "name": "core.source_currency",
        **ASSOCIATE,
        "at": AT,
        "statement": "The sources named are the current versions.",
        "covers": {
            "documents": cast(Json, documents),
            "sources": cast(Json, [f"@file:{s}" for s in sources]),
        },
    }


# ---------------------------------------------------------------------------
# Paragraphs with tagged segments, for docx documents and their IR offsets
# ---------------------------------------------------------------------------


@dataclass
class Seg:
    text: str
    tag: str | None = None
    rpr: str = ""


@dataclass
class Para:
    """A paragraph as segments; tagged segments become inline content controls."""

    segs: list[Seg]
    ppr: str = ""

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.segs)

    def spans(self) -> dict[str, tuple[int, int]]:
        out: dict[str, tuple[int, int]] = {}
        at = 0
        for seg in self.segs:
            if seg.tag:
                out[seg.tag] = (at, at + len(seg.text))
            at += len(seg.text)
        return out

    def xml(self) -> str:
        return p(
            *[
                sdt(s.tag, run(s.text, s.rpr)) if s.tag else run(s.text, s.rpr)
                for s in self.segs
            ],
            ppr=self.ppr,
        )


@dataclass
class Body:
    """Body blocks in order, so paths can be computed by kind-scoped index."""

    blocks: list[tuple[str, str, Any]] = field(
        default_factory=list
    )  # (kind, xml, payload)

    def add(self, kind: str, xml: str, payload: Any = None) -> list[Json]:
        index = sum(1 for k, _, _ in self.blocks if k == kind)
        self.blocks.append((kind, xml, payload))
        return ["body", kind, index]

    def xml(self) -> str:
        return "".join(x for _, x, _ in self.blocks)


def docx(body: Body, images: list[bytes] | None = None) -> bytes:
    """A docx whose body is ``body``; image rIds are filled in order of ``{IMAGE0}`` marks."""
    b = DocxBuilder()
    xml = body.xml()
    for i, data in enumerate(images or []):
        rid = b.image(data, name=f"image{i + 1}.png")
        xml = xml.replace(f"{{IMAGE{i}}}", r(drawing_image(rid)))
    b.document(xml)
    return b.build()


# ---------------------------------------------------------------------------
# The lease summary (docx, anchored, with a form)
# ---------------------------------------------------------------------------


@dataclass
class Lease:
    property_name: str = "Cedar Hollow Apartments"
    tenant: str = "Juniper Ridge Market LLC"
    rent_cells: str = "1450"
    rent_text: str = "$1,450.00"
    term_months: int = 24
    start_quote: str = "1/1/2027"
    start_text: str = "January 1, 2027"
    end_text: str = "January 1, 2029"
    has_riders: bool = True
    units: list[tuple[str, str, str]] = field(
        default_factory=lambda: [
            ("1A", "1450", "$1,450.00"),
            ("2B", "1500", "$1,500.00"),
        ]
    )
    notice: str = "Notices go to 100 Main Street, Suite 4, Springfield."
    source_notice: str | None = None
    law: str = "New York"
    draft: bool = False
    rider_text: str = "Rider: the tenant may sublet with the landlord's consent."
    form_rider_text: str = "Rider: the tenant may sublet with the landlord's consent."
    closing_text: str = "This summary is for information only."
    form_closing_text: str = "This summary is for information only."
    extra_paragraphs: list[str] = field(default_factory=list)
    drop_closing: bool = False
    bad_row: bool = False
    image: bytes = PNG_A
    source_image: bytes = PNG_A
    total_cached: str = "2950"
    total_text: str = "$2,950.00"
    extra_claims: list[Obj] = field(default_factory=list)
    tenant_kind: str = "core.party.name"
    tenant_value: str | None = None
    rent_quote: str | None = None
    riders_claim_path: Obj | None = None
    cycle: bool = False
    include_rent_roll: bool = True
    rent_roll_media_type: str = XLSX
    records: dict[str, Obj] | None = None
    unrostered: list[str] = field(default_factory=list)
    unapproved: list[str] = field(default_factory=list)
    purpose: str = "draft"
    title_half_points: str = "28"

    def build(self, folder: Path) -> Obj:
        """Write the case files; return the case.json value."""
        folder.mkdir(parents=True, exist_ok=True)
        body = Body()
        paths: dict[str, list[Json]] = {}
        spans: dict[str, tuple[int, int]] = {}

        def para(name: str, *segs: Seg, ppr: str = "") -> None:
            para = Para(list(segs), ppr)
            paths[name] = body.add("p", para.xml())
            for tag, (s, e) in para.spans().items():
                spans[tag] = (s, e)
                paths[tag] = paths[name]

        if self.draft:
            para("draft", Seg("DRAFT"))
        title_rpr = f'<w:sz w:val="{self.title_half_points}"/><w:b/>'
        para(
            "title",
            Seg("Lease Summary: ", rpr=title_rpr),
            Seg(self.property_name, "property_name", rpr=title_rpr),
            ppr='<w:pStyle w:val="Title"/>',
        )
        para("tenant", Seg("Tenant: "), Seg(self.tenant, "tenant"), Seg("."))
        para("rent", Seg("Monthly rent: "), Seg(self.rent_text, "rent"), Seg("."))
        para(
            "term",
            Seg("Term: "),
            Seg(str(self.term_months), "term"),
            Seg(" months, from "),
            Seg(self.start_text, "start"),
            Seg(" to "),
            Seg(self.end_text, "end"),
            Seg("."),
        )
        para(
            "riders_flag",
            Seg("Riders attached: "),
            Seg("true" if self.has_riders else "false", "has_riders"),
        )
        if self.has_riders:
            body.add("section", sdt("riders", p(run(self.rider_text))))
        rows = [tr(tc(p(run("Unit"))), tc(p(run("Monthly rent"))))]
        for name, _, text in self.units:
            rows.append(tr(tc(p(run(name))), tc(p(run(text)))))
        if self.bad_row:
            rows.append(tr(tc(p(run("Totals")))))
        table_path = body.add("table", tbl(*rows))
        paths["notice"] = body.add("p", p(run(self.notice)))
        paths["site_plan"] = body.add("p", p(run("Site plan: "), "{IMAGE0}"))
        para(
            "total",
            Seg("Total monthly rent: "),
            Seg(self.total_text, "total"),
            Seg("."),
        )
        para("law", Seg("Governing law: "), Seg(self.law, "law"), Seg("."))
        if not self.drop_closing:
            para("closing", Seg(self.closing_text))
        for i, text in enumerate(self.extra_paragraphs):
            para(f"extra{i}", Seg(text))
        (folder / "lease_summary.docx").write_bytes(docx(body, [self.image]))

        # Sources: the term sheet (text), the rent roll (xlsx), the prior lease (docx).
        sheet_lines = [
            "Lease term sheet",
            f"Property: {self.property_name}",
            f"Tenant: {self.tenant}",
            f"Commencement: {self.start_quote}",
            f"Governing law: {self.law}",
        ]
        (folder / "term_sheet.txt").write_bytes(
            ("\n\n".join(sheet_lines) + "\n").encode()
        )
        x = XlsxBuilder()
        cells = [
            row(
                1,
                c("A1", "Unit", "str"),
                c("B1", "Monthly Rent", "str"),
                c("D1", "Term months", "str"),
                c("E1", str(self.term_months)),
            )
        ]
        for i, (name, amount, _) in enumerate(self.units, start=2):
            cells.append(row(i, c(f"A{i}", name, "str"), c(f"B{i}", amount)))
        total_row = len(self.units) + 2
        cells.append(
            row(
                total_row,
                c(f"A{total_row}", "Total", "str"),
                c(
                    f"B{total_row}",
                    self.total_cached,
                    formula=f(f"SUM(B2:B{total_row - 1})"),
                ),
            )
        )
        x.sheet("Rent Roll", "".join(cells))
        (folder / "rent_roll.xlsx").write_bytes(x.build())
        prior = Body()
        prior.add("p", p(run("Prior lease excerpt")))
        prior_notice = prior.add("p", p(run(self.source_notice or self.notice)))
        prior_image = prior.add("p", p("{IMAGE0}"))
        (folder / "prior_lease.docx").write_bytes(docx(prior, [self.source_image]))

        def value(
            claim_id: str,
            kind: str,
            at: Obj,
            val: Json,
            source: str,
            locator: Obj,
            quote: str,
            derivation: Obj | None = None,
        ) -> Obj:
            evidence: Obj = {
                "source": f"@file:{source}",
                "locator": locator,
                "quote": quote,
            }
            if derivation is not None:
                evidence["derivation"] = derivation
            return {
                "id": claim_id,
                "type": "value",
                "kind": kind,
                "at": at,
                "value": val,
                "evidence": evidence,
            }

        def at(tag: str) -> Obj:
            s, e = spans[tag]
            return span(paths[tag], s, e)

        def cell(ref: str) -> Obj:
            return {"path": ["sheet", "Rent Roll", ref]}

        money: Obj = {"op": "core.money", "args": [{"quote": True}]}
        claims: list[Obj] = [
            value(
                "property_name",
                "core.text",
                at("property_name"),
                self.property_name,
                "term_sheet",
                span(["body", "p", 1], 10, 10 + len(self.property_name)),
                self.property_name,
            ),
            value(
                "tenant",
                self.tenant_kind,
                at("tenant"),
                self.tenant_value or self.tenant,
                "term_sheet",
                span(["body", "p", 2], 8, 8 + len(self.tenant)),
                self.tenant,
            ),
            value(
                "rent",
                "core.money.usd",
                at("rent"),
                self.rent_text,
                "rent_roll",
                cell("B2"),
                self.rent_quote or self.rent_cells,
                money,
            ),
            value(
                "term_months",
                "core.integer",
                at("term"),
                self.term_months,
                "rent_roll",
                cell("E1"),
                str(self.term_months),
            ),
            value(
                "start_date",
                "core.text",
                at("start"),
                self.start_text,
                "term_sheet",
                span(["body", "p", 3], 14, 14 + len(self.start_quote)),
                self.start_quote,
                {
                    "op": "core.date_format",
                    "args": [
                        {
                            "op": "core.parse_date",
                            "args": [{"quote": True}],
                            "opts": {"pattern": "us"},
                        }
                    ],
                    "opts": {"pattern": "long"},
                },
            ),
            {
                "id": "end_date",
                "type": "derived",
                "kind": "core.text",
                "at": at("end"),
                "value": self.end_text,
                "evidence": {
                    "derivation": {
                        "op": "core.date_format",
                        "args": [
                            {
                                "op": "core.add_months",
                                "args": [
                                    {
                                        "op": "core.parse_date",
                                        "args": [{"claim": "start_date"}],
                                        "opts": {"pattern": "long"},
                                    },
                                    {"claim": "term_months"},
                                ],
                            }
                        ],
                        "opts": {"pattern": "long"},
                    }
                },
            },
            {
                "id": "has_riders",
                "type": "assumed",
                "kind": "core.flag",
                "at": self.riders_claim_path or at("has_riders"),
                "value": self.has_riders,
                "evidence": {"assumption": "@record:riders"},
            },
        ]
        for i, (name, amount, text) in enumerate(self.units):
            r = i + 1
            claims.append(
                value(
                    f"unit[{i}].name",
                    "core.text",
                    span([*table_path, "row", r, "cell", 0, "p", 0], 0, len(name)),
                    name,
                    "rent_roll",
                    cell(f"A{i + 2}"),
                    name,
                )
            )
            claims.append(
                value(
                    f"unit[{i}].rent",
                    "core.money.usd",
                    span([*table_path, "row", r, "cell", 1, "p", 0], 0, len(text)),
                    text,
                    "rent_roll",
                    cell(f"B{i + 2}"),
                    amount,
                    money,
                )
            )
        claims.append(
            {
                "id": "notice_block",
                "type": "copied",
                "kind": "core.text",
                "at": {"path": paths["notice"]},
                "evidence": {
                    "source": "@file:prior_lease",
                    "locator": {"path": prior_notice},
                },
            }
        )
        claims.append(
            {
                "id": "site_plan",
                "type": "embedded",
                "kind": "core.object",
                "at": {"path": paths["site_plan"]},
                "evidence": {
                    "source": "@file:prior_lease",
                    "object": {"path": prior_image},
                },
            }
        )
        claims.append(
            value(
                "governing_law",
                "core.text",
                at("law"),
                self.law,
                "term_sheet",
                span(["body", "p", 4], 15, 15 + len(self.law)),
                self.law,
            )
        )
        claims.append(
            value(
                "total_rent",
                "core.money.usd",
                at("total"),
                self.total_text,
                "rent_roll",
                cell(f"B{total_row}"),
                self.total_cached,
                money,
            )
        )
        if self.cycle:
            claims.append(
                {
                    "id": "loop_a",
                    "type": "derived",
                    "kind": "core.text",
                    "at": at("law"),
                    "value": self.law,
                    "evidence": {"derivation": {"claim": "loop_b"}},
                }
            )
            claims.append(
                {
                    "id": "loop_b",
                    "type": "derived",
                    "kind": "core.text",
                    "at": at("law"),
                    "value": self.law,
                    "evidence": {"derivation": {"claim": "loop_a"}},
                }
            )
        claims.extend(copy.deepcopy(self.extra_claims))
        dump(
            folder / "ir.json",
            {
                "ir": "1",
                "document_type": LEASE_TYPE,
                "producer": {"name": "mathlex-corpus", "version": "0.0.1"},
                "claims": cast(Json, claims),
            },
        )

        records: dict[str, Obj] = {
            "currency": currency(["lease"], ["term_sheet", "rent_roll", "prior_lease"]),
            "riders": {
                "assumption": "1",
                "name": "example.riders_agreed",
                **REVIEWER,
                "at": AT,
                "statement": "The parties agreed whether riders attach.",
                "covers": {"documents": ["lease"]},
            },
        }
        if self.records is not None:
            records.update(copy.deepcopy(self.records))
        dump(folder / "records.json", cast(Json, records))
        sources: list[Json] = [
            {
                "name": "term_sheet",
                "file": "term_sheet.txt",
                "class": "term_sheet",
                "media_type": TEXT,
            },
            {
                "name": "prior_lease",
                "file": "prior_lease.docx",
                "class": "prior_agreement",
                "media_type": DOCX,
            },
        ]
        if self.include_rent_roll:
            sources.insert(
                1,
                {
                    "name": "rent_roll",
                    "file": "rent_roll.xlsx",
                    "class": "rent_roll",
                    "media_type": self.rent_roll_media_type,
                },
            )
        case: Obj = {
            "as_of": AS_OF,
            "purpose": self.purpose,
            "set_type": None,
            "documents": [
                {
                    "id": "lease",
                    "file": "lease_summary.docx",
                    "media_type": DOCX,
                    "type": LEASE_TYPE,
                    "ir": "ir.json",
                }
            ],
            "sources": sources,
            "records": "records.json",
        }
        if self.unrostered:
            case["unrostered"] = cast(Json, list(self.unrostered))
        if self.unapproved:
            case["unapproved"] = cast(Json, list(self.unapproved))
        dump(folder / "case.json", case)
        return case


def lease_form() -> tuple[bytes, Obj]:
    """The approved form of the lease summary and its form spec."""
    body = Body()

    def hole(tag: str) -> Seg:
        return Seg(f"[{tag}]", tag)

    body.add("p", Para([Seg("Lease Summary: "), hole("property_name")]).xml())
    body.add("p", Para([Seg("Tenant: "), hole("tenant"), Seg(".")]).xml())
    body.add("p", Para([Seg("Monthly rent: "), hole("rent"), Seg(".")]).xml())
    body.add(
        "p",
        Para(
            [
                Seg("Term: "),
                hole("term"),
                Seg(" months, from "),
                hole("start"),
                Seg(" to "),
                hole("end"),
                Seg("."),
            ]
        ).xml(),
    )
    body.add("p", Para([Seg("Riders attached: "), hole("has_riders")]).xml())
    body.add("section", sdt("riders", p(run(Lease().form_rider_text))))
    body.add(
        "table",
        tbl(
            tr(tc(p(run("Unit"))), tc(p(run("Monthly rent")))),
            sdt(
                "unit_row",
                tr(tc(Para([hole("unit")]).xml()), tc(Para([hole("unit_rent")]).xml())),
            ),
        ),
    )
    body.add("section", sdt("notice_block", p(run("[notice]"))))
    body.add("section", sdt("site_plan", p(run("[site plan]"))))
    body.add("p", Para([Seg("Total monthly rent: "), hole("total"), Seg(".")]).xml())
    body.add("p", Para([Seg("Governing law: "), hole("law"), Seg(".")]).xml())
    body.add("p", p(run(Lease().form_closing_text)))
    spec: Obj = {
        "holes": {
            "tag:property_name": "property_name",
            "tag:tenant": "tenant",
            "tag:rent": "rent",
            "tag:term": "term_months",
            "tag:start": "start_date",
            "tag:end": "end_date",
            "tag:has_riders": "has_riders",
            "tag:unit": "unit[0].name",
            "tag:unit_rent": "unit[0].rent",
            "tag:notice_block": "notice_block",
            "tag:site_plan": "site_plan",
            "tag:total": "total_rent",
            "tag:law": "governing_law",
        },
        "normalize": ["quotes", "whitespace"],
        "draft_marking": [{"text": "DRAFT"}],
        "optional_sections": {"tag:riders": "has_riders"},
        "repeated_rows": ["tag:unit_row"],
    }
    return docx(body), spec


LEASE_DEFINITION: Obj = {
    "claims": {
        "property_name": {"kind": "core.text", "required": True},
        "tenant": {"kind": "core.party.name", "required": True},
        "rent": {"kind": "core.money.usd", "required": True},
        "term_months": {"kind": "core.integer", "required": True},
        "start_date": {"kind": "core.text", "required": True},
        "end_date": {"kind": "core.text", "required": True},
        "has_riders": {"kind": "core.flag", "required": True},
        "unit[].name": {"kind": "core.text", "repeat": {"min": 1, "max": 56}},
        "unit[].rent": {"kind": "core.money.usd", "repeat": {"min": 1, "max": 56}},
        "notice_block": {"kind": "core.text", "required": True},
        "site_plan": {"kind": "core.object", "required": True},
        "governing_law": {"kind": "core.text", "required": True},
        "total_rent": {"kind": "core.money.usd", "required": True},
        "loop_a": {"kind": "core.text"},
        "loop_b": {"kind": "core.text"},
    },
    "presentation": {
        "styles": {"Title": {"size": "14", "bold": True}},
        "text_only": ["tag:property_name"],
    },
    "rules": [
        {
            "id": "example.term-at-most-five-years",
            "holds": {
                "op": "core.le",
                "args": [{"claim": "term_months"}, {"number": "60"}],
            },
            "explain": "The term is at most sixty months.",
        },
        {
            "id": "example.governing-law-from-the-list",
            "holds": {
                "op": "core.or",
                "args": [
                    {
                        "op": "core.eq",
                        "args": [{"claim": "governing_law"}, {"text": "New York"}],
                    },
                    {
                        "op": "core.eq",
                        "args": [{"claim": "governing_law"}, {"text": "Delaware"}],
                    },
                ],
            },
            "explain": "Governing law is New York or Delaware.",
        },
    ],
}

SET_DEFINITION: Obj = {
    "rules": [
        {
            "id": "example.same-governing-law-across-the-set",
            "holds": {"op": "core.all_equal", "args": [{"claim": "*:governing_law"}]},
            "explain": "Every document in the set has the same governing law.",
        }
    ]
}


# ---------------------------------------------------------------------------
# The NDA (plain text, no form)
# ---------------------------------------------------------------------------


@dataclass
class Nda:
    document_id: str = "nda"
    party_a: str = "Northwind Holdings LLC"
    counterparty: str = "Contoso Ltd."
    term_years: int = 3
    law: str = "New York"
    signature_party: str = "Northwind Holdings LLC"
    drop_counterparty: bool = False
    months_claim: str | None = None  # text shown for a derived term_months claim
    months_value: int | None = None
    title_signoff: Obj | None = None
    extra_records: dict[str, Obj] = field(default_factory=dict)
    attestation_answer: str = "the other's staff"
    attestation_quote: str = "may hire the other's staff"
    party_a_quote: str | None = None
    with_currency: bool = True
    unrostered: list[str] = field(default_factory=list)
    unapproved: list[str] = field(default_factory=list)
    purpose: str = "draft"

    def files(
        self, folder: Path, prefix: str = ""
    ) -> tuple[Obj, list[Json], dict[str, Obj]]:
        """Write the NDA's text, term sheet, IR; return (document entry, sources, records)."""
        name = f"{prefix}nda" if prefix else "nda"
        months = (
            f" The term is {self.months_claim} months." if self.months_claim else ""
        )
        paragraphs = [
            "# Mutual Nondisclosure Agreement",
            f"This Agreement is between {self.party_a} and {self.counterparty}.",
            f"The confidentiality term is {self.term_years} years.{months}",
            f"Governing law: {self.law}.",
            "Neither party may hire the other's staff during the term.",
            f"Signed for {self.signature_party} by its manager.",
        ]
        text = "\n\n".join(paragraphs) + "\n"
        (folder / f"{name}.txt").write_bytes(text.encode())
        sheet = [
            "Term sheet",
            f"Party A: {self.party_a}",
            f"Party B: {self.counterparty}",
            f"Term: {self.term_years} years",
            f"Governing law: {self.law}",
        ]
        sheet_name = f"{name}_term_sheet"
        (folder / f"{sheet_name}.txt").write_bytes(("\n\n".join(sheet) + "\n").encode())

        def value(
            claim_id: str,
            kind: str,
            at: Obj,
            val: Json,
            locator: Obj,
            quote: str,
            derivation: Obj | None = None,
        ) -> Obj:
            evidence: Obj = {
                "source": f"@file:{sheet_name}",
                "locator": locator,
                "quote": quote,
            }
            if derivation is not None:
                evidence["derivation"] = derivation
            return {
                "id": claim_id,
                "type": "value",
                "kind": kind,
                "at": at,
                "value": val,
                "evidence": evidence,
            }

        p1 = paragraphs[1]
        a_start = p1.index(self.party_a)
        b_start = p1.index(self.counterparty, a_start + len(self.party_a))
        p2 = paragraphs[2]
        years_at = p2.index(str(self.term_years))
        claims: list[Obj] = [
            {
                "id": "title",
                "type": "decided",
                "kind": "core.text",
                "at": {"path": ["body", "p", 0]},
                "value": "Mutual Nondisclosure Agreement",
                "evidence": {"signoff": f"@record:{name}_title"},
            },
            value(
                "party_a",
                "core.party.name",
                span(["body", "p", 1], a_start, a_start + len(self.party_a)),
                self.party_a,
                span(["body", "p", 1], 9, 9 + len(self.party_a)),
                self.party_a_quote or self.party_a,
            ),
        ]
        if not self.drop_counterparty:
            claims.append(
                value(
                    "counterparty",
                    "core.party.name",
                    span(["body", "p", 1], b_start, b_start + len(self.counterparty)),
                    self.counterparty,
                    span(["body", "p", 2], 9, 9 + len(self.counterparty)),
                    self.counterparty,
                )
            )
        claims.append(
            value(
                "term_years",
                "core.integer",
                span(["body", "p", 2], years_at, years_at + len(str(self.term_years))),
                self.term_years,
                span(["body", "p", 3], 6, 6 + len(str(self.term_years))),
                str(self.term_years),
            )
        )
        if self.months_claim:
            m_at = p2.index(self.months_claim, years_at + 1)
            claims.append(
                {
                    "id": "term_months",
                    "type": "derived",
                    "kind": "core.integer",
                    "at": span(["body", "p", 2], m_at, m_at + len(self.months_claim)),
                    "value": self.months_value
                    if self.months_value is not None
                    else int(self.months_claim),
                    "evidence": {
                        "derivation": {
                            "op": "core.mul",
                            "args": [{"claim": "term_years"}, {"number": "12"}],
                        }
                    },
                }
            )
        claims.append(
            value(
                "governing_law",
                "core.text",
                span(["body", "p", 3], 15, 15 + len(self.law)),
                self.law,
                span(["body", "p", 4], 15, 15 + len(self.law)),
                self.law,
            )
        )
        claims.append(
            {
                "id": "non_solicit_scope",
                "type": "attested",
                "kind": "core.text",
                "at": span(["body", "p", 4], 23, 40),
                "value": "the other's staff",
                "evidence": {"attestation": f"@record:{name}_non_solicit"},
            }
        )
        claims.append(
            value(
                "party_a_signature",
                "core.party.name",
                span(["body", "p", 5], 11, 11 + len(self.signature_party)),
                self.signature_party,
                span(["body", "p", 1], 9, 9 + len(self.party_a)),
                self.party_a,
            )
        )
        dump(
            folder / f"{name}_ir.json",
            {
                "ir": "1",
                "document_type": NDA_TYPE,
                "producer": {"name": "mathlex-corpus", "version": "0.0.1"},
                "claims": cast(Json, claims),
            },
        )

        records: dict[str, Obj] = {
            f"{name}_title": self.title_signoff
            or signoff(
                {
                    "kind": "claim",
                    "document": self.document_id,
                    "claim": "title",
                    "value": "Mutual Nondisclosure Agreement",
                },
                bound={"type": NDA_TYPE},
                note="Agreed title for the mutual form.",
            ),
            f"{name}_non_solicit": {
                "attestation": "1",
                "model": {"name": "example-model", "version": "2026-06"},
                "template": {"id": "example.non_solicit_scope", "version": "1.0.0"},
                "at": AT,
                "covers": {"document": self.document_id, "claim": "non_solicit_scope"},
                "source": f"@file:{self.document_id}",
                "locator": {"path": ["body", "p", 4], "start": 0, "end": 57},
                "question": "Whose staff may neither party hire?",
                "answer": self.attestation_answer,
                "quote": self.attestation_quote,
            },
        }
        if self.with_currency:
            records[f"{name}_currency"] = currency([self.document_id], [sheet_name])
        records.update(copy.deepcopy(self.extra_records))
        document: Obj = {
            "id": self.document_id,
            "file": f"{name}.txt",
            "media_type": TEXT,
            "type": NDA_TYPE,
            "ir": f"{name}_ir.json",
        }
        sources: list[Json] = [
            {
                "name": sheet_name,
                "file": f"{sheet_name}.txt",
                "class": "term_sheet",
                "media_type": TEXT,
            }
        ]
        return document, sources, records

    def build(self, folder: Path) -> Obj:
        folder.mkdir(parents=True, exist_ok=True)
        document, sources, records = self.files(folder)
        dump(folder / "records.json", cast(Json, records))
        case: Obj = {
            "as_of": AS_OF,
            "purpose": self.purpose,
            "set_type": None,
            "documents": [document],
            "sources": sources,
            "records": "records.json",
        }
        if self.unrostered:
            case["unrostered"] = cast(Json, list(self.unrostered))
        if self.unapproved:
            case["unapproved"] = cast(Json, list(self.unapproved))
        dump(folder / "case.json", case)
        return case


def nda_set(folder: Path, second_law: str) -> Obj:
    """Two NDAs checked together as a closing set."""
    folder.mkdir(parents=True, exist_ok=True)
    first, s1, r1 = Nda(document_id="nda").files(folder, prefix="first_")
    second, s2, r2 = Nda(
        document_id="other",
        party_a="Northwind Holdings LLC",
        counterparty="Fabrikam Inc.",
        law=second_law,
    ).files(folder, prefix="second_")
    dump(folder / "records.json", cast(Json, {**r1, **r2}))
    case: Obj = {
        "as_of": AS_OF,
        "purpose": "draft",
        "set_type": SET_TYPE,
        "documents": [first, second],
        "sources": s1 + s2,
        "records": "records.json",
    }
    dump(folder / "case.json", case)
    return case


def lease_and_nda_set(folder: Path) -> Obj:
    """A lease summary and an NDA as one closing set."""
    lease = Lease()
    lease.build(folder)
    case = cast(Obj, json.loads((folder / "case.json").read_text("utf-8")))
    nda_doc, nda_sources, nda_records = Nda(document_id="nda").files(folder)
    records = cast(Obj, json.loads((folder / "records.json").read_text("utf-8")))
    records.update(nda_records)
    dump(folder / "records.json", records)
    case["documents"] = [*cast(list[Json], case["documents"]), nda_doc]
    case["sources"] = cast(list[Json], case["sources"]) + nda_sources
    case["set_type"] = SET_TYPE
    dump(folder / "case.json", case)
    return case


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------


def _lapsed_title() -> Obj:
    return signoff(
        {
            "kind": "claim",
            "document": "nda",
            "claim": "title",
            "value": "Mutual Nondisclosure Agreement",
        },
        bound={"type": NDA_TYPE},
        valid_until="2026-06-30",
    )


def _wrong_type_title() -> Obj:
    return signoff(
        {
            "kind": "claim",
            "document": "nda",
            "claim": "title",
            "value": "Mutual Nondisclosure Agreement",
        },
        bound={"type": "example.other@0.1.0"},
    )


NDA_CASES: dict[str, Nda] = {
    "nda": Nda(),
    "nda_wrong_quote_final": Nda(
        party_a_quote="Northwind Holdings Inc.", purpose="final"
    ),
    "nda_missing_counterparty": Nda(drop_counterparty=True),
    "nda_term_four_years": Nda(term_years=4),
    "nda_rule_accepted": Nda(
        term_years=4,
        extra_records={
            "accept": signoff(
                {
                    "kind": "open_item",
                    "document": "nda",
                    "goal": "nda:rule:example.term-at-most-three-years",
                }
            )
        },
    ),
    "nda_lapsed_signoff": Nda(title_signoff=_lapsed_title()),
    "nda_revoked_signoff": Nda(
        extra_records={
            "revoke": {
                "revocation": "1",
                **REVIEWER,
                "at": AT,
                "revokes": "@record:nda_title",
                "reason": "The title changed.",
            }
        }
    ),
    "nda_signoff_bound_elsewhere": Nda(title_signoff=_wrong_type_title()),
    "nda_unrostered_signoff": Nda(unrostered=["nda_title"]),
    "nda_no_source_currency": Nda(with_currency=False),
    "nda_unapproved_package": Nda(unapproved=["example"]),
    "nda_wrong_answer": Nda(attestation_answer="the other's"),
    "nda_quote_not_in_source": Nda(attestation_quote="may poach"),
    "nda_derived_months": Nda(months_claim="36"),
    "nda_derived_months_wrong": Nda(months_claim="30"),
    "nda_inconsistent_party": Nda(signature_party="Northwind Holding LLC"),
}

LEASE_CASES: dict[str, Lease] = {
    "lease": Lease(),
    "lease_draft_marking": Lease(draft=True),
    "lease_no_riders": Lease(has_riders=False),
    "lease_three_units": Lease(
        units=[
            ("1A", "1450", "$1,450.00"),
            ("2B", "1500", "$1,500.00"),
            ("3C", "1600", "$1,600.00"),
        ],
        total_cached="4550",
        total_text="$4,550.00",
    ),
    "lease_form_deviation": Lease(closing_text="This summary is binding."),
    "lease_accepted_deviation": Lease(
        closing_text="This summary is binding.",
        records={
            "accept": signoff(
                {
                    "kind": "deviation",
                    "document": "lease",
                    "at": {"path": ["body", "p", 9]},
                    "text": "This summary is binding.",
                }
            )
        },
    ),
    "lease_extra_paragraph": Lease(extra_paragraphs=["Added by the tenant's counsel."]),
    "lease_missing_paragraph": Lease(drop_closing=True),
    "lease_rider_text_changed": Lease(
        rider_text="Rider: the tenant may sublet freely."
    ),
    "lease_bad_repeat_row": Lease(bad_row=True),
    "lease_copied_mismatch": Lease(
        source_notice="Notices go to 200 Main Street, Suite 4, Springfield."
    ),
    "lease_embedded_mismatch": Lease(source_image=PNG_B),
    "lease_wrong_shown": Lease(tenant_value="Juniper Ridge Markets LLC"),
    "lease_wrong_derivation": Lease(end_text="January 1, 2030"),
    "lease_wrong_quote": Lease(rent_quote="1500"),
    "lease_location_missing": Lease(
        riders_claim_path={"path": ["body", "p", 40], "start": 0, "end": 4}
    ),
    "lease_unknown_claim": Lease(
        extra_claims=[
            {
                "id": "parking",
                "type": "decided",
                "kind": "core.text",
                "at": {"path": ["body", "p", 0]},
                "value": "Lease Summary: Cedar Hollow Apartments",
                "evidence": {"signoff": "@record:parking"},
            }
        ],
        records={
            "parking": signoff(
                {
                    "kind": "claim",
                    "document": "lease",
                    "claim": "parking",
                    "value": "Lease Summary: Cedar Hollow Apartments",
                }
            )
        },
    ),
    "lease_kind_mismatch": Lease(tenant_kind="core.text"),
    "lease_cycle": Lease(cycle=True),
    "lease_term_too_long": Lease(term_months=72, end_text="January 1, 2033"),
    "lease_unreadable_source": Lease(rent_roll_media_type="application/pdf"),
    "lease_final_requested_draft": Lease(
        closing_text="This summary is binding.", purpose="final"
    ),
    "lease_unrostered_assumption": Lease(unrostered=["riders"]),
    "lease_wrong_font": Lease(title_half_points="24"),
}


def build(root: Path) -> None:
    """Write every case's inputs under ``root`` and the lease form into the library."""
    root.mkdir(parents=True, exist_ok=True)
    for name, nda in NDA_CASES.items():
        _reset(root / name)
        nda.build(root / name)
    for name, lease in LEASE_CASES.items():
        _reset(root / name)
        lease.build(root / name)
    _reset(root / "set_two_ndas")
    nda_set(root / "set_two_ndas", "New York")
    _reset(root / "set_two_ndas_law_differs")
    nda_set(root / "set_two_ndas_law_differs", "Delaware")
    _reset(root / "set_lease_and_nda")
    lease_and_nda_set(root / "set_lease_and_nda")


def build_library(example: Path) -> None:
    form, spec = lease_form()
    folder = example / "types" / "lease_summary"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "form.docx").write_bytes(form)
    dump(folder / "form_spec.json", spec)
    dump(folder / "definition.json", LEASE_DEFINITION)
    sets = example / "sets" / "closing_set"
    sets.mkdir(parents=True, exist_ok=True)
    dump(sets / "definition.json", SET_DEFINITION)


def _reset(folder: Path) -> None:
    """Remove a case's inputs but keep its expected verdict, which ``corpus run --update`` owns."""
    if folder.exists():
        for child in folder.iterdir():
            if child.name != "expected_verdict.json":
                child.unlink() if child.is_file() else shutil.rmtree(child)


def main() -> int:
    build_library(EXAMPLE)
    build(SYNTHETIC)
    cases = len(NDA_CASES) + len(LEASE_CASES) + 3
    sys.stdout.write(f"wrote {cases} corpus cases to {SYNTHETIC}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
