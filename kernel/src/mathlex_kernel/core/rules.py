"""Document-type schema, obligations and rules (architecture section 4, steps 6 and 7;
``kernel/spec/schema-rules.md``).

A document type's **schema** says which claims a document of that type has,
their kinds, which are required (obligations, K-12) and which may repeat. A
**rule** is a proposition in the derivation language that must evaluate to
true over a document's claim values, or over a set's (K-4, architecture
section 7). Both are library data; the kernel only applies them.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import cast

from mathlex_kernel.core import derive
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.failures import Failure
from mathlex_kernel.core.names import Names
from mathlex_kernel.core.values import DeriveError, Value

Obj = dict[str, Json]
REPEAT = re.compile(
    r"^(?P<base>[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)\[(?P<index>0|[1-9][0-9]*)\](?P<rest>(?:\.[a-z][a-z0-9_]*)*)$"
)


@dataclass(frozen=True)
class ClaimSpec:
    kind: str
    required: bool = False
    repeat: tuple[int, int | None] | None = None


@dataclass(frozen=True)
class Rule:
    id: str
    holds: Json
    explain: str = ""


@dataclass(frozen=True)
class TypeSchema:
    """The claims a document type has, and the rules it must satisfy."""

    claims: dict[str, ClaimSpec] = field(default_factory=dict)
    rules: tuple[Rule, ...] = ()
    #: For a set type: document type name -> how many of that type the set holds.
    members: dict[str, tuple[int, int | None]] = field(default_factory=dict)

    @classmethod
    def from_json(cls, data: Json) -> TypeSchema:
        """Read a schema; malformed input is a ``ValueError``."""
        schema = _object(data, "type schema")
        claims: dict[str, ClaimSpec] = {}
        for claim_id, raw in _object(schema.get("claims", {}), "claims").items():
            entry = _object(raw, f"claim {claim_id!r}")
            kind, required, repeat = (
                entry.get("kind"),
                entry.get("required", False),
                entry.get("repeat"),
            )
            if not isinstance(kind, str) or not isinstance(required, bool):
                raise ValueError(
                    f"type schema: claim {claim_id!r} needs a kind and a boolean required"
                )
            claims[str(claim_id)] = ClaimSpec(kind, required, _repeat(repeat, claim_id))
        rules = []
        for raw in _list(schema.get("rules", []), "rules"):
            rule = _object(raw, "rule")
            if not isinstance(rule.get("id"), str) or "holds" not in rule:
                raise ValueError(
                    "type schema: a rule needs an id and a holds expression"
                )
            rules.append(
                Rule(str(rule["id"]), rule["holds"], str(rule.get("explain", "")))
            )
        members = {
            str(name): cast(tuple[int, int | None], _repeat(raw, str(name)))
            for name, raw in _object(schema.get("members", {}), "members").items()
        }
        return cls(claims, tuple(rules), members)


def _repeat(raw: Json, claim_id: str) -> tuple[int, int | None] | None:
    if raw is None:
        return None
    entry = _object(raw, f"repeat of {claim_id!r}")
    low, high = entry.get("min", 0), entry.get("max")
    if (
        not isinstance(low, int)
        or isinstance(low, bool)
        or (
            high is not None
            and (not isinstance(high, int) or isinstance(high, bool) or high < low)
        )
    ):
        raise ValueError(
            f"type schema: repeat of {claim_id!r} needs integer min and max"
        )
    return low, high


def _object(value: Json, what: str) -> Obj:
    if not isinstance(value, dict):
        raise ValueError(f"type schema: {what} must be an object")
    return value


def _list(value: Json, what: str) -> list[Json]:
    if not isinstance(value, list):
        raise ValueError(f"type schema: {what} must be a list")
    return value


# --------------------------------------------------------------------------
# Schema and obligations
# --------------------------------------------------------------------------


def check_schema(ir: Obj, schema: TypeSchema) -> list[Failure]:
    """Required claims present, kinds as declared, repeats within bounds, nothing unknown."""
    failures: list[Failure] = []
    present: dict[str, str] = {}
    counts: dict[str, int] = {}
    for claim in cast(list[Obj], ir["claims"]):
        claim_id, kind = cast(str, claim["id"]), cast(str, claim["kind"])
        present[claim_id] = kind
        match = REPEAT.match(claim_id)
        spec_id = f"{match['base']}[]{match['rest']}" if match else claim_id
        if match:
            counts[spec_id] = counts.get(spec_id, 0) + 1
        spec = schema.claims.get(spec_id)
        if spec is None:
            failures.append(
                _fail(
                    "unknown",
                    "spec_or_mapping",
                    f"the document type has no claim {spec_id!r}",
                    claim=claim_id,
                )
            )
        elif spec.kind != kind:
            failures.append(
                _fail(
                    "kind",
                    "spec_or_mapping",
                    f"claim {claim_id!r} is declared as {spec.kind}",
                    claim=claim_id,
                    expected=spec.kind,
                    found=kind,
                )
            )
    for spec_id, spec in schema.claims.items():
        if spec.repeat is not None:
            low, high = spec.repeat
            count = counts.get(spec_id, 0)
            if count < low or (high is not None and count > high):
                bound = f"{low}" if high is None else f"{low} to {high}"
                failures.append(
                    _fail(
                        "repeat",
                        "spec_or_mapping",
                        f"{spec_id!r} appears {count} times; the type allows {bound}",
                        claim=spec_id,
                        expected=bound,
                        found=str(count),
                    )
                )
        elif spec.required and spec_id not in present:
            failures.append(
                _fail(
                    "obligation",
                    "spec_or_mapping",
                    f"the document type requires a claim {spec_id!r}",
                    claim=spec_id,
                )
            )
    return failures


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------


def check_rules(
    rules: tuple[Rule, ...], scope: Mapping[str, Value], names: Names | None = None
) -> list[Failure]:
    """Every rule evaluates to true over the scope; anything else is a failure. A rule
    may cite the ``names`` its package can see (ADR 0016)."""
    failures: list[Failure] = []
    for rule in rules:
        try:
            result = derive.run(rule.holds, derive.Scope(None, scope, names))
        except DeriveError as error:
            failures.append(
                _fail(
                    "invalid",
                    "spec_or_mapping",
                    f"rule {rule.id!r} does not run: {error}",
                    rule=rule.id,
                )
            )
            continue
        if result is not True:
            found = derive.render(result) if not isinstance(result, list) else "a list"
            failures.append(
                _fail(
                    "false",
                    "rule",
                    rule.explain or f"rule {rule.id!r} does not hold",
                    rule=rule.id,
                    expected="true",
                    found=found,
                )
            )
    return failures


def check_members(
    members: Mapping[str, tuple[int, int | None]], types: list[str]
) -> list[Failure]:
    """A set holds only the document types its definition admits, as many of each as it
    says (``schema-rules.md`` §4). ``types`` are the set's documents' type names, without
    versions. A set type that names no members admits anything."""
    if not members:
        return []
    failures: list[Failure] = []
    for name in sorted(set(types) - set(members)):
        failures.append(
            _member(
                f"the set holds a document of type {name!r}, which it does not admit",
                expected=", ".join(sorted(members)),
                found=name,
            )
        )
    for name, (low, high) in members.items():
        count = types.count(name)
        if count < low or (high is not None and count > high):
            bound = (
                f"{low}"
                if high == low
                else f"{low} to {'any' if high is None else high}"
            )
            failures.append(
                _member(
                    f"the set needs {bound} of type {name!r} and holds {count}",
                    expected=bound,
                    found=str(count),
                )
            )
    return failures


def _member(message: str, *, expected: str, found: str) -> Failure:
    return Failure(
        code="core.set.member",
        error_class="rule",
        message=message,
        expected=expected,
        found=found,
    )


def _fail(
    code: str,
    error_class: str,
    message: str,
    *,
    claim: str | None = None,
    rule: str | None = None,
    expected: str | None = None,
    found: str | None = None,
) -> Failure:
    prefix = "core.rule" if code in ("invalid", "false") else "core.schema"
    return Failure(
        code=f"{prefix}.{code}",
        error_class=error_class,
        message=message,
        claim=claim,
        rule=rule,
        expected=expected,
        found=found,
    )
