"""Canonical JSON and content addresses (ADR 0003, ``kernel/spec/canonical-json.md``).

Every hashed object in Mathlex is canonical JSON: RFC 8785 (JCS) with two
departures. Numbers other than safe integers are rejected, because decimals
travel as strings, and the output is bytes, because that is what gets hashed.

Two kernels implement this module from the specification and its vectors.
Anything this module does that the specification does not describe is a bug.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable

type Json = bool | int | str | list[Json] | dict[str, Json] | None

#: Largest integer magnitude a JSON integer may have (2**53 - 1). Anything
#: larger is not exactly representable everywhere and must travel as a string.
SAFE_INTEGER = 9_007_199_254_740_991

_SHORT_ESCAPES = {
    '"': '\\"',
    "\\": "\\\\",
    "\b": "\\b",
    "\t": "\\t",
    "\n": "\\n",
    "\f": "\\f",
    "\r": "\\r",
}


class CanonicalError(ValueError):
    """The value cannot be canonical JSON. ``code`` names the rule it broke.

    Codes: ``syntax`` (not JSON), ``number`` (not a safe integer),
    ``duplicate_key``, ``string`` (not valid Unicode), ``type`` (a Python
    value with no JSON form).
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def dumps(value: object) -> bytes:
    """Encode ``value`` as canonical JSON bytes, or raise :class:`CanonicalError`."""
    parts: list[str] = []
    _write(value, parts)
    try:
        return "".join(parts).encode("utf-8")
    except UnicodeEncodeError as error:
        raise CanonicalError("string", "lone surrogate in string") from error


def loads(data: bytes | str) -> Json:
    """Parse JSON strictly: no non-integer numbers, no NaN, no duplicate keys."""
    if isinstance(data, bytes):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise CanonicalError("string", "input is not valid UTF-8") from error
    else:
        text = data
    try:
        value: Json = json.loads(
            text,
            parse_float=_reject_float,
            parse_int=_parse_int,
            parse_constant=_reject_constant,
            object_pairs_hook=_pairs_to_dict,
        )
    except json.JSONDecodeError as error:
        raise CanonicalError("syntax", str(error)) from error
    return value


def canonicalize(data: bytes | str) -> bytes:
    """Parse JSON text strictly and re-encode it canonically."""
    return dumps(loads(data))


def content_address(data: bytes) -> str:
    """The content address of some bytes: ``sha256:`` plus 64 lowercase hex digits."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def address_of(value: object) -> str:
    """The content address of a value's canonical JSON."""
    return content_address(dumps(value))


# --------------------------------------------------------------------------
# Encoding
# --------------------------------------------------------------------------


def _write(value: object, out: list[str]) -> None:
    if value is None:
        out.append("null")
    elif value is True:
        out.append("true")
    elif value is False:
        out.append("false")
    elif isinstance(value, int):
        out.append(_integer(value))
    elif isinstance(value, str):
        out.append(_quote(value))
    elif isinstance(value, list | tuple):
        _write_sequence(value, out)
    elif isinstance(value, dict):
        _write_object(value, out)
    else:
        raise CanonicalError("type", f"{type(value).__name__} has no canonical form")


def _write_sequence(items: Iterable[object], out: list[str]) -> None:
    out.append("[")
    for index, item in enumerate(items):
        if index:
            out.append(",")
        _write(item, out)
    out.append("]")


def _write_object(mapping: dict[object, object], out: list[str]) -> None:
    keys: list[str] = []
    for key in mapping:
        if not isinstance(key, str):
            raise CanonicalError("type", f"object key {key!r} is not a string")
        keys.append(key)
    out.append("{")
    for index, key in enumerate(sorted(keys, key=_utf16_order)):
        if index:
            out.append(",")
        out.append(_quote(key))
        out.append(":")
        _write(mapping[key], out)
    out.append("}")


def _utf16_order(key: str) -> bytes:
    """Sort key for object members: the UTF-16 code units of the name (RFC 8785)."""
    try:
        return key.encode("utf-16-be")
    except UnicodeEncodeError as error:
        raise CanonicalError("string", "lone surrogate in object key") from error


def _integer(value: int) -> str:
    if abs(value) > SAFE_INTEGER:
        raise CanonicalError(
            "number", f"{value} is outside the safe integer range; use a string"
        )
    return str(value)


def _quote(text: str) -> str:
    out = ['"']
    for char in text:
        short = _SHORT_ESCAPES.get(char)
        if short is not None:
            out.append(short)
        elif char < " ":
            out.append(f"\\u{ord(char):04x}")
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


# --------------------------------------------------------------------------
# Strict parsing hooks
# --------------------------------------------------------------------------


def _reject_float(text: str) -> Json:
    raise CanonicalError("number", f"{text} is not an integer; decimals are strings")


def _reject_constant(text: str) -> Json:
    raise CanonicalError("syntax", f"{text} is not JSON")


def _parse_int(text: str) -> int:
    value = int(text)
    _integer(value)
    return value


def _pairs_to_dict(pairs: list[tuple[str, Json]]) -> dict[str, Json]:
    result: dict[str, Json] = {}
    for key, value in pairs:
        if key in result:
            raise CanonicalError("duplicate_key", f"object key {key!r} appears twice")
        result[key] = value
    return result
