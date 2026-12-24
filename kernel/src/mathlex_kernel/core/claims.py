"""Claim checks (architecture section 4, steps 3 and 4; ``kernel/spec/claims.md``).

For every claim in a document's IR: locate it and compare what the document
shows with the claim's value as its kind renders it (K-9); then check its
evidence by type. ``value`` re-reads the source span, compares the quote
under the declared normalizations and re-runs the derivation; ``derived``
re-runs the derivation over other claims; ``copied`` compares block
structure; ``embedded`` compares object hashes. Each claim gets an
:class:`Outcome`; nothing here assigns a check level, that is the verdict's
job.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import cast

from mathlex_kernel.core import derive, model
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.failures import Failure
from mathlex_kernel.core.names import Names
from mathlex_kernel.core.prelude import UPPER_TO_LOWER
from mathlex_kernel.core.values import DeriveError, Value, render

Obj = dict[str, Json]
Scalar = str | bool | int
#: How a claim kind renders a value as the text a document should show.
KindRenderer = Callable[[str, Scalar], str]

QUOTES = str.maketrans(
    {chr(c): "'" for c in (0x2018, 0x2019, 0x201A, 0x201B)}
    | {chr(c): '"' for c in (0x201C, 0x201D, 0x201E, 0x201F)}
)
DASHES = str.maketrans({chr(0x2011): "-", chr(0x2013): "-", chr(0x00AD): ""})
WHITESPACE = re.compile("[ \t" + chr(0x00A0) + "]+")
#: The closed list of normalizations (ADR 0006), in the order they apply.
NORMALIZATIONS = ("line_breaks", "dashes", "quotes", "whitespace", "case_fold")


@dataclass
class Outcome:
    """What the kernel found for one claim. Failures mean the claim is Open."""

    claim: str
    type: str
    kind: str
    value: Scalar | None
    shown: str | None = None
    failures: list[Failure] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    normalizations: list[str] = field(default_factory=list)
    cap: str | None = None


def default_renderer(kind: str, value: Scalar) -> str:
    """Text as itself, flags as true/false, integers as digits."""
    return render(to_value(value))


def to_value(scalar: Scalar) -> Value:
    """An IR scalar as a derivation value."""
    if isinstance(scalar, bool):
        return scalar
    if isinstance(scalar, int):
        return Decimal(scalar)
    return scalar


def normalize(text: str, ids: list[str]) -> str:
    """Apply the named normalizations (ADR 0006) in their fixed order."""
    for name in NORMALIZATIONS:
        if name not in ids:
            continue
        if name == "line_breaks":
            text = text.replace("\n", " ")
        elif name == "dashes":
            text = text.translate(DASHES)
        elif name == "quotes":
            text = text.translate(QUOTES)
        elif name == "whitespace":
            text = WHITESPACE.sub(" ", text).strip(" ")
        else:
            text = "".join(UPPER_TO_LOWER.get(char, char) for char in text)
    return text


def scope_values(
    irs: Mapping[str, Obj],
    document_id: str,
    names: Names | None = None,
    declared: Iterable[str] = (),
) -> dict[str, Value]:
    """Every value a derivation in ``document_id`` may refer to: own, ``doc:id`` and
    ``*:id``, each read as its kind's type when ``names`` defines the kind (ADR 0016)
    and as written otherwise, or when it does not read. ``*:id`` is the empty list for
    each non-repeating id in ``declared`` that no document has (ADR 0017)."""
    values: dict[str, Value] = {}
    across: dict[str, list[Value]] = {
        claim_id: [] for claim_id in declared if "[" not in claim_id
    }
    for other_id, ir in irs.items():
        for claim in cast(list[Obj], ir["claims"]):
            if claim.get("value") is None:
                continue  # copied and embedded claims, and blanks (§3), have no value
            scalar = cast(Scalar, claim["value"])
            try:
                value = read_value(cast(str, claim.get("kind", "")), scalar, names)
            except DeriveError:
                value = to_value(scalar)
            claim_id = cast(str, claim["id"])
            values[f"{other_id}:{claim_id}"] = value
            across.setdefault(claim_id, []).append(value)
            if other_id == document_id:
                values[claim_id] = value
    values.update({f"*:{claim_id}": items for claim_id, items in across.items()})
    return values


def check_document(
    ir: Obj,
    document: model.Document,
    sources: Mapping[str, model.Document],
    scope: Mapping[str, Value],
    renderer: KindRenderer = default_renderer,
    structural: frozenset[str] = frozenset(),
    names: Names | None = None,
) -> list[Outcome]:
    """Locate and check every claim of one document. Never raises. ``structural`` names
    the claims the type's form lets govern a section or row; only they may be unlocated."""
    claims = cast(list[Obj], ir["claims"])
    cycles = _cycles(claims)
    outcomes = []

    def kind_renderer(kind: str, value: Scalar) -> str:
        return _render(kind, value, names, renderer)

    for claim in claims:
        outcome = Outcome(
            claim=cast(str, claim["id"]),
            type=cast(str, claim["type"]),
            kind=cast(str, claim["kind"]),
            value=cast(Scalar | None, claim.get("value")),
        )
        readable = _readable(outcome, names)
        _check_shown(
            claim, document, kind_renderer if readable else None, outcome, structural
        )
        evidence = cast(Obj, claim["evidence"])
        if outcome.type == "value":
            _check_value(evidence, sources, derive.Scope(None, scope, names), outcome)
        elif outcome.type == "derived":
            _check_derived(evidence, derive.Scope(None, scope, names), outcome)
        elif outcome.type == "copied":
            _check_copied(evidence, document, claim, sources, outcome)
        elif outcome.type == "embedded":
            _check_embedded(evidence, document, claim, sources, outcome)
        if outcome.claim in cycles:
            outcome.failures.append(
                _fail(
                    "cycle",
                    "spec_or_mapping",
                    outcome,
                    "the claim's derivation depends on itself",
                )
            )
        outcomes.append(outcome)
    return outcomes


