"""The derivation language (ADR 0005; ``kernel/spec/prelude.md``).

Expressions are JSON trees over a fixed prelude of ``core.*`` operations.
The language is total: every expression either type-checks and evaluates to
a value, or fails with a named :class:`DeriveError`. Arithmetic is exact
decimal arithmetic in one fixed context; division and rounding declare
their scale and mode. Case operations are defined over a closed character
range so two kernels agree byte for byte.

:func:`check` types an expression against a :class:`Scope` without
evaluating it; :func:`evaluate` computes a checked expression's value;
:func:`run` does both.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import (
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
)
from typing import cast

from mathlex_kernel.core.canonical import Json

Value = Decimal | str | bool | datetime.date | list["Value"]
Opts = dict[str, Json]
Checker = Callable[[list[str], Opts, str], str]
Applier = Callable[[list[Value], Opts, str], Value]

CONTEXT = Context(
    prec=34,
    rounding=ROUND_HALF_EVEN,
    traps=[Overflow, InvalidOperation, DivisionByZero],
)
MODES = {"half_even": ROUND_HALF_EVEN, "half_up": ROUND_HALF_UP}
DECIMAL = re.compile(r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$")
ISO_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
LEAVES = ("quote", "claim", "number", "text", "bool", "date")
WHITESPACE = " \t\n\r"
#: The closed case-mapped range: ASCII letters and the Latin-1 letters with a 1:1 mapping.
LOWER_TO_UPPER = {chr(c): chr(c - 32) for c in range(0x61, 0x7B)} | {
    chr(c): chr(c - 32) for c in range(0xE0, 0xFF) if c != 0xF7
}
UPPER_TO_LOWER = {upper: lower for lower, upper in LOWER_TO_UPPER.items()}
LETTERS = frozenset(LOWER_TO_UPPER) | frozenset(UPPER_TO_LOWER) | {"\u00df", "\u00ff"}
DIGITS = frozenset("0123456789")


class DeriveError(ValueError):
    """An expression is malformed, ill-typed or fails to evaluate. ``code`` names the rule."""

    def __init__(self, code: str, message: str, path: str = "") -> None:
        super().__init__(f"{code} at {path or '/'}: {message}")
        self.code = code
        self.path = path


class Scope:
    """What an expression may refer to: the evidence quote and other claims' values."""

    def __init__(
        self, quote: str | None = None, claims: Mapping[str, Value] | None = None
    ) -> None:
        self.quote = quote
        self.claims = dict(claims or {})

    def claim(self, reference: str, path: str) -> Value:
        if reference not in self.claims:
            raise DeriveError("claim", f"no claim {reference!r} in scope", path)
        return self.claims[reference]


def type_of(value: Value) -> str:
    """The type name of a value: number, text, bool, date, or list:<item type>."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, Decimal):
        return "number"
    if isinstance(value, str):
        return "text"
    if isinstance(value, datetime.date):
        return "date"
    return "list:" + (type_of(value[0]) if value else "any")


def render(value: Value, path: str = "") -> str:
    """A value as text: numbers in plain notation, bools as true/false, dates ISO."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, str):
        return value
    raise DeriveError("type", "a list has no text form", path)


# --------------------------------------------------------------------------
# Checking and evaluation
# --------------------------------------------------------------------------


def run(expression: Json, scope: Scope) -> Value:
    """Type-check then evaluate."""
    check(expression, scope)
    return evaluate(expression, scope)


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
        _date(value, path)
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
        return _date(value, path)
    if kind == "bool":
        return bool(value)
    return str(value)


def _date(value: Json, path: str) -> datetime.date:
    if not isinstance(value, str) or not ISO_DATE.match(value):
        raise DeriveError("date", f"{value!r} is not an ISO date", path)
    try:
        return datetime.date.fromisoformat(value)
    except ValueError as error:
        raise DeriveError("date", f"{value!r} is not a calendar date", path) from error


