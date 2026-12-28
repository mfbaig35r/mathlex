"""Levels, status and the verdict (architecture section 4, steps 2 and 9 to 10;
``kernel/spec/verdict.md``).

``check`` is the kernel's one entry point (wired to the readers in
``mathlex_kernel.check``): a bundle directory in, a verdict out. It runs every earlier stage in order, assigns each claim a check level,
computes each document's status and the set's, lists what remains (the goal
list, HR-3), and names every record the result rests on (HR-5) and the trust
root it believed (HR-9). The verdict is canonical JSON and carries no prose
(K-15).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from mathlex_kernel import __version__
from mathlex_kernel.core import (
    bundle,
    canonical,
    claims,
    forms,
    model,
    presentation,
    records,
    rules,
    terms,
)
from mathlex_kernel.core.canonical import CanonicalError, Json
from mathlex_kernel.core.failures import Failure
from mathlex_kernel.core.names import Names

Obj = dict[str, Json]
Reader = Callable[[bytes], model.Document]

#: Media type -> (reader name, reader). Supplied by the caller: the core never
#: imports a reader, so a bundle's trusted base is the core plus the readers it used.
Readers = Mapping[str, tuple[str, Reader]]
LEVELS = ("Matched", "Attested", "Assumed", "Open")
BASE_LEVEL = {"attested": "Attested", "decided": "Assumed", "assumed": "Assumed"}
#: Claim types whose evidence is a source document (HR-8 applies to them).
SOURCED = frozenset({"value", "copied", "embedded"})
RECORD_LISTS = {kind: kind + "s" for kind in records.KINDS}
CLOSES_WITH = {
    "value_vs_source": "a corrected value, a corrected source, or a sign-off covering the claim",
    "spec_or_mapping": "a corrected claim or document type, or a sign-off covering the claim",
    "form_text": "the form text restored, or a sign-off covering the deviation",
    "presentation": "the presentation invariant restored",
    "stale_source": "a current record in force on the as-of date",
    "bundle": "a complete bundle",
    "rule": "claim values that satisfy the rule, or a sign-off accepting the open item",
}


@dataclass(frozen=True)
class Result:
    """A verdict, or the failures that kept the bundle from loading."""

    verdict: Obj | None
    failures: tuple[Failure, ...]

    @property
    def canonical(self) -> bytes:
        return canonical.dumps(self.verdict)


@dataclass(frozen=True)
class TypeDef:
    """A document type as the library defines it, resolved from the bundle."""

    package: str
    schema: rules.TypeSchema
    policy: records.Policy
    form: model.Document | None = None
    spec: forms.FormSpec | None = None
    presentation: presentation.Spec = field(default_factory=presentation.Spec)
    terms: terms.Spec = field(default_factory=terms.Spec)
    #: The derivations and data its package and imports name (ADR 0016).
    names: Names = field(default_factory=Names)


@dataclass
class Run:
    """Everything the verdict accumulates while it is built."""

    verified: bundle.Verified
    readers: Readers
    documents: dict[str, model.Document | None]
    files: dict[str, model.Document | None]
    sources: dict[str, model.Document]
    used: set[str]
    failures: list[Failure]
    relied_on: dict[str, set[str]] = field(
        default_factory=lambda: {
            "signoffs": set(),
            "assumptions": set(),
            "attestations": set(),
        }
    )
    statuses: dict[str, dict[str, records.Status]] = field(default_factory=dict)
    #: Types loaded so far, by kind and reference: a set's documents share a form, read once.
    types: dict[str, TypeDef] = field(default_factory=dict)
    #: The bundle's sources that are text layers (ADR 0004).
    layers: frozenset[str] = frozenset()


def check(root: Path, readers: Readers) -> Result:
    """Verify, read and check the bundle at ``root`` with these readers. Never raises."""
    loaded = bundle.load(root)
    if loaded.bundle is None:
        return Result(None, loaded.failures)
    return Result(build(loaded.bundle, list(loaded.failures), readers), ())


def build(verified: bundle.Verified, failures: list[Failure], readers: Readers) -> Obj:
    """The verdict for a verified bundle."""
    run = Run(
        verified,
        readers,
        {},
        {},
        {},
        set(),
        failures,
        layers=frozenset(
            cast(str, s["hash"])
            for s in cast(list[Obj], verified.bundle["sources"])
            if "layer" in s
        ),
    )
    for source in cast(list[Obj], verified.bundle["sources"]):
        document = _read(
            run, cast(str, source["hash"]), cast(str, source["media_type"]), "source"
        )
        if document is not None:
            run.sources[cast(str, source["hash"])] = document
    entries = cast(list[Obj], verified.bundle["documents"])
    for entry in entries:
        view = cast(str | None, entry.get("view"))
        document = _read(
            run,
            cast(str, entry["file"]),
            cast(str, entry["media_type"]) + ("" if view is None else f"#{view}"),
            f"document {entry['id']!r}",
        )
        run.documents[cast(str, entry["id"])] = document
        run.files[cast(str, entry["file"])] = document
    documents = [_document(run, entry) for entry in entries]
    verdict: Obj = {
        "verdict": "1",
        "kernel": {
            "name": "mathlex-kernel",
            "version": __version__,
            "readers": _strs(run.used),
        },
        "bundle": verified.hash,
        "trust_root": cast(str, verified.bundle["trust_root"]),
        "authority": _authority(verified.trust_root),
        "rehearsal": verified.rehearsal,
        "as_of": verified.bundle["as_of"],
        "documents": cast(list[Json], documents),
    }
    statuses = [cast(str, d["status"]) for d in documents]
    set_type = verified.bundle.get("set_type")
    if set_type is not None:
        verdict["set"] = _set(run, cast(str, set_type), statuses)
        statuses.append(cast(str, cast(Obj, verdict["set"])["status"]))
    if verified.bundle["purpose"] == "final" and "draft" in statuses:
        run.failures.append(
            _fail(
                "purpose",
                "bundle",
                "the bundle asks for a final and a status is draft",
                expected="final_eligible",
                found="draft",
            )
        )
    verdict["relied_on"] = {key: _strs(value) for key, value in run.relied_on.items()}
    verdict["records"] = {
        address: _record_label(verified.records[address])
        for addresses in run.relied_on.values()
        for address in sorted(addresses)
    }
    verdict["unrostered"] = _strs(verified.unrostered)
    verdict["failures"] = [f.to_json() for f in run.failures]
    return verdict


def _record_label(record: Obj) -> Obj:
    """A relied-on record as the verdict names it: its kind, what the record calls itself
    (an assumption's name, what a sign-off covers, an attestation's template), who made it
    and in what role (a model, for an attestation). Addresses stay the citation."""
    kind = next(k for k in records.KINDS if k in record)
    if kind == "attestation":
        template = cast(Obj, record["template"])
        model = cast(Obj, record["model"])
        return {
            "kind": kind,
            "name": f"{template['id']}@{template['version']}",
            "by": f"{model['name']}@{model['version']}",
            "role": "model",
        }
    name = (
        record["name"] if kind == "assumption" else cast(Obj, record["covers"])["kind"]
    )
    return {"kind": kind, "name": name, "by": record["by"], "role": record["role"]}


# --------------------------------------------------------------------------
# Reading and the library
# --------------------------------------------------------------------------


def _read(run: Run, address: str, media_type: str, role: str) -> model.Document | None:
    reader = run.readers.get(media_type)
    if reader is None:
        run.failures.append(
            _fail(
                "reader",
                "bundle",
                f"{role}: no reader for {media_type}",
                found=media_type,
            )
        )
        return None
    run.used.add(reader[0])
    try:
        return reader[1](run.verified.blobs[address])
    except model.ReaderError as error:
        run.failures.append(
            _fail("reader", "bundle", f"{role}: {error}", found=address)
        )
        return None


def _type_def(
    run: Run, type_ref: str, failures: list[Failure], what: str = "types"
) -> TypeDef | None:
    key = f"{what}:{type_ref}"
    if key in run.types:
        return run.types[key]
    name, _, version = type_ref.partition("@")
    for manifest in run.verified.manifests.values():
        if manifest["version"] != version:
            continue
        for entry in cast(list[Obj], manifest.get(what, [])):
            if entry["name"] == name:
                typedef = _load_type(
                    run, cast(str, manifest["package"]), manifest, entry, failures
                )
                # Only a load that succeeded is kept: it recorded nothing, while a failed
                # one records its failures again for each document, as it always has.
                if typedef is not None:
                    run.types[key] = typedef
                return typedef
    failures.append(
        _fail(
            "unknown_type",
            "spec_or_mapping",
            f"no listed package defines {type_ref}",
            found=type_ref,
        )
    )
    return None


def _load_type(
    run: Run, package: str, manifest: Obj, entry: Obj, failures: list[Failure]
) -> TypeDef | None:
    blobs = run.verified.blobs
    try:
        definition = canonical.loads(blobs[cast(str, entry["definition"])])
        schema = rules.TypeSchema.from_json(definition)
        looks = presentation.Spec.from_json(
            cast(Obj, definition).get("presentation", {})
        )
        named = terms.Spec.from_json(
            cast(Obj, definition).get("terms", {}),
            cast(Obj, definition).get("references", []),
            cast(Obj, definition).get("external_references", []),
        )
        policy_address = manifest.get("policy")
        policy = (
            records.Policy()
            if policy_address is None
            else records.Policy.from_json(
                canonical.loads(blobs[cast(str, policy_address)])
            )
        )
        names = _names(run, package)
        form = spec = None
        if "form" in entry:
            spec = forms.FormSpec.from_json(
                canonical.loads(blobs[cast(str, entry["form_spec"])])
            )
            form = _read(
                run,
                cast(str, entry["form"]),
                cast(str, entry["form_media_type"]),
                f"form of {entry['name']}",
            )
            if form is None:
                return None
    except (CanonicalError, ValueError) as error:
        failures.append(
            _fail(
                "library",
                "spec_or_mapping",
                f"the definition of {entry['name']} does not load: {error}",
            )
        )
        return None
    return TypeDef(package, schema, policy, form, spec, looks, named, names)


def _names(run: Run, package: str) -> Names:
    """The names ``package`` and its imports define, each visible to its importers."""
    manifests, blobs = run.verified.manifests, run.verified.blobs
    closure = _closure(manifests, package)

    def blobs_of(key: str) -> dict[str, Json]:
        return {
            p: canonical.loads(blobs[cast(str, manifests[p][key])])
            for p in closure
            if key in manifests[p]
        }

    return Names.read(
        package,
        {p: frozenset(_closure(manifests, p)) for p in closure},
        blobs_of("derivations"),
        blobs_of("data"),
        blobs_of("kinds"),
    )


def _statuses(run: Run, policy: records.Policy, key: str) -> dict[str, records.Status]:
    if key not in run.statuses:
        verified = run.verified
        info = {
            cast(str, d["id"]): records.DocumentInfo(
                cast(str, d["type"]), cast(str, d["file"]), cast(str, d["ir"])
            )
            for d in cast(list[Obj], verified.bundle["documents"])
        }
        context = records.Context(
            as_of=cast(str, verified.bundle["as_of"]),
            documents=info,
            sources=frozenset(
                cast(str, s["hash"])
                for s in cast(list[Obj], verified.bundle["sources"])
            ),
            manifests=frozenset(
                cast(str, m["manifest"])
                for m in cast(list[Obj], verified.bundle["library"])
            ),
            policy=policy,
            source_documents={
                **run.sources,
                **{a: d for a, d in run.files.items() if d is not None},
            },
        )
        run.statuses[key] = records.evaluate(verified.records, context)
    return run.statuses[key]


# --------------------------------------------------------------------------
# One document
# --------------------------------------------------------------------------


def _document(run: Run, entry: Obj) -> Obj:
    document_id, type_ref = cast(str, entry["id"]), cast(str, entry["type"])
    ir = run.verified.irs[document_id]
    ir_claims = cast(list[Obj], ir["claims"])
    document = run.documents[document_id]
    failures: list[Failure] = []
    goals: list[Obj] = []
    caps: dict[str, str] = {}
    typedef = _type_def(run, type_ref, failures)
    statuses = _statuses(
        run,
        typedef.policy if typedef else records.Policy(),
        typedef.package if typedef else "",
    )
    scope = claims.scope_values(
        run.verified.irs,
        document_id,
        None if typedef is None else typedef.names,
        () if typedef is None else typedef.schema.claims,
    )

    if document is None:
        outcomes = [
            claims.Outcome(
                cast(str, c["id"]),
                cast(str, c["type"]),
                cast(str, c["kind"]),
                cast(claims.Scalar | None, c.get("value")),
            )
            for c in ir_claims
        ]
        unread = _fail(
            "unreadable",
            "bundle",
            "the document could not be read, so nothing in it was checked",
        )
        for outcome in outcomes:
            outcome.failures.append(unread)
    else:
        structural = frozenset(
            typedef.spec.optional_sections.values()
            if typedef is not None and typedef.spec is not None
            else ()
        )
        outcomes = claims.check_document(
            ir,
            document,
            run.sources,
            scope,
            structural=structural,
            names=None if typedef is None else typedef.names,
        )

    if typedef is not None:
        for package in _closure(run.verified.manifests, typedef.package):
            if package in run.verified.approvals:
                run.relied_on[RECORD_LISTS["signoff"]].add(
                    run.verified.approvals[package]
                )
                continue
            failures.append(
                _fail(
                    "unapproved_package",
                    "spec_or_mapping",
                    f"package {package!r} has no approval in force; every claim is capped at Assumed",
                    found=package,
                )
            )
            caps["*"] = "Assumed"
        failures.extend(rules.check_schema(ir, typedef.schema))
        failures.extend(rules.check_rules(typedef.schema.rules, scope, typedef.names))
        if document is not None:
            failures.extend(presentation.check(document, typedef.presentation))
            failures.extend(terms.check(document, typedef.terms))
            failures.extend(_accepting(run, document_id, _tracked(document), statuses))
        if (
            typedef.form is not None
            and typedef.spec is not None
            and document is not None
        ):
            failures.extend(
                _form(
                    run,
                    document_id,
                    document,
                    typedef.form,
                    typedef.spec,
                    ir_claims,
                    statuses,
                    typedef.presentation.form,
                )
            )

    used = {
        cast(str, cast(Obj, c["evidence"])["source"])
        for c in ir_claims
        if c["type"] in SOURCED
    }
    currency = records.source_currency(
        document_id, used, run.verified.records, statuses
    )
    if isinstance(currency, Failure):
        failures.append(currency)
        caps["sourced"] = "Assumed"
    else:
        run.relied_on[RECORD_LISTS["assumption"]].add(currency)

    accepted = records.accepted_goals(document_id, run.verified.records, statuses)
    overrides = records.overrides(document_id, run.verified.records, statuses)
    run.relied_on["signoffs"].update(overrides)
    confirmed = records.confirmed_layers(document_id, run.verified.records, statuses)
    certificates = [
        _certificate(run, document_id, c, o, caps, statuses, accepted, confirmed)
        for c, o in zip(ir_claims, outcomes, strict=True)
    ]
    for certificate in certificates:
        if certificate["level"] == "Open":
            goals.append(
                _goal(
                    f"{document_id}:{certificate['claim']}",
                    cast(list[Obj], certificate["failures"]),
                    claim=cast(str, certificate["claim"]),
                )
            )
    blocking = []
    lapsed: list[Failure] = []
    findings: dict[str, int] = {}
    for failure in failures:
        goal_id = _goal_id(document_id, failure)
        status = None if goal_id is None else accepted.get(goal_id)
        if goal_id is None:
            blocking.append(failure)
            findings[failure.code] = findings.get(failure.code, 0) + 1
            count = findings[failure.code]
            finding = f"{document_id}:finding:{failure.code}"
            goals.append(
                _goal(
                    finding if count == 1 else f"{finding}:{count}", [failure.to_json()]
                )
            )
        elif status is not None and status.in_force:
            run.relied_on[RECORD_LISTS["signoff"]].add(status.address)
        else:
            behind = [failure.to_json()]
            if status is not None:
                lapsed.extend(status.failures)
                behind += [f.to_json() for f in status.failures]
            goals.append(
                _goal(
                    goal_id,
                    behind,
                    obligation=failure.claim
                    if failure.code == "core.schema.obligation"
                    else None,
                )
            )
    failures.extend(lapsed)
    final = (
        not goals and not blocking and all(c["level"] != "Open" for c in certificates)
    )
    return {
        "id": document_id,
        "file": entry["file"],
        "type": type_ref,
        "status": "final_eligible" if final else "draft",
        "form_checked": typedef is not None
        and typedef.form is not None
        and document is not None,
        "certificates": cast(list[Json], certificates),
        "goals": cast(list[Json], goals),
        "overrides": cast(list[Json], overrides),
        "failures": [f.to_json() for f in failures],
    }


def _form(
    run: Run,
    document_id: str,
    document: model.Document,
    form: model.Document,
    spec: forms.FormSpec,
    ir_claims: list[Obj],
    statuses: dict[str, records.Status],
    keep: Sequence[str] = (),
) -> Iterable[Failure]:
    locations = {cast(str, c["id"]): cast(Obj | None, c["at"]) for c in ir_claims}
    values = {
        cast(str, c["id"]): cast(claims.Scalar, c["value"])
        for c in ir_claims
        if "value" in c
    }
    yield from _accepting(
        run,
        document_id,
        forms.check_form(document, form, spec, locations, values, keep),
        statuses,
    )


def _accepting(
    run: Run,
    document_id: str,
    found: Iterable[Failure],
    statuses: dict[str, records.Status],
) -> Iterable[Failure]:
    """The deviations no in-force sign-off accepts (forms.md §4); an accepting
    sign-off is relied on, and one not in force is reported beside the deviation."""
    for failure in found:
        if failure.error_class == "presentation":
            yield failure  # no sign-off accepts a lost look (presentation.md §2)
            continue
        accepted = records.deviation_signoff(
            failure, document_id, run.verified.records, statuses
        )
        if accepted is not None and accepted.in_force:
            run.relied_on[RECORD_LISTS["signoff"]].add(accepted.address)
            continue
        yield failure
        if accepted is not None:
            yield from accepted.failures


def _tracked(document: model.Document) -> Iterable[Failure]:
    """Every tracked change is a form deviation (D5, docx.md §8), accepted like any
    other at its paragraph with the accepted view's text."""
    for change in document.changes:
        yield Failure(
            code="core.form.tracked_change",
            error_class="form_text",
            message=f"the paragraph at {list(change.path)} carries a tracked change: "
            "resolve it in the draft or accept it with a deviation sign-off",
            expected=change.original,
            found=change.accepted,
            at={"path": cast(Json, list(change.path))},
        )


