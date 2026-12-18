"""Records: sign-offs, assumptions and attestations (ADR 0008; ``kernel/spec/records.md``).

Validity is **computed**, never stored. A record is in force on the bundle's
``as_of`` when it is not revoked, has not lapsed, binds the hashes the bundle
actually has, and names a role the library's policy allows. Attestations are
in force only when their quote is really in the cited span (MV-3). Source
currency (HR-8) is the first built-in assumption: without one in force for a
document, every claim resting on a source is capped at Assumed.

The bundle stage already made sure every record here is rostered.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import cast

from mathlex_kernel.core import canonical, claims, model
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.failures import Failure

Obj = dict[str, Json]
SOURCE_CURRENCY = "core.source_currency"
KINDS = ("signoff", "assumption", "attestation")


@dataclass(frozen=True)
class DocumentInfo:
    """What a record may bind to for one document."""

    type: str
    file: str
    ir: str


@dataclass(frozen=True)
class Policy:
    """Who may sign what, from the library. A kind or name not listed allows any role."""

    signoff_roles: dict[str, frozenset[str]] = field(default_factory=dict)
    assumption_roles: dict[str, frozenset[str]] = field(default_factory=dict)

    @classmethod
    def from_json(cls, data: Json) -> Policy:
        policy = _object(data, "policy")
        return cls(
            signoff_roles=_roles(policy.get("signoff_roles", {}), "signoff_roles"),
            assumption_roles=_roles(
                policy.get("assumption_roles", {}), "assumption_roles"
            ),
        )

    def allows_signoff(self, kind: str, role: str) -> bool:
        return kind not in self.signoff_roles or role in self.signoff_roles[kind]

    def allows_assumption(self, name: str, role: str) -> bool:
        return name not in self.assumption_roles or role in self.assumption_roles[name]


def _roles(data: Json, what: str) -> dict[str, frozenset[str]]:
    out: dict[str, frozenset[str]] = {}
    for key, roles in _object(data, what).items():
        if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
            raise ValueError(f"policy: {what}[{key!r}] must be a list of roles")
        out[str(key)] = frozenset(str(r) for r in roles)
    return out


def _object(value: Json, what: str) -> Obj:
    if not isinstance(value, dict):
        raise ValueError(f"policy: {what} must be an object")
    return value


@dataclass(frozen=True)
class Status:
    """Whether a record is in force, and every reason it is not."""

    address: str
    kind: str
    failures: tuple[Failure, ...]

    @property
    def in_force(self) -> bool:
        return not self.failures


@dataclass(frozen=True)
class Context:
    """Everything records bind to."""

    as_of: str
    documents: Mapping[str, DocumentInfo]
    sources: frozenset[str]
    manifests: frozenset[str]
    policy: Policy = field(default_factory=Policy)
    source_documents: Mapping[str, model.Document] = field(default_factory=dict)


def kind_of(record: Obj) -> str:
    return next(kind for kind in KINDS if kind in record)


def evaluate(records: Mapping[str, Obj], context: Context) -> dict[str, Status]:
    """The status of every sign-off, assumption and attestation in ``records``."""
    revoked = {
        cast(str, record["revokes"]): address
        for address, record in records.items()
        if "revocation" in record
    }
    statuses: dict[str, Status] = {}
    for address, record in records.items():
        if "revocation" in record:
            continue
        kind = kind_of(record)
        failures: list[Failure] = []
        if address in revoked:
            failures.append(
                _fail(
                    "revoked",
                    "stale_source",
                    address,
                    f"revoked by {revoked[address]}",
                    found=revoked[address],
                )
            )
        until = record.get("valid_until")
        if isinstance(until, str) and until < context.as_of:
            failures.append(
                _fail(
                    "lapsed",
                    "stale_source",
                    address,
                    f"valid until {until}, before {context.as_of}",
                    expected=context.as_of,
                    found=until,
                )
            )
        if kind == "signoff":
            failures.extend(_signoff(address, record, context))
        elif kind == "assumption":
            failures.extend(_assumption(address, record, context))
        else:
            failures.extend(_attestation(address, record, context))
        statuses[address] = Status(address, kind, tuple(failures))
    return statuses


# --------------------------------------------------------------------------
# Per-kind checks
# --------------------------------------------------------------------------


def _signoff(address: str, record: Obj, context: Context) -> Iterable[Failure]:
    covers, bound = cast(Obj, record["covers"]), cast(Obj, record["bound"])
    kind, role = cast(str, covers["kind"]), cast(str, record["role"])
    if not context.policy.allows_signoff(kind, role):
        yield _fail(
            "role",
            "spec_or_mapping",
            address,
            f"role {role!r} may not sign a {kind}",
            found=role,
        )
    document = cast(str | None, covers.get("document"))
    if document is not None:
        info = context.documents.get(document)
        if info is None:
            yield _fail(
                "binding",
                "stale_source",
                address,
                f"covers document {document!r}, which the bundle does not have",
                found=document,
            )
        else:
            yield from _bound(address, bound, info)
    if kind == "text_layer" and covers["source"] not in context.sources:
        yield _fail(
            "binding",
            "stale_source",
            address,
            "confirms a text layer the bundle does not have",
            found=cast(str, covers["source"]),
        )
    if kind == "package" and covers["manifest"] not in context.manifests:
        yield _fail(
            "binding",
            "stale_source",
            address,
            "approves a manifest the bundle does not list",
            found=cast(str, covers["manifest"]),
        )
    yield from _subset(
        address, cast(list[str], bound.get("sources", [])), context.sources, "source"
    )
    yield from _subset(
        address,
        cast(list[str], bound.get("library", [])),
        context.manifests,
        "manifest",
    )


def _bound(address: str, bound: Obj, info: DocumentInfo) -> Iterable[Failure]:
    for key, actual in (("type", info.type), ("document", info.file), ("ir", info.ir)):
        expected = bound.get(key)
        if expected is not None and expected != actual:
            yield _fail(
                "binding",
                "stale_source",
                address,
                f"bound to a different {key}",
                expected=cast(str, expected),
                found=actual,
            )


def _subset(
    address: str, listed: list[str], have: frozenset[str], what: str
) -> Iterable[Failure]:
    for item in listed:
        if item not in have:
            yield _fail(
                "binding",
                "stale_source",
                address,
                f"bound to {what} {item}, which the bundle does not have",
                found=item,
            )


def _assumption(address: str, record: Obj, context: Context) -> Iterable[Failure]:
    name, role = cast(str, record["name"]), cast(str, record["role"])
    if not context.policy.allows_assumption(name, role):
        yield _fail(
            "role",
            "spec_or_mapping",
            address,
            f"role {role!r} may not make the assumption {name!r}",
            found=role,
        )
    covers = cast(Obj, record["covers"])
    for document in cast(list[str], covers.get("documents", [])):
        if document not in context.documents:
            yield _fail(
                "binding",
                "stale_source",
                address,
                f"covers document {document!r}, which the bundle does not have",
                found=document,
            )
    yield from _subset(
        address, cast(list[str], covers.get("sources", [])), context.sources, "source"
    )


def _attestation(address: str, record: Obj, context: Context) -> Iterable[Failure]:
    source = cast(str, record["source"])
    document = context.source_documents.get(source)
    if document is None:
        yield _fail(
            "binding",
            "stale_source",
            address,
            f"cites source {source}, which is not readable",
            found=source,
        )
        return
    try:
        node, start, end = claims.locate(document, cast(Obj, record["locator"]))
        text = claims.shown_text(node) if start is None else _span(node, start, end)
    except LookupError as missing:
        yield _fail(
            "quote",
            "value_vs_source",
            address,
            f"the cited span is not in the source: {missing}",
        )
        return
    quote = cast(str, record["quote"])
    if quote not in text:
        yield _fail(
            "quote",
            "value_vs_source",
            address,
            "the quote is not in the cited span",
            expected=quote,
            found=text,
        )


def _span(node: model.Node | model.CellValue, start: int, end: int | None) -> str:
    if (
        not isinstance(node, model.Paragraph)
        or end is None
        or end > len(node.text)
        or start > end
    ):
        raise LookupError("a span must lie within a paragraph's text")
    return node.text[start:end]


# --------------------------------------------------------------------------
# What a claim or a document may rest on
# --------------------------------------------------------------------------


def covering_signoff(
    record: Obj, status: Status, document: str, claim_id: str, value: claims.Scalar
) -> Failure | None:
    """None when the sign-off is in force and covers exactly this claim and value."""
    if not status.in_force:
        return _fail(
            "not_in_force",
            "stale_source",
            status.address,
            "the sign-off is not in force",
            claim=claim_id,
        )
    covers = cast(Obj, record["covers"])
    if (
        covers["kind"] != "claim"
        or covers["document"] != document
        or covers["claim"] != claim_id
    ):
        return _fail(
            "coverage",
            "spec_or_mapping",
            status.address,
            "the sign-off covers something else",
            claim=claim_id,
        )
    if covers["value"] != value or type(covers["value"]) is not type(value):
        return _fail(
            "coverage",
            "spec_or_mapping",
            status.address,
            "the sign-off approves a different value",
            claim=claim_id,
            expected=claims.default_renderer("", cast(claims.Scalar, covers["value"])),
            found=claims.default_renderer("", value),
        )
    return None


def covering_assumption(
    record: Obj, status: Status, document: str, claim_id: str
) -> Failure | None:
    """None when the assumption is in force and covers this document (or every document)."""
    if not status.in_force:
        return _fail(
            "not_in_force",
            "stale_source",
            status.address,
            "the assumption is not in force",
            claim=claim_id,
        )
    documents = cast(list[str], cast(Obj, record["covers"]).get("documents", []))
    if documents and document not in documents:
        return _fail(
            "coverage",
            "spec_or_mapping",
            status.address,
            "the assumption covers other documents",
            claim=claim_id,
        )
    return None


def covering_attestation(
    record: Obj, status: Status, document: str, claim_id: str, value: claims.Scalar
) -> Failure | None:
    """None when the attestation is in force, covers this claim, and its answer is the value."""
    if not status.in_force:
        return _fail(
            "not_in_force",
            "value_vs_source",
            status.address,
            "the attestation is not in force",
            claim=claim_id,
        )
    covers = cast(Obj, record["covers"])
    if covers["document"] != document or covers["claim"] != claim_id:
        return _fail(
            "coverage",
            "spec_or_mapping",
            status.address,
            "the attestation covers another claim",
            claim=claim_id,
        )
    answer = cast(claims.Scalar, record["answer"])
    if answer != value or type(answer) is not type(value):
        return _fail(
            "answer",
            "spec_or_mapping",
            status.address,
            "the attestation's answer is not the claim's value",
            claim=claim_id,
            expected=claims.default_renderer("", answer),
            found=claims.default_renderer("", value),
        )
    return None


def source_currency(
    document: str,
    used_sources: Iterable[str],
    records: Mapping[str, Obj],
    statuses: Mapping[str, Status],
) -> str | Failure:
    """The in-force source-currency assumption covering the document and every source it uses, else why there is none."""
    needed = set(used_sources)
    best: Failure | None = None
    for address, status in statuses.items():
        record = records[address]
        if status.kind != "assumption" or record["name"] != SOURCE_CURRENCY:
            continue
        covers = cast(Obj, record["covers"])
        documents = cast(list[str], covers.get("documents", []))
        if documents and document not in documents:
            continue
        if not status.in_force:
            best = best or _fail(
                "source_currency",
                "stale_source",
                address,
                f"the source-currency assumption for {document!r} is not in force",
                found=address,
            )
            continue
        listed = set(cast(list[str], covers.get("sources", [])))
        missing = sorted(needed - listed) if listed else []
        if missing:
            best = best or _fail(
                "source_currency",
                "stale_source",
                address,
                f"the source-currency assumption does not cover {missing[0]}",
                found=missing[0],
            )
            continue
        return address
    return best or _fail(
        "source_currency",
        "stale_source",
        None,
        f"no source-currency assumption covers document {document!r}",
    )


def deviation_signoff(
    deviation: Failure,
    document: str,
    records: Mapping[str, Obj],
    statuses: Mapping[str, Status],
) -> Status | None:
    """The sign-off accepting this form deviation, in force if one is, else any match."""
    found: Status | None = None
    # A missing or extra part has no location: it is accepted at its part name, with no text.
    at: Json = deviation.at
    text = deviation.found
    if deviation.code in ("core.form.missing_part", "core.form.extra_part"):
        at = {"path": [deviation.expected or deviation.found]}
        text = ""
    for address, status in statuses.items():
        if status.kind != "signoff":
            continue
        covers = cast(Obj, records[address]["covers"])
        if (
            covers["kind"] == "deviation"
            and covers["document"] == document
            and covers.get("at") == at
            and covers.get("text") == text
        ):
            if status.in_force:
                return status
            found = found or status
    return found


def accepted_goals(
    document: str, records: Mapping[str, Obj], statuses: Mapping[str, Status]
) -> dict[str, Status]:
    """Goal id to the sign-off accepting it for a final (HR-4), in force if one is."""
    accepted: dict[str, Status] = {}
    for address, status in statuses.items():
        if status.kind != "signoff":
            continue
        covers = cast(Obj, records[address]["covers"])
        if covers["kind"] == "open_item" and covers["document"] == document:
            goal = cast(str, covers["goal"])
            if status.in_force or goal not in accepted:
                accepted[goal] = status
    return accepted


def confirmed_layers(
    document: str, records: Mapping[str, Obj], statuses: Mapping[str, Status]
) -> dict[tuple[str, bytes], Status]:
    """(Text layer, canonical locator) to the sign-off confirming it for the document,
    in force if one is (ADR 0004, D5)."""
    confirmed: dict[tuple[str, bytes], Status] = {}
    for address, status in statuses.items():
        if status.kind != "signoff":
            continue
        covers = cast(Obj, records[address]["covers"])
        if covers["kind"] == "text_layer" and covers["document"] == document:
            for locator in cast(list[Json], covers["locators"]):
                key = (cast(str, covers["source"]), canonical.dumps(locator))
                if status.in_force or key not in confirmed:
                    confirmed[key] = status
    return confirmed


def overrides(
    document: str, records: Mapping[str, Obj], statuses: Mapping[str, Status]
) -> list[str]:
    """In-force final_without_verdict sign-offs covering the document (D3), sorted."""
    found = []
    for address, status in statuses.items():
        covers = (
            cast(Obj, records[address]["covers"]) if status.kind == "signoff" else {}
        )
        if (
            status.in_force
            and covers.get("kind") == "final_without_verdict"
            and covers.get("document") == document
        ):
            found.append(address)
    return sorted(found)


def _fail(
    code: str,
    error_class: str,
    address: str | None,
    message: str,
    *,
    claim: str | None = None,
    expected: str | None = None,
    found: str | None = None,
) -> Failure:
    where = "" if address is None else f"record {address}: "
    return Failure(
        code=f"core.record.{code}",
        error_class=error_class,
        message=where + message,
        claim=claim,
        expected=expected,
        found=found,
    )