# --------------------------------------------------------------------------
# Checker factories and option helpers
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Operation:
    arity: tuple[int, int | None]
    check: Checker
    apply: Applier


def _expect(types: list[str], wanted: str, path: str) -> None:
    for index, found in enumerate(types):
        if found != wanted:
            raise DeriveError(
                "type", f"argument {index} is {found}, not {wanted}", path
            )


def _item(list_type: str, path: str) -> str:
    if not list_type.startswith("list:"):
        raise DeriveError("type", f"argument 0 is {list_type}, not a list", path)
    return list_type.removeprefix("list:")


def _all(wanted: str, result: str) -> Checker:
    """Every argument is ``wanted``; the result is ``result``."""

    def checker(types: list[str], _: Opts, path: str) -> str:
        _expect(types, wanted, path)
        return result

    return checker


def _list_of(item: str | None, result: str) -> Checker:
    """One argument, a list (of ``item`` when given); the result is ``result``."""

    def checker(types: list[str], _: Opts, path: str) -> str:
        if item is not None and _item(types[0], path) not in (item, "any"):
            raise DeriveError("type", f"a list of {item}s is needed", path)
        _item(types[0], path)
        return result

    return checker


def _numbers_or_list(types: list[str], opts: Opts, path: str) -> str:
    if len(types) == 1 and types[0].startswith("list:"):
        return _list_of("number", "number")(types, opts, path)
    return _all("number", "number")(types, opts, path)


def _mode(opts: Opts, path: str) -> str:
    mode = opts.get("mode", "half_even")
    if mode not in MODES:
        raise DeriveError(
            "option", f"mode must be half_even or half_up, not {mode!r}", path
        )
    return MODES[str(mode)]


def _int_option(opts: Opts, name: str, path: str, *, minimum: int | None = None) -> int:
    value = opts.get(name)
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or (minimum is not None and value < minimum)
    ):
        bound = "" if minimum is None else f" >= {minimum}"
        raise DeriveError("option", f"{name} must be an integer{bound}", path)
    return value


def _rounded(place_option: str, minimum: int | None) -> Checker:
    def checker(types: list[str], opts: Opts, path: str) -> str:
        _expect(types, "number", path)
        _int_option(opts, place_option, path, minimum=minimum)
        _mode(opts, path)
        return "number"

    return checker


def _check_same(types: list[str], _: Opts, path: str) -> str:
    if types[0] != types[1]:
        raise DeriveError("type", f"cannot compare {types[0]} with {types[1]}", path)
    return "bool"


def _check_ordered(types: list[str], _: Opts, path: str) -> str:
    if types[0] != types[1] or types[0] not in ("number", "date"):
        raise DeriveError("type", f"cannot order {types[0]} and {types[1]}", path)
    return "bool"


def _check_if(types: list[str], _: Opts, path: str) -> str:
    _expect(types[:1], "bool", path)
    if types[1] != types[2]:
        raise DeriveError("type", f"branches are {types[1]} and {types[2]}", path)
    return types[1]


def _check_join(types: list[str], opts: Opts, path: str) -> str:
    _list_of("text", "text")(types, opts, path)
    if "sep" not in opts:
        raise DeriveError("option", "sep is required", path)
    for name in ("sep", "final"):
        if name in opts and not isinstance(opts[name], str):
            raise DeriveError("option", f"{name} must be text", path)
    return "text"


def _check_format(types: list[str], opts: Opts, path: str) -> str:
    pattern, names = opts.get("pattern"), opts.get("names", [])
    if not isinstance(pattern, str):
        raise DeriveError("option", "pattern must be text", path)
    if (
        not isinstance(names, list)
        or len(names) != len(types)
        or not all(isinstance(n, str) for n in names)
    ):
        raise DeriveError("option", "names must list one name per argument", path)
    for index, found in enumerate(types):
        if found.startswith("list:"):
            raise DeriveError("type", f"argument {index} is a list", path)
    holes = set(re.findall(r"\{([^{}]*)\}", pattern))
    if holes != set(names):
        raise DeriveError(
            "option", f"pattern holes {sorted(holes)} do not match names {names}", path
        )
    return "text"