def _goal_id(document_id: str, failure: Failure) -> str | None:
    if failure.code == "core.schema.obligation":
        return f"{document_id}:{failure.claim}"
    if failure.code == "core.rule.false":
        return f"{document_id}:rule:{failure.rule}"
    return None


def _goal(
    goal_id: str,
    behind: list[Obj],
    *,
    claim: str | None = None,
    obligation: str | None = None,
) -> Obj:
    """A goal whose reason names every failure ``behind`` it, once each, in order;
    what closes it follows the first."""
    messages = list(dict.fromkeys(cast(str, f["message"]) for f in behind))
    goal: Obj = {
        "id": goal_id,
        "reason": "; ".join(messages),
        "closes_with": CLOSES_WITH[cast(str, behind[0]["error_class"])],
    }
    if claim is not None:
        goal["claim"] = claim
    if obligation is not None:
        goal["obligation"] = obligation
    return goal


# --------------------------------------------------------------------------
# Levels and certificates
# --------------------------------------------------------------------------


def _certificate(
    run: Run,
    document_id: str,
    claim: Obj,
    outcome: claims.Outcome,
    caps: dict[str, str],
    statuses: dict[str, records.Status],
    accepted: dict[str, records.Status],
    confirmed: dict[tuple[str, bytes], records.Status],
) -> Obj:
    evidence = cast(Obj, claim["evidence"])
    cited: dict[str, list[str]] = {
        "signoffs": [],
        "assumptions": [],
        "attestations": [],
    }
    for kind in RECORD_LISTS:
        address = cast(str | None, evidence.get(kind))
        if address is None:
            continue
        failure = _record_backing(run, document_id, outcome, kind, address, statuses)
        if failure is None:
            cited[RECORD_LISTS[kind]].append(address)
            run.relied_on[RECORD_LISTS[kind]].add(address)
        else:
            outcome.failures.append(failure)
    sourced = caps.get("sourced") if outcome.type in SOURCED else None
    layer = _layer_cap(run, outcome, evidence, confirmed, cited)
    reasons = (
        ("formula_cell", outcome.cap),
        ("unapproved_package", caps.get("*")),
        ("source_currency", sourced),
        ("text_layer", layer),
    )
    capped_by = [reason for reason, cap in reasons if cap is not None]
    level = BASE_LEVEL.get(outcome.type, "Matched")
    if capped_by:
        level = LEVELS[max(LEVELS.index(level), LEVELS.index("Assumed"))]
    if outcome.failures:
        level = "Open"
        goal_id = f"{document_id}:{outcome.claim}"
        status = accepted.get(goal_id)
        if status is not None and status.in_force:
            level = "Assumed"
            capped_by.append("accepted_open_item")
            cited["signoffs"].append(status.address)
            run.relied_on[RECORD_LISTS["signoff"]].add(status.address)
        elif status is not None:
            outcome.failures.extend(status.failures)
    certificate: Obj = {
        "claim": outcome.claim,
        "type": outcome.type,
        "kind": outcome.kind,
        "level": level,
        "capped_by": cast(list[Json], capped_by),
        "evidence": evidence,
        "normalizations": _strs(outcome.normalizations),
        "depends_on": _strs(outcome.depends_on),
        **{key: _strs(value) for key, value in cited.items()},
        "failures": [f.to_json() for f in outcome.failures],
    }
    if outcome.value is not None:
        certificate["value"] = outcome.value
    return certificate


