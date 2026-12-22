"""The form-text check (ADR 0007; ``kernel/spec/forms.md``).

A document type's approved form is a document with holes where claims may
fill text. The kernel requires the document's canonical text outside the
holes to equal the form's text outside them, part by part, under the declared
normalizations and allowances. Every other difference is a deviation, reported
with both texts and the document location, and stays Open until a person
signs it off.

For anchored documents the holes are anchors on both sides and the check is a
straight walk. For unanchored documents the IR's claim locations are the
alignment an untrusted aligner proposed; a wrong alignment produces
deviations and can never pass.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import cast

from mathlex_kernel.core import claims, model
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.failures import Failure

Obj = dict[str, Json]
HOLE = "\x00"
SHOWN_HOLE = "{\u2026}"


@dataclass(frozen=True)
class Marking:
    """Text a draft may carry that the form does not: a DRAFT banner, a timestamp."""

    text: str
    part: str | None = None


@dataclass(frozen=True)
class FormSpec:
    """The library's description of a form: holes, allowances and normalizations."""

    holes: dict[str, str] = field(default_factory=dict)
    normalize: tuple[str, ...] = ()
    draft_marking: tuple[Marking, ...] = ()
    optional_sections: dict[str, str] = field(default_factory=dict)
    repeated_rows: frozenset[str] = frozenset()

    @classmethod
    def from_json(cls, data: Json) -> FormSpec:
        """Read a spec; malformed input is a ``ValueError``."""
        spec = _object(data, "form spec")
        holes = {
            str(k): str(v) for k, v in _object(spec.get("holes", {}), "holes").items()
        }
        markings = tuple(
            Marking(
                str(_object(m, "marking")["text"]),
                cast(str | None, _object(m, "marking").get("part")),
            )
            for m in _list(spec.get("draft_marking", []), "draft_marking")
        )
        normalize = tuple(str(n) for n in _list(spec.get("normalize", []), "normalize"))
        if set(normalize) - set(claims.NORMALIZATIONS):
            raise ValueError(f"form spec: unknown normalization in {list(normalize)}")
        return cls(
            holes=holes,
            normalize=normalize,
            draft_marking=markings,
            optional_sections={
                str(k): str(v)
                for k, v in _object(
                    spec.get("optional_sections", {}), "optional_sections"
                ).items()
            },
            repeated_rows=frozenset(
                str(a) for a in _list(spec.get("repeated_rows", []), "repeated_rows")
            ),
        )


def _object(value: Json, what: str) -> Obj:
    if not isinstance(value, dict):
        raise ValueError(f"form spec: {what} must be an object")
    return value


def _list(value: Json, what: str) -> list[Json]:
    if not isinstance(value, list):
        raise ValueError(f"form spec: {what} must be a list")
    return value


@dataclass(frozen=True)
class Unit:
    """One comparable piece of a part: a paragraph, a table row, a hole, or a table boundary."""

    kind: str
    text: str
    path: model.Path
    #: The runs the unit's text came from, for the looks the form keeps (presentation.md §1).
    runs: tuple[model.Run, ...] = ()
    #: A paragraph's computed numbering label, compared beside its text.
    label: str | None = None


Mask = tuple[str, list[tuple[int, int]]]


def check_form(
    document: model.Document,
    form: model.Document,
    spec: FormSpec,
    locations: Mapping[str, Obj],
    values: Mapping[str, claims.Scalar],
    keep: Sequence[str] = (),
) -> list[Failure]:
    """Every deviation of the document from the form, and every run property in ``keep``
    the form sets by hand that the paired paragraph lost. Empty means the form matches."""
    failures: list[Failure] = []
    form_masks = _form_masks(form, spec, values, failures)
    document_masks = _document_masks(
        document, form, spec, locations, form_masks, failures
    )
    form_units = {part.name: _linearize(part, form_masks) for part in form.parts}
    document_units = {
        part.name: _linearize(part, document_masks) for part in document.parts
    }
    pairs, unpaired_form, unpaired_document = _pair_parts(
        form_units, document_units, spec
    )
    for form_name, document_name in pairs:
        _compare(
            document_name,
            form_units[form_name],
            document_units[document_name],
            spec,
            failures,
            keep,
        )
    for name in unpaired_form:
        failures.append(
            _fail("missing_part", f"the document has no part {name!r}", expected=name)
        )
    for name in unpaired_document:
        if any(
            u.kind != "hole" and not _is_marking(u, name, spec)
            for u in document_units[name]
        ):
            failures.append(
                _fail(
                    "extra_part",
                    f"the document has a part the form does not: {name!r}",
                    found=name,
                )
            )
    return failures