# --------------------------------------------------------------------------
# Appliers
# --------------------------------------------------------------------------


def _numbers(values: list[Value]) -> list[Decimal]:
    source = values[0] if len(values) == 1 and isinstance(values[0], list) else values
    return [v for v in source if isinstance(v, Decimal)]


def _texts(values: list[Value]) -> list[str]:
    source = values[0] if len(values) == 1 and isinstance(values[0], list) else values
    return [v for v in source if isinstance(v, str)]


def _product(values: list[Value], _: Opts, __: str) -> Value:
    result = Decimal(1)
    for number in _numbers(values):
        result *= number
    return result


def _quantize(value: Decimal, places: int, mode: str) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=mode)


def _div(values: list[Value], opts: Opts, path: str) -> Value:
    left, right = _numbers(values)
    return _quantize(
        left / right, _int_option(opts, "scale", path, minimum=0), _mode(opts, path)
    )


def _round(values: list[Value], opts: Opts, path: str) -> Value:
    return _quantize(
        _numbers(values)[0], _int_option(opts, "place", path), _mode(opts, path)
    )


def _extreme(values: list[Value], path: str, *, largest: bool) -> Value:
    numbers = _numbers(values)
    if not numbers:
        raise DeriveError("empty", f"{'max' if largest else 'min'} of nothing", path)
    return max(numbers) if largest else min(numbers)


def _eq(left: Value, right: Value) -> bool:
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _eq(a, b) for a, b in zip(left, right, strict=True)
        )
    return left == right


def _ordered(left: Value, right: Value, *, strict: bool) -> bool:
    if isinstance(left, Decimal) and isinstance(right, Decimal):
        return left < right if strict else left <= right
    if isinstance(left, datetime.date) and isinstance(right, datetime.date):
        return left < right if strict else left <= right
    raise DeriveError("type", "only numbers and dates are ordered")


def _all_equal(values: list[Value], _: Opts, __: str) -> Value:
    items = cast(list[Value], values[0])
    return all(_eq(items[0], item) for item in items[1:])


def _map_case(table: dict[str, str]) -> Applier:
    def apply(values: list[Value], _: Opts, path: str) -> Value:
        text = str(values[0])
        for char in text:
            if ord(char) > 0xFF:
                raise DeriveError(
                    "text_range",
                    f"U+{ord(char):04X} is outside the case-mapped range",
                    path,
                )
        return "".join(table.get(char, char) for char in text)

    return apply


def _title(values: list[Value], opts: Opts, path: str) -> Value:
    lowered = str(_map_case(UPPER_TO_LOWER)(values, opts, path))
    out, start = [], True
    for char in lowered:
        out.append(
            LOWER_TO_UPPER.get(char, char) if start and char in LETTERS else char
        )
        start = char not in LETTERS and char not in DIGITS
    return "".join(out)


def _join(values: list[Value], opts: Opts, _: str) -> Value:
    texts = _texts(values)
    sep, final = str(opts["sep"]), opts.get("final")
    if final is None or len(texts) < 2:
        return sep.join(texts)
    return sep.join(texts[:-1]) + str(final) + texts[-1]


def _format(values: list[Value], opts: Opts, path: str) -> Value:
    text = str(opts["pattern"])
    for name, value in zip(cast(list[str], opts["names"]), values, strict=True):
        text = text.replace("{" + name + "}", render(value, path))
    return text


