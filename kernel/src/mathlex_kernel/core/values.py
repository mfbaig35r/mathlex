"""Values and types of the derivation language (``kernel/spec/prelude.md`` §1).

Shared by the engine (``derive``) and the operations (``prelude``). Nothing
here evaluates anything.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from mathlex_kernel.core.canonical import Json

Value = Decimal | str | bool | datetime.date | list["Value"]
Opts = dict[str, Json]
Checker = Callable[[list[str], Opts, str], str]
Applier = Callable[[list[Value], Opts, str], Value]

DECIMAL = re.compile(r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$")
ISO_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class DeriveError(ValueError):
    """An expression is malformed, ill-typed or fails to evaluate. ``code`` names the rule."""

    def __init__(self, code: str, message: str, path: str = "") -> None:
        super().__init__(f"{code} at {path or '/'}: {message}")
        self.code = code
        self.path = path


@dataclass(frozen=True)
class Operation:
    """One prelude operation: its arity, its type rule and its evaluation."""

    arity: tuple[int, int | None]
    check: Checker
    apply: Applier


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


def iso_date(value: Json, path: str, code: str = "date") -> datetime.date:
    """An ISO 8601 calendar date, or a :class:`DeriveError` with ``code``."""
    if not isinstance(value, str) or not ISO_DATE.match(value):
        raise DeriveError(code, f"{value!r} is not an ISO date", path)
    try:
        return datetime.date.fromisoformat(value)
    except ValueError as error:
        raise DeriveError(code, f"{value!r} is not a calendar date", path) from error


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
        return iso_date(raw, path)
    raise DeriveError("syntax", f"{kind!r} is not a typed value", path)