def _pair_parts(
    form_units: Mapping[str, list[Unit]],
    document_units: Mapping[str, list[Unit]],
    spec: FormSpec,
) -> tuple[list[tuple[str, str]], list[str], list[str]]:
    """Which form part is compared with which document part (forms.md section 3).

    Parts pair by name, except headers and footers, whose numbers shift when a removed
    block carried its own: a form header or footer pairs with the first unpaired document
    part of its kind whose units equal it, then the rest of each kind pair in order."""
    pairs: list[tuple[str, str]] = []
    taken: set[str] = set()
    pending: dict[str, list[str]] = {"header": [], "footer": []}
    for name in form_units:
        kind = name.split(":")[0]
        if kind not in pending:
            if name in document_units:
                pairs.append((name, name))
                taken.add(name)
            else:
                pending.setdefault("named", []).append(name)
            continue
        want = _signature(form_units[name], name, spec)
        match = next(
            (
                other
                for other in document_units
                if other not in taken
                and other.split(":")[0] == kind
                and _signature(document_units[other], other, spec) == want
            ),
            None,
        )
        if match is None:
            pending[kind].append(name)
        else:
            pairs.append((name, match))
            taken.add(match)
    unpaired_form = list(pending.pop("named", []))
    for kind, names in pending.items():
        rest = [n for n in document_units if n not in taken and n.split(":")[0] == kind]
        for form_name, document_name in zip(names, rest, strict=False):
            pairs.append((form_name, document_name))
            taken.add(document_name)
        unpaired_form.extend(names[len(rest) :])
    unpaired_document = [n for n in document_units if n not in taken]
    return pairs, unpaired_form, unpaired_document


def _signature(
    units: list[Unit], part: str, spec: FormSpec
) -> tuple[tuple[str, str], ...]:
    return tuple(
        (u.kind, _norm(u.text, spec))
        for u in units
        if not (u.kind == "p" and _is_marking(u, part, spec))
    )


# --------------------------------------------------------------------------
# Masks: which places are holes, skipped, or repeated
# --------------------------------------------------------------------------


def _form_masks(
    form: model.Document,
    spec: FormSpec,
    values: Mapping[str, claims.Scalar],
    failures: list[Failure],
) -> dict[model.Path, Mask]:
    masks: dict[model.Path, Mask] = {}
    for anchor_name in spec.holes:
        _mask_anchor(form, anchor_name, "hole", masks, failures)
    for anchor_name, claim_id in spec.optional_sections.items():
        if claim_id not in values:
            failures.append(
                _fail(
                    "option",
                    f"optional section {anchor_name!r} depends on claim {claim_id!r}, which has no value",
                    expected=claim_id,
                )
            )
        elif values[claim_id] is False:
            _mask_anchor(form, anchor_name, "skip", masks, failures)
    for anchor_name in spec.repeated_rows:
        _mask_anchor(form, anchor_name, "repeat", masks, failures)
    return masks


def _mask_anchor(
    document: model.Document,
    name: str,
    kind: str,
    masks: dict[model.Path, Mask],
    failures: list[Failure],
) -> None:
    try:
        anchor = document.anchor(name)
    except LookupError:
        failures.append(
            _fail("hole", f"the form has no anchor {name!r}", expected=name)
        )
        return
    _add_mask(masks, anchor.path, kind, anchor.start, anchor.end)


def _add_mask(
    masks: dict[model.Path, Mask],
    path: model.Path,
    kind: str,
    start: int | None,
    end: int | None,
) -> None:
    if start is None or end is None:
        masks[path] = (kind, [])
        return
    spans = masks.setdefault(path, ("spans", []))[1]
    if (start, end) not in spans:
        spans.append((start, end))