def _layer_cap(
    run: Run,
    outcome: claims.Outcome,
    evidence: Obj,
    confirmed: dict[tuple[str, bytes], records.Status],
    cited: dict[str, list[str]],
) -> str | None:
    """Assumed when a sourced claim cites a text layer no in-force sign-off confirms
    at its locator (ADR 0004, D5); a confirmation not in force is reported."""
    if outcome.type not in SOURCED or evidence.get("source") not in run.layers:
        return None
    status = confirmed.get(
        (cast(str, evidence["source"]), canonical.dumps(evidence.get("locator")))
    )
    if status is not None and status.in_force:
        cited["signoffs"].append(status.address)
        run.relied_on[RECORD_LISTS["signoff"]].add(status.address)
        return None
    if status is not None:
        outcome.failures.extend(status.failures)
    return "Assumed"


def _record_backing(
    run: Run,
    document_id: str,
    outcome: claims.Outcome,
    kind: str,
    address: str,
    statuses: dict[str, records.Status],
) -> Failure | None:
    status = statuses.get(address)
    if status is None:
        return _fail(
            "record",
            "stale_source",
            f"record {address} is not on the trust root's roster",
            claim=outcome.claim,
            found=address,
        )
    record = run.verified.records[address]
    value = cast(claims.Scalar, outcome.value)
    if kind == "signoff":
        return records.covering_signoff(
            record, status, document_id, outcome.claim, value
        )
    if kind == "assumption":
        return records.covering_assumption(record, status, document_id, outcome.claim)
    return records.covering_attestation(
        record, status, document_id, outcome.claim, value
    )