OPERATIONS: dict[str, Operation] = {
    "core.add": Operation(
        (2, None),
        _all("number", "number"),
        lambda v, o, p: sum(_numbers(v), Decimal(0)),
    ),
    "core.sub": Operation(
        (2, 2),
        _all("number", "number"),
        lambda v, o, p: _numbers(v)[0] - _numbers(v)[1],
    ),
    "core.mul": Operation((2, None), _all("number", "number"), _product),
    "core.div": Operation((2, 2), _rounded("scale", 0), _div),
    "core.round": Operation((1, 1), _rounded("place", None), _round),
    "core.min": Operation(
        (1, None), _numbers_or_list, lambda v, o, p: _extreme(v, p, largest=False)
    ),
    "core.max": Operation(
        (1, None), _numbers_or_list, lambda v, o, p: _extreme(v, p, largest=True)
    ),
    "core.sum": Operation(
        (1, None), _numbers_or_list, lambda v, o, p: sum(_numbers(v), Decimal(0))
    ),
    "core.eq": Operation((2, 2), _check_same, lambda v, o, p: _eq(v[0], v[1])),
    "core.lt": Operation(
        (2, 2), _check_ordered, lambda v, o, p: _ordered(v[0], v[1], strict=True)
    ),
    "core.le": Operation(
        (2, 2), _check_ordered, lambda v, o, p: _ordered(v[0], v[1], strict=False)
    ),
    "core.and": Operation(
        (2, None), _all("bool", "bool"), lambda v, o, p: all(x is True for x in v)
    ),
    "core.or": Operation(
        (2, None), _all("bool", "bool"), lambda v, o, p: any(x is True for x in v)
    ),
    "core.not": Operation(
        (1, 1), _all("bool", "bool"), lambda v, o, p: v[0] is not True
    ),
    "core.if": Operation(
        (3, 3), _check_if, lambda v, o, p: v[1] if v[0] is True else v[2]
    ),
    "core.all_equal": Operation((1, 1), _list_of(None, "bool"), _all_equal),
    "core.count": Operation(
        (1, 1),
        _list_of(None, "number"),
        lambda v, o, p: Decimal(len(cast(list[Value], v[0]))),
    ),
    "core.upper": Operation((1, 1), _all("text", "text"), _map_case(LOWER_TO_UPPER)),
    "core.lower": Operation((1, 1), _all("text", "text"), _map_case(UPPER_TO_LOWER)),
    "core.title": Operation((1, 1), _all("text", "text"), _title),
    "core.trim": Operation(
        (1, 1), _all("text", "text"), lambda v, o, p: str(v[0]).strip(WHITESPACE)
    ),
    "core.concat": Operation(
        (1, None), _all("text", "text"), lambda v, o, p: "".join(_texts(v))
    ),
    "core.join": Operation((1, 1), _check_join, _join),
    "core.lines": Operation(
        (1, 1), _list_of("text", "text"), lambda v, o, p: "\n".join(_texts(v))
    ),
    "core.format": Operation((0, None), _check_format, _format),
}


# --------------------------------------------------------------------------
# JSON form of values (for vectors and scopes)
# --------------------------------------------------------------------------


def value_to_json(value: Value) -> Json:
    """A typed JSON form: {"number": "3"}, {"text": ...}, {"bool": ...}, {"date": ...}, {"list": [...]}."""
    if isinstance(value, list):
        return {"list": [value_to_json(item) for item in value]}
    if isinstance(value, bool):
        return {"bool": value}
    return {type_of(value): render(value)}


def value_from_json(data: Json, path: str = "") -> Value:
    """The inverse of :func:`value_to_json`; malformed input is a :class:`DeriveError`."""
    if not isinstance(data, dict) or len(data) != 1:
        raise DeriveError("syntax", "a value has exactly one typed key", path)
    ((kind, raw),) = data.items()
    if kind == "list" and isinstance(raw, list):
        return [
            value_from_json(item, f"{path}/{index}") for index, item in enumerate(raw)
        ]
    if kind == "bool" and isinstance(raw, bool):
        return raw
    if kind == "number" and isinstance(raw, str) and DECIMAL.match(raw):
        return Decimal(raw)
    if kind == "text" and isinstance(raw, str):
        return raw
    if kind == "date":
        return _date(raw, path)
    raise DeriveError("syntax", f"{kind!r} is not a typed value", path)