def _document_masks(
    document: model.Document,
    form: model.Document,
    spec: FormSpec,
    locations: Mapping[str, Obj],
    form_masks: Mapping[model.Path, Mask],
    failures: list[Failure],
) -> dict[model.Path, Mask]:
    masks: dict[model.Path, Mask] = {}
    skipped = [path for path, mask in form_masks.items() if mask[0] == "skip"]
    for anchor_name, claim_id in spec.holes.items():
        if _under(form, anchor_name, skipped):
            continue  # A hole inside a skipped section or row is expected on neither side.
        if locations.get(claim_id) is None:
            failures.append(
                _fail(
                    "hole",
                    f"hole {anchor_name!r} has no located claim {claim_id!r} in the IR",
                    expected=claim_id,
                )
            )
            continue
        try:
            _, start, end = claims.locate(document, locations[claim_id])
        except LookupError as missing:
            failures.append(
                _fail(
                    "hole",
                    f"claim {claim_id!r} is not where the IR says: {missing}",
                    expected=claim_id,
                )
            )
            continue
        _add_mask(masks, _path_of(document, locations[claim_id]), "hole", start, end)
    for anchor_name in spec.repeated_rows:
        _mark_repeat_instances(document, form, anchor_name, masks)
    return masks


def _under(form: model.Document, anchor_name: str, skipped: list[model.Path]) -> bool:
    try:
        path = form.anchor(anchor_name).path
    except LookupError:
        return False
    return any(
        path[: len(prefix)] == prefix and len(path) > len(prefix) for prefix in skipped
    )


def _path_of(document: model.Document, at: Obj) -> model.Path:
    if "anchor" in at:
        return document.anchor(cast(str, at["anchor"])).path
    return tuple(cast(list[model.PathElement], at["path"]))


def _mark_repeat_instances(
    document: model.Document,
    form: model.Document,
    anchor_name: str,
    masks: dict[model.Path, Mask],
) -> None:
    """Rows of the document table that stand where the form's repeated row stands."""
    try:
        row_path = form.anchor(anchor_name).path
        table_path, index = row_path[:-2], cast(int, row_path[-1])
        form_table, document_table = (
            model.locate(form, table_path),
            model.locate(document, table_path),
        )
    except LookupError:
        return
    if not isinstance(form_table, model.Table) or not isinstance(
        document_table, model.Table
    ):
        return
    after = len(form_table.rows) - index - 1
    for row_index in range(index, len(document_table.rows) - after):
        masks[(*table_path, "row", row_index)] = ("instance", [])


# --------------------------------------------------------------------------
# Linearization
# --------------------------------------------------------------------------


def _linearize(part: model.Part, masks: dict[model.Path, Mask]) -> list[Unit]:
    units: list[Unit] = []
    _blocks(part.blocks, (part.name,), masks, units)
    return units


def _blocks(
    blocks: tuple[model.Block, ...],
    prefix: model.Path,
    masks: dict[model.Path, Mask],
    units: list[Unit],
) -> None:
    counts = {"p": 0, "table": 0, "section": 0}
    for block in blocks:
        kind = model.KIND[type(block)]
        path = (*prefix, kind, counts[kind])
        counts[kind] += 1
        mask = masks.get(path, ("none", []))
        if mask[0] == "skip":
            continue
        if mask[0] == "hole":
            units.append(Unit("hole", HOLE, path))
        elif isinstance(block, model.Paragraph):
            spans = [*mask[1], *block.fields]
            units.append(
                Unit(
                    "p",
                    _masked(block.text, spans),
                    path,
                    _outside(block.runs, spans),
                    block.label,
                )
            )
        elif isinstance(block, model.Section):
            _blocks(block.blocks, path, masks, units)
        else:
            units.append(Unit("table-start", "", path))
            for row_index, row in enumerate(block.rows):
                row_path = (*path, "row", row_index)
                row_mask = masks.get(row_path, ("none", []))[0]
                if row_mask == "skip":
                    continue
                row_kind = {"repeat": "repeat", "instance": "instance"}.get(
                    row_mask, "row"
                )
                text, runs = _row_text(row, row_path, masks)
                units.append(Unit(row_kind, text, row_path, runs))
            units.append(Unit("table-end", "", path))


