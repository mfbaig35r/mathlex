"""The derivation language engine (ADR 0005; ``kernel/spec/prelude.md`` §2).

Expressions are JSON trees over the fixed prelude in ``prelude.py``. The
language is total: every expression either type-checks and evaluates to a
value, or fails with a named :class:`DeriveError`. :func:`check` types an
expression against a :class:`Scope` without evaluating it; :func:`evaluate`
computes a checked expression's value; :func:`run` does both.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
)

from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.names import Names, expand
from mathlex_kernel.core.prelude import OPERATIONS
from mathlex_kernel.core.values import (
    DECIMAL,
    DeriveError,
    Operation,
    Opts,
    Value,
    iso_date,
    render,
    type_of,
    value_from_json,
    value_to_json,
)

__all__ = [
    "OPERATIONS",
    "DeriveError",
    "Scope",
    "Value",
    "check",
    "evaluate",
    "expand",
    "render",
    "run",
    "type_of",
    "value_from_json",
    "value_to_json",
]

#: The one decimal context: 34 significant digits, half-even, errors trapped.
CONTEXT = Context(
    prec=34,
    rounding=ROUND_HALF_EVEN,
    traps=[Overflow, InvalidOperation, DivisionByZero],
)
LEAVES = ("quote", "claim", "number", "text", "bool", "date")


class Scope:
    """What an expression may refer to: the evidence quote, other claims' values, and
    the names it may cite (ADR 0016)."""

    def __init__(
        self,
        quote: str | None = None,
        claims: Mapping[str, Value] | None = None,
        names: Names | None = None,
    ) -> None:
        self.quote = quote
        self.claims = dict(claims or {})
        self.names = Names() if names is None else names

    def claim(self, reference: str, path: str) -> Value:
        if reference not in self.claims:
            raise DeriveError("claim", f"no claim {reference!r} in scope", path)
        return self.claims[reference]


def run(expression: Json, scope: Scope) -> Value:
    """Expand the names it cites, then type-check, then evaluate."""
    expanded = expand(expression, scope.names)
    check(expanded, scope)
    return evaluate(expanded, scope)


def check(expression: Json, scope: Scope, path: str = "") -> str:
    """The type of ``expression`` in ``scope``, or a :class:`DeriveError`."""
    leaf = _leaf(expression, path)
    if leaf is not None:
        return _check_leaf(*leaf, scope, path)
    op, args, opts = _operation(expression, path)
    operation = _lookup(op, path)
    low, high = operation.arity
    if not low <= len(args) <= (len(args) if high is None else high):
        plural = "s" if low != 1 else ""
        wanted = (
            f"at least {low} argument{plural}"
            if high is None
            else f"{low} argument{plural}"
        )
        raise DeriveError("arity", f"{op} takes {wanted}, got {len(args)}", path)
    types = [
        check(arg, scope, f"{path}/args/{index}") for index, arg in enumerate(args)
    ]
    return operation.check(types, opts, path)


def evaluate(expression: Json, scope: Scope, path: str = "") -> Value:
    """The value of a checked expression."""
    leaf = _leaf(expression, path)
    if leaf is not None:
        return _evaluate_leaf(*leaf, scope, path)
    op, args, opts = _operation(expression, path)
    values = [
        evaluate(arg, scope, f"{path}/args/{index}") for index, arg in enumerate(args)
    ]
    try:
        with localcontext(CONTEXT):
            return _lookup(op, path).apply(values, opts, path)
    except DivisionByZero as error:
        raise DeriveError("division_by_zero", "division by zero", path) from error
    except (Overflow, InvalidOperation) as error:
        raise DeriveError(
            "overflow", "the result exceeds the decimal context", path
        ) from error


def _leaf(expression: Json, path: str) -> tuple[str, Json] | None:
    if not isinstance(expression, dict):
        raise DeriveError("syntax", "an expression is an object", path)
    found = [key for key in LEAVES if key in expression]
    if not found:
        return None
    if len(found) > 1 or len(expression) != 1:
        raise DeriveError("syntax", "a leaf has exactly one key", path)
    return found[0], expression[found[0]]


def _operation(expression: Json, path: str) -> tuple[str, list[Json], Opts]:
    if not isinstance(expression, dict) or set(expression) - {"op", "args", "opts"}:
        raise DeriveError("syntax", "an operation has op, args and optional opts", path)
    op, args, opts = (
        expression.get("op"),
        expression.get("args"),
        expression.get("opts", {}),
    )
    if (
        not isinstance(op, str)
        or not isinstance(args, list)
        or not isinstance(opts, dict)
    ):
        raise DeriveError("syntax", "op is a name, args a list, opts an object", path)
    return op, args, opts


def _lookup(op: str, path: str) -> Operation:
    if op not in OPERATIONS:
        raise DeriveError("unknown_op", f"no operation {op!r}", path)
    return OPERATIONS[op]


def _check_leaf(kind: str, value: Json, scope: Scope, path: str) -> str:
    if kind == "quote":
        if value is not True:
            raise DeriveError("syntax", "quote is true", path)
        if scope.quote is None:
            raise DeriveError("quote", "there is no quote in scope", path)
        return "text"
    if kind == "claim":
        if not isinstance(value, str):
            raise DeriveError("syntax", "claim is a reference", path)
        return type_of(scope.claim(value, path))
    if kind == "number":
        if not isinstance(value, str) or not DECIMAL.match(value):
            raise DeriveError("number", f"{value!r} is not a decimal string", path)
        return "number"
    if kind == "bool":
        if not isinstance(value, bool):
            raise DeriveError("syntax", "bool is true or false", path)
        return "bool"
    if kind == "date":
        iso_date(value, path)
        return "date"
    if not isinstance(value, str):
        raise DeriveError("syntax", "text is a string", path)
    return "text"


def _evaluate_leaf(kind: str, value: Json, scope: Scope, path: str) -> Value:
    if kind == "quote":
        return scope.quote or ""
    if kind == "claim":
        return scope.claim(str(value), path)
    if kind == "number":
        return Decimal(str(value))
    if kind == "date":
        return iso_date(value, path)
    if kind == "bool":
        return bool(value)
    return str(value)