# --------------------------------------------------------------------------
# Location and what the document shows (K-9)
# --------------------------------------------------------------------------


def shown_text(node: model.Node | model.CellValue) -> str:
    """The canonical text a node shows: paragraphs joined by newlines, cells by tabs."""
    if isinstance(node, model.CellValue):
        return "" if node.value is None else render(node.value)
    if isinstance(node, model.Paragraph):
        return node.text
    if isinstance(node, model.Table):
        return "\n".join(shown_text(row) for row in node.rows)
    if isinstance(node, model.Row):
        return "\t".join(shown_text(cell) for cell in node.cells)
    return "\n".join(shown_text(block) for block in node.blocks)


def locate(
    document: model.Document, at: Obj
) -> tuple[model.Node | model.CellValue, int | None, int | None]:
    """The node a location names, with the span offsets when it is a span."""
    if "anchor" in at:
        anchor = document.anchor(cast(str, at["anchor"]))
        return model.locate(document, anchor.path), anchor.start, anchor.end
    path = tuple(cast(list[model.PathElement], at["path"]))
    start, end = cast(int | None, at.get("start")), cast(int | None, at.get("end"))
    return model.locate(document, path), start, end


def _text_at(document: model.Document, at: Obj) -> str:
    node, start, end = locate(document, at)
    if start is None:
        return shown_text(node)
    if (
        not isinstance(node, model.Paragraph)
        or end is None
        or end > len(node.text)
        or start > end
    ):
        raise LookupError("a span must lie within a paragraph's text")
    return node.text[start:end]


def read_value(kind: str, value: Scalar, names: Names | None) -> Value:
    """``value`` as its kind's type when a package in ``names`` defines the kind (ADR
    0016), else as written; a ``DeriveError`` when it does not read as that type."""
    defined = None if names is None else names.kinds.get(kind)
    if defined is None:
        return to_value(value)
    number = isinstance(value, int) and not isinstance(value, bool)
    return derive.value_from_json({defined.type: str(value) if number else value})


def _render(
    kind: str, value: Scalar, names: Names | None, fallback: KindRenderer
) -> str:
    """The text a document should show: the kind's renderer when a package defines one,
    the value's own rendering when the kind has none, else ``fallback``."""
    defined = None if names is None else names.kinds.get(kind)
    if defined is None:
        return fallback(kind, value)
    read = read_value(kind, value, names)
    if defined.render is None:
        return render(read)
    package, name = defined.render
    result = derive.run(
        {
            "use": {"package": package, "name": name},
            "args": {"value": derive.value_to_json(read)},
        },
        derive.Scope(names=names),
    )
    if not isinstance(result, str):
        raise DeriveError("type", f"the renderer of {kind} gives no text")
    return result


def _readable(outcome: Outcome, names: Names | None) -> bool:
    """Whether the claim's value reads as its kind's type; a failure when it does not."""
    if outcome.value is None:
        return True
    try:
        read_value(outcome.kind, outcome.value, names)
    except DeriveError as error:
        outcome.failures.append(
            _fail(
                "value",
                "spec_or_mapping",
                outcome,
                f"the value does not read as its kind's type: {error}",
            )
        )
        return False
    return True