def _row_text(
    row: model.Row, row_path: model.Path, masks: dict[model.Path, Mask]
) -> tuple[str, tuple[model.Run, ...]]:
    cells = []
    runs: list[model.Run] = []
    for cell_index, cell in enumerate(row.cells):
        inner: list[Unit] = []
        _blocks(cell.blocks, (*row_path, "cell", cell_index), masks, inner)
        cells.append("\n".join(unit.text for unit in inner))
        runs.extend(run for unit in inner for run in unit.runs)
    return "\t".join(cells), tuple(runs)


def _masked(text: str, spans: list[tuple[int, int]]) -> str:
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + HOLE + text[end:]
    return text


# --------------------------------------------------------------------------
# Comparison
# --------------------------------------------------------------------------


def _compare(
    part: str,
    expected: list[Unit],
    found: list[Unit],
    spec: FormSpec,
    failures: list[Failure],
    keep: Sequence[str] = (),
) -> None:
    i = j = 0
    while i < len(expected) and j < len(found):
        want, got = expected[i], found[j]
        if got.kind == "p" and _is_marking(got, part, spec):
            j += 1
            continue
        if want.kind == "repeat":
            j = _match_repeats(want, found, j, spec, failures)
            i += 1
            continue
        if want.kind != got.kind:
            failures.append(
                _deviation(
                    want,
                    got,
                    f"the form has a {want.kind} here and the document a {got.kind}",
                )
            )
            return
        if want.kind in ("p", "row"):
            if _norm(want.text, spec) != _norm(got.text, spec):
                step = (
                    _realign(part, expected, found, i, j, spec)
                    if want.kind == "p"
                    else None
                )
                if step is not None:
                    i, j, set_aside = step
                    failures.extend(set_aside)
                    continue
                failures.append(
                    _deviation(want, got, "the document's text differs from the form")
                )
            if want.label != got.label:
                failures.append(
                    _fail(
                        "label",
                        "the document numbers this paragraph differently from the form",
                        expected=want.label,
                        found=got.label,
                        at=_location(got.path),
                    )
                )
            _keep(want, got, keep, failures)
        i += 1
        j += 1
    for want in expected[i:]:
        if want.kind == "repeat":
            failures.append(
                _fail(
                    "repeat",
                    "the document has no row where the form repeats one",
                    expected=_show(want.text),
                    at=_location(want.path),
                )
            )
        elif want.kind not in ("table-start", "table-end"):
            failures.append(
                _fail(
                    "deviation",
                    "the document lacks text the form has",
                    expected=_show(want.text),
                    at=_location(want.path),
                )
            )
    for got in found[j:]:
        if got.kind not in ("table-start", "table-end") and not _is_marking(
            got, part, spec
        ):
            failures.append(
                _fail(
                    "deviation",
                    "the document has text the form does not",
                    found=_show(got.text),
                    at=_location(got.path),
                )
            )


def _realign(
    part: str,
    expected: list[Unit],
    found: list[Unit],
    i: int,
    j: int,
    spec: FormSpec,
) -> tuple[int, int, list[Failure]] | None:
    """Where the two walks agree again after an inserted or a missing paragraph (forms.md §3).

    Looking ahead through paragraphs only: the form's paragraph found later in the document
    sets the document's paragraphs before it aside as text the form lacks; the document's
    paragraph found later in the form sets the form's paragraphs before it aside as text the
    document lacks. The fewer set aside wins, the document's on a tie. Neither found: None."""
    extra = _ahead(found, j, _norm(expected[i].text, spec), spec)
    missing = _ahead(expected, i, _norm(found[j].text, spec), spec)
    if extra is None and missing is None:
        return None
    if missing is None or (extra is not None and extra - j <= missing - i):
        return (
            i,
            cast(int, extra),
            [
                _fail(
                    "deviation",
                    "the document has text the form does not",
                    found=_show(u.text),
                    at=_location(u.path),
                )
                for u in found[j : cast(int, extra)]
                if not _is_marking(u, part, spec)
            ],
        )
    return (
        missing,
        j,
        [
            _fail(
                "deviation",
                "the document lacks text the form has",
                expected=_show(u.text),
                at=_location(u.path),
            )
            for u in expected[i:missing]
        ],
    )