def _strs(values: Iterable[str]) -> list[Json]:
    """Sorted, unique strings as a JSON list."""
    return cast(list[Json], sorted(set(values)))


def _closure(manifests: Mapping[str, Obj], package: str) -> list[str]:
    """The package and everything it imports, transitively, in first-seen order."""
    seen = [package]
    for name in seen:
        imports = cast(list[Obj], manifests[name].get("imports", []))
        seen += [cast(str, e["package"]) for e in imports if e["package"] not in seen]
    return seen


# --------------------------------------------------------------------------
# The set
# --------------------------------------------------------------------------


def _set(run: Run, set_type: str, document_statuses: list[str]) -> Obj:
    failures: list[Failure] = []
    setdef = _type_def(run, set_type, failures, "sets")
    if setdef is not None:
        documents = cast(list[Obj], run.verified.bundle["documents"])
        types = [cast(str, d["type"]).split("@")[0] for d in documents]
        declared = [
            claim_id
            for d in documents
            if (typedef := run.types.get(f"types:{d['type']}")) is not None
            for claim_id in typedef.schema.claims
        ]
        failures.extend(rules.check_members(setdef.schema.members, types))
        failures.extend(
            rules.check_rules(
                setdef.schema.rules,
                claims.scope_values(run.verified.irs, "", setdef.names, declared),
                setdef.names,
            )
        )
    final = not failures and all(
        status == "final_eligible" for status in document_statuses
    )
    return {
        "type": set_type,
        "status": "final_eligible" if final else "draft",
        "failures": [f.to_json() for f in failures],
    }


def _authority(trust_root: Obj) -> Obj:
    """Whose word the verdict rests on: the root's authority and its statement, or None
    when it has published none (ADR 0015)."""
    authority = cast(Obj, trust_root["authority"])
    return {
        "kind": authority["kind"],
        "id": authority["id"],
        "statement": authority.get("statement"),
    }


def _fail(
    code: str,
    error_class: str,
    message: str,
    *,
    claim: str | None = None,
    expected: str | None = None,
    found: str | None = None,
) -> Failure:
    return Failure(
        code=f"core.verdict.{code}",
        error_class=error_class,
        message=message,
        claim=claim,
        expected=expected,
        found=found,
    )