def _check_shown(
    claim: Obj,
    document: model.Document,
    renderer: KindRenderer | None,
    outcome: Outcome,
    structural: frozenset[str],
) -> None:
    if claim["at"] is None:
        if outcome.claim not in structural:
            outcome.failures.append(
                _fail(
                    "location",
                    "spec_or_mapping",
                    outcome,
                    "the claim has no location, and the type's form names no section or row "
                    "it governs",
                )
            )
        return
    try:
        outcome.shown = _text_at(document, cast(Obj, claim["at"]))
    except LookupError as missing:
        outcome.failures.append(
            _fail(
                "location",
                "spec_or_mapping",
                outcome,
                f"the claim's location is not in the document: {missing}",
            )
        )
        return
    if outcome.value is None or renderer is None:
        return
    try:
        expected = renderer(outcome.kind, outcome.value)
    except DeriveError as error:
        outcome.failures.append(
            _fail(
                "derivation",
                "spec_or_mapping",
                outcome,
                f"the kind's renderer does not run: {error}",
            )
        )
        return
    if outcome.shown != expected:
        outcome.failures.append(
            _fail(
                "shown",
                "spec_or_mapping",
                outcome,
                "the document shows something other than the claim's value",
                expected=expected,
                found=outcome.shown,
            )
        )


# --------------------------------------------------------------------------
# Evidence by claim type
# --------------------------------------------------------------------------


def _source_node(
    evidence: Obj, key: str, sources: Mapping[str, model.Document], outcome: Outcome
) -> tuple[model.Node | model.CellValue, int | None, int | None] | None:
    address = cast(str, evidence["source"])
    if address not in sources:
        outcome.failures.append(
            _fail(
                "source",
                "value_vs_source",
                outcome,
                f"source {address} is not readable",
            )
        )
        return None
    try:
        return locate(sources[address], cast(Obj, evidence[key]))
    except LookupError as missing:
        outcome.failures.append(
            _fail(
                "source",
                "value_vs_source",
                outcome,
                f"the locator is not in the source: {missing}",
            )
        )
        return None


def _check_value(
    evidence: Obj,
    sources: Mapping[str, model.Document],
    scope: derive.Scope,
    outcome: Outcome,
) -> None:
    located = _source_node(evidence, "locator", sources, outcome)
    if located is None:
        return
    node, start, end = located
    if isinstance(node, model.CellValue) and node.formula is not None:
        outcome.cap = "Assumed"
    try:
        found = shown_text(node) if start is None else _span(node, start, end)
    except LookupError as missing:
        outcome.failures.append(
            _fail("source", "value_vs_source", outcome, str(missing))
        )
        return
    quote = cast(str, evidence["quote"])
    outcome.normalizations = cast(list[str], evidence.get("normalize", []))
    if normalize(found, outcome.normalizations) != normalize(
        quote, outcome.normalizations
    ):
        outcome.failures.append(
            _fail(
                "quote",
                "value_vs_source",
                outcome,
                "the quote is not what the source says at the locator",
                expected=quote,
                found=found,
            )
        )
        return
    derivation = evidence.get("derivation")
    if derivation is None:
        if outcome.value is None or normalize(
            quote, outcome.normalizations
        ) != normalize(
            default_renderer(outcome.kind, outcome.value), outcome.normalizations
        ):
            outcome.failures.append(
                _fail(
                    "value",
                    "value_vs_source",
                    outcome,
                    "the value is not the quote",
                    expected=quote,
                    found=None
                    if outcome.value is None
                    else default_renderer(outcome.kind, outcome.value),
                )
            )
        return
    _run_derivation(derivation, derive.Scope(quote, scope.claims, scope.names), outcome)


def _span(node: model.Node | model.CellValue, start: int, end: int | None) -> str:
    if (
        not isinstance(node, model.Paragraph)
        or end is None
        or end > len(node.text)
        or start > end
    ):
        raise LookupError("a span must lie within a paragraph's text")
    return node.text[start:end]


def _check_derived(evidence: Obj, scope: derive.Scope, outcome: Outcome) -> None:
    _run_derivation(evidence["derivation"], scope, outcome)