def _ahead(units: list[Unit], start: int, key: str, spec: FormSpec) -> int | None:
    """The first later paragraph whose text is ``key``, without passing anything but
    paragraphs."""
    for k in range(start + 1, len(units)):
        if units[k].kind != "p":
            return None
        if _norm(units[k].text, spec) == key:
            return k
    return None


def _match_repeats(
    want: Unit, found: list[Unit], j: int, spec: FormSpec, failures: list[Failure]
) -> int:
    pattern = re.compile(
        "^"
        + ".*".join(re.escape(piece) for piece in _norm(want.text, spec).split(HOLE))
        + "$",
        re.S,
    )
    matched = 0
    while j < len(found) and found[j].kind == "instance":
        if pattern.match(_norm(found[j].text, spec)) is None:
            failures.append(
                _deviation(
                    want,
                    found[j],
                    "a repeated row differs from the form's template row",
                )
            )
        matched += 1
        j += 1
    if matched == 0:
        failures.append(
            _fail(
                "repeat",
                "the document has no row where the form repeats one",
                expected=_show(want.text),
                at=_location(want.path),
            )
        )
    return j


def _is_marking(unit: Unit, part: str, spec: FormSpec) -> bool:
    return any(
        (m.part is None or m.part == part)
        and _norm(unit.text, spec) == _norm(m.text, spec)
        for m in spec.draft_marking
    )


def _norm(text: str, spec: FormSpec) -> str:
    return claims.normalize(text, list(spec.normalize))


def _show(text: str) -> str:
    return text.replace(HOLE, SHOWN_HOLE)


def _location(path: model.Path) -> Json:
    return {"path": list(path)}


def _keep(want: Unit, got: Unit, keep: Sequence[str], failures: list[Failure]) -> None:
    """Every property in ``keep`` the form's runs set here that the document's runs lost:
    one failure per property, in the presentation class (presentation.md §1)."""
    for prop in keep:
        wanted = _looks(want.runs, prop)
        found = _looks(got.runs, prop)
        missing = [value for value in wanted if value not in found]
        if missing:
            failures.append(
                Failure(
                    code="core.presentation.form",
                    error_class="presentation",
                    message=f"the form sets {prop} {missing[0]} here and the document does not",
                    expected=missing[0],
                    found=", ".join(found) or None,
                    at=_location(got.path),
                )
            )


def _outside(
    runs: tuple[model.Run, ...], spans: list[tuple[int, int]]
) -> tuple[model.Run, ...]:
    """The runs no masked span (a hole or a field) touches: the form's own text."""
    kept: list[model.Run] = []
    offset = 0
    for run in runs:
        end = offset + len(run.text)
        if not any(start < end and offset < stop for start, stop in spans):
            kept.append(run)
        offset = end
    return tuple(kept)


def _looks(runs: tuple[model.Run, ...], prop: str) -> list[str]:
    """The values of one run property set by hand in the runs that carry text, in order."""
    out: list[str] = []
    for run in runs:
        value = getattr(run, prop)
        if value is not None and run.text.strip():
            shown = str(value).lower() if isinstance(value, bool) else str(value)
            if shown not in out:
                out.append(shown)
    return out


def _deviation(want: Unit, got: Unit, message: str) -> Failure:
    return _fail(
        "deviation",
        message,
        expected=_show(want.text),
        found=_show(got.text),
        at=_location(got.path),
    )


def _fail(
    code: str,
    message: str,
    *,
    expected: str | None = None,
    found: str | None = None,
    at: Json = None,
) -> Failure:
    return Failure(
        code=f"core.form.{code}",
        error_class="form_text",
        message=message,
        expected=expected,
        found=found,
        at=at,
    )
