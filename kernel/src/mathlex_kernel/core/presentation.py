"""Presentation invariants (architecture section 4 step 8, K-11;
``kernel/spec/presentation.md``).

A document type may declare how its text must look, not only what it must say:
the run properties each paragraph style carries, and places that must hold
text rather than images. The library declares; the kernel checks what the
reader carried: a run's resolved looks where the reader resolves styles (docx
since M3 PR 3.2), else what the run sets directly. A property that is not
known passes.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import cast

from mathlex_kernel.core import model
from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.failures import Failure

Obj = dict[str, Json]
PROPERTIES = ("font", "size", "bold", "italic", "caps")


@dataclass(frozen=True)
class Spec:
    """What a document type requires of its presentation."""

    styles: dict[str, dict[str, Json]] = field(default_factory=dict)
    text_only: tuple[str, ...] = ()
    #: Run properties the document keeps as the form sets them by hand (forms.md §3).
    form: tuple[str, ...] = ()

    @classmethod
    def from_json(cls, data: Json) -> Spec:
        """Read a spec; malformed input is a ``ValueError``."""
        if not isinstance(data, dict):
            raise ValueError("presentation: the spec must be an object")
        styles: dict[str, dict[str, Json]] = {}
        raw_styles = data.get("styles", {})
        if not isinstance(raw_styles, dict):
            raise ValueError("presentation: styles must be an object")
        for name, wanted in raw_styles.items():
            if not isinstance(wanted, dict) or set(wanted) - set(PROPERTIES):
                raise ValueError(
                    f"presentation: style {name!r} may require only {PROPERTIES}"
                )
            for key, value in wanted.items():
                if (key in ("font", "size")) != isinstance(value, str) or (
                    key not in ("font", "size")
                ) != isinstance(value, bool):
                    raise ValueError(
                        f"presentation: style {name!r} property {key!r} has the wrong type"
                    )
            styles[str(name)] = dict(wanted)
        text_only = data.get("text_only", [])
        if not isinstance(text_only, list) or not all(
            isinstance(a, str) for a in text_only
        ):
            raise ValueError("presentation: text_only must be a list of anchor names")
        form = data.get("form", [])
        if not isinstance(form, list) or set(form) - set(PROPERTIES):
            raise ValueError(f"presentation: form may name only {PROPERTIES}")
        return cls(
            styles, tuple(str(a) for a in text_only), tuple(str(k) for k in form)
        )


def check(document: model.Document, spec: Spec) -> list[Failure]:
    """Every presentation invariant the document breaks, in document order."""
    failures: list[Failure] = []
    for path, paragraph in _paragraphs(document):
        wanted = spec.styles.get(paragraph.style or "")
        if wanted:
            failures.extend(_style(paragraph, wanted, path))
    for anchor_name in spec.text_only:
        try:
            anchor = document.anchor(anchor_name)
        except LookupError:
            failures.append(
                _fail(
                    "anchor",
                    f"text_only names {anchor_name!r}, which the document does not have",
                    expected=anchor_name,
                )
            )
            continue
        holder = cast(Holder, model.locate(document, anchor.path))
        for path, paragraph in _under(holder, anchor.path):
            if paragraph.objects:
                failures.append(
                    _fail(
                        "image",
                        f"{anchor_name!r} must be text, and holds an embedded object",
                        at={"path": list(path)},
                    )
                )
    return failures


def _style(
    paragraph: model.Paragraph, wanted: dict[str, Json], path: model.Path
) -> Iterable[Failure]:
    for key, value in wanted.items():
        for run in paragraph.runs:
            actual: Json = getattr(run if run.resolved is None else run.resolved, key)
            if key == "caps" and value is True and actual is None and run.text.strip():
                actual = run.text == run.text.upper()
            if actual is not None and actual != value:
                yield _fail(
                    "style",
                    f"style {paragraph.style!r} requires {key} {value!r}",
                    expected=str(value).lower()
                    if isinstance(value, bool)
                    else str(value),
                    found=str(actual).lower()
                    if isinstance(actual, bool)
                    else str(actual),
                    at={"path": list(path)},
                )
                break


Holder = model.Part | model.Block | model.Row | model.Cell


def _paragraphs(
    document: model.Document,
) -> Iterable[tuple[model.Path, model.Paragraph]]:
    for part in document.parts:
        yield from _under(part, (part.name,))


def _under(
    node: Holder, path: model.Path
) -> Iterable[tuple[model.Path, model.Paragraph]]:
    if isinstance(node, model.Paragraph):
        yield path, node
    elif isinstance(node, model.Table):
        for row_index, row in enumerate(node.rows):
            yield from _under(row, (*path, "row", row_index))
    elif isinstance(node, model.Row):
        for cell_index, cell in enumerate(node.cells):
            yield from _blocks(cell.blocks, (*path, "cell", cell_index))
    else:
        yield from _blocks(node.blocks, path)


def _blocks(
    blocks: tuple[model.Block, ...], prefix: model.Path
) -> Iterable[tuple[model.Path, model.Paragraph]]:
    counts = {"p": 0, "table": 0, "section": 0}
    for block in blocks:
        kind = model.KIND[type(block)]
        yield from _under(block, (*prefix, kind, counts[kind]))
        counts[kind] += 1


def _fail(
    code: str,
    message: str,
    *,
    expected: str | None = None,
    found: str | None = None,
    at: Json = None,
) -> Failure:
    return Failure(
        code=f"core.presentation.{code}",
        error_class="presentation",
        message=message,
        expected=expected,
        found=found,
        at=at,
    )