def _run_derivation(derivation: Json, scope: derive.Scope, outcome: Outcome) -> None:
    outcome.depends_on = sorted(_references(derivation))
    try:
        result = derive.run(derivation, scope)
    except DeriveError as error:
        outcome.failures.append(
            _fail(
                "derivation",
                "spec_or_mapping",
                outcome,
                f"the derivation does not run: {error}",
            )
        )
        return
    expected = (
        None if outcome.value is None else default_renderer(outcome.kind, outcome.value)
    )
    try:
        produced = render(result)
    except DeriveError:
        produced = "a list"
    if produced != expected:
        outcome.failures.append(
            _fail(
                "value",
                "value_vs_source",
                outcome,
                "the derivation does not give the claim's value",
                expected=expected,
                found=produced,
            )
        )


def _check_copied(
    evidence: Obj,
    document: model.Document,
    claim: Obj,
    sources: Mapping[str, model.Document],
    outcome: Outcome,
) -> None:
    located = _source_node(evidence, "locator", sources, outcome)
    if located is None or outcome.shown is None:
        return
    here, _, _ = locate(document, cast(Obj, claim["at"]))
    if _structure(here) != _structure(located[0]):
        outcome.failures.append(
            _fail(
                "copied",
                "value_vs_source",
                outcome,
                "the block differs from the source block in text or structure",
            )
        )


def _check_embedded(
    evidence: Obj,
    document: model.Document,
    claim: Obj,
    sources: Mapping[str, model.Document],
    outcome: Outcome,
) -> None:
    located = _source_node(evidence, "object", sources, outcome)
    if located is None or outcome.shown is None:
        return
    here, _, _ = locate(document, cast(Obj, claim["at"]))
    mine, theirs = _objects(here), _objects(located[0])
    if len(mine) != 1 or len(theirs) != 1:
        outcome.failures.append(
            _fail(
                "embedded",
                "value_vs_source",
                outcome,
                "each side must hold exactly one embedded object",
                expected=str(len(theirs)),
                found=str(len(mine)),
            )
        )
    elif mine != theirs:
        outcome.failures.append(
            _fail(
                "embedded",
                "value_vs_source",
                outcome,
                "the embedded object's bytes differ from the source's",
                expected=theirs[0],
                found=mine[0],
            )
        )


def _objects(node: model.Node | model.CellValue) -> list[str]:
    """A paragraph's objects; a section or cell holding one paragraph stands for it."""
    if isinstance(node, model.Section | model.Cell) and len(node.blocks) == 1:
        node = node.blocks[0]
    return list(node.objects) if isinstance(node, model.Paragraph) else []


def _structure(node: model.Node | model.CellValue) -> Json:
    """A block's text and structure, without run properties."""
    if isinstance(node, model.Paragraph):
        return {"p": node.text, "objects": list(node.objects)}
    if isinstance(node, model.Table):
        return {
            "table": [
                [[_structure(b) for b in cell.blocks] for cell in row.cells]
                for row in node.rows
            ]
        }
    if isinstance(node, model.Row | model.Cell | model.CellValue):
        return shown_text(node)
    return {"blocks": [_structure(b) for b in node.blocks]}


# --------------------------------------------------------------------------
# Dependencies and cycles
# --------------------------------------------------------------------------


def _references(expression: Json) -> set[str]:
    found: set[str] = set()
    if isinstance(expression, dict):
        reference = expression.get("claim")
        if isinstance(reference, str) and len(expression) == 1:
            found.add(reference)
        for child in expression.values():
            found |= _references(child)
    elif isinstance(expression, list):
        for child in expression:
            found |= _references(child)
    return found


def _cycles(claims: list[Obj]) -> set[str]:
    """Claims whose derivations, within this document, depend on themselves."""
    edges: dict[str, set[str]] = {}
    for claim in claims:
        derivation = cast(Obj, claim["evidence"]).get("derivation")
        if derivation is not None:
            edges[cast(str, claim["id"])] = {
                r for r in _references(derivation) if ":" not in r
            }
    cyclic: set[str] = set()
    for start in edges:
        stack, seen = [start], set()
        while stack:
            current = stack.pop()
            for target in edges.get(current, set()):
                if target == start:
                    cyclic.add(start)
                elif target not in seen:
                    seen.add(target)
                    stack.append(target)
    return cyclic


def _fail(
    code: str,
    error_class: str,
    outcome: Outcome,
    message: str,
    *,
    expected: str | None = None,
    found: str | None = None,
) -> Failure:
    return Failure(
        code=f"core.claim.{code}",
        error_class=error_class,
        message=message,
        claim=outcome.claim,
        expected=expected,
        found=found,
    )
