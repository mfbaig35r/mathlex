"""A validator for the subset of JSON Schema 2020-12 the published schemas use.

Specified in ``kernel/spec/json-schema-subset.md``. The kernel validates every
JSON object in a bundle against the same published schemas producers use, so
the schema is the single description of what the kernel accepts. A schema
that uses a keyword outside the subset is refused when loaded, never silently
ignored: an ignored keyword would make the kernel accept what the schema
rejects.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import cast

from mathlex_kernel.core import canonical
from mathlex_kernel.core.canonical import Json

#: Every keyword a schema may use. Anything else is an error at load time.
KEYWORDS = frozenset(
    {
        "$schema",
        "$id",
        "$comment",
        "title",
        "description",
        "$defs",
        "$ref",
        "type",
        "const",
        "enum",
        "pattern",
        "minLength",
        "minimum",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "minItems",
        "uniqueItems",
        "oneOf",
    }
)

#: The type names a schema may use. ``number`` is absent on purpose: canonical
#: JSON has no non-integer numbers.
TYPES = frozenset({"object", "array", "string", "integer", "boolean", "null"})


class UnsupportedSchemaError(ValueError):
    """The schema uses something outside the subset, or a reference does not resolve."""


@dataclass(frozen=True)
class Problem:
    """One way an instance fails its schema, at a JSON pointer."""

    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path or '/'}: {self.message}"


def _is_type(value: Json, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "null":
        return value is None
    return isinstance(value, {"object": dict, "array": list, "string": str}[name])


def _same(left: Json, right: Json) -> bool:
    """JSON equality: ``true`` is not ``1`` and key order does not matter."""
    return canonical.dumps(left) == canonical.dumps(right)


def _escape(part: str) -> str:
    return part.replace("~", "~0").replace("/", "~1")


def _unescape(part: str) -> str:
    return part.replace("~1", "/").replace("~0", "~")


class Validator:
    """Validates instances against a set of schema documents that reference each other by ``$id``."""

    def __init__(self, documents: Iterable[Json]) -> None:
        self._documents: dict[str, dict[str, Json]] = {}
        pending: list[tuple[str, str, str]] = []
        for document in documents:
            if not isinstance(document, dict) or not isinstance(
                document.get("$id"), str
            ):
                raise UnsupportedSchemaError("every schema document needs a string $id")
            document_id = str(document["$id"])
            self._documents[document_id] = document
            _check_supported(document, document_id, "", pending)
        for ref, base, where in pending:
            try:
                self._resolve(ref, base)
            except (KeyError, TypeError) as error:
                raise UnsupportedSchemaError(
                    f"{where}: $ref {ref!r} does not resolve"
                ) from error

    def validate(self, schema_id: str, instance: Json) -> list[Problem]:
        """Every problem with ``instance`` under the schema ``schema_id``; empty when valid."""
        problems: list[Problem] = []
        self._apply(self._documents[schema_id], schema_id, instance, "", problems)
        return problems

    def _resolve(self, ref: str, base: str) -> tuple[dict[str, Json], str]:
        document_id, _, pointer = ref.partition("#")
        base = document_id or base
        node: Json = self._documents[base]
        for part in pointer.split("/")[1:]:
            if not isinstance(node, dict):
                raise TypeError(ref)
            node = node[_unescape(part)]
        if not isinstance(node, dict):
            raise TypeError(ref)
        return node, base

    def _apply(
        self,
        schema: dict[str, Json],
        base: str,
        instance: Json,
        path: str,
        problems: list[Problem],
    ) -> None:
        ref = schema.get("$ref")
        if isinstance(ref, str):
            target, target_base = self._resolve(ref, base)
            self._apply(target, target_base, instance, path, problems)
        if "type" in schema:
            allowed = schema["type"]
            names = [allowed] if isinstance(allowed, str) else allowed
            if not isinstance(names, list) or not any(
                _is_type(instance, str(name)) for name in names
            ):
                problems.append(Problem(path, f"is not of type {allowed!r}"))
        if "const" in schema and not _same(instance, schema["const"]):
            problems.append(Problem(path, f"is not the constant {schema['const']!r}"))
        if "enum" in schema:
            options = schema["enum"]
            if not isinstance(options, list) or not any(
                _same(instance, option) for option in options
            ):
                problems.append(Problem(path, f"is not one of {options!r}"))
        if isinstance(instance, str):
            self._apply_string(schema, instance, path, problems)
        if isinstance(instance, int) and not isinstance(instance, bool):
            minimum = schema.get("minimum")
            if isinstance(minimum, int) and instance < minimum:
                problems.append(Problem(path, f"is less than {minimum}"))
        if isinstance(instance, dict):
            self._apply_object(schema, base, instance, path, problems)
        if isinstance(instance, list):
            self._apply_array(schema, base, instance, path, problems)
        one_of = schema.get("oneOf")
        if isinstance(one_of, list):
            matches = 0
            for branch in one_of:
                scratch: list[Problem] = []
                self._apply(
                    cast(dict[str, Json], branch), base, instance, path, scratch
                )
                matches += not scratch
            if matches != 1:
                problems.append(
                    Problem(
                        path, f"matches {matches} of {len(one_of)} alternatives, not 1"
                    )
                )

    def _apply_string(
        self, schema: dict[str, Json], instance: str, path: str, problems: list[Problem]
    ) -> None:
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and re.search(pattern, instance) is None:
            problems.append(Problem(path, f"does not match {pattern!r}"))
        min_length = schema.get("minLength")
        if isinstance(min_length, int) and len(instance) < min_length:
            problems.append(Problem(path, f"is shorter than {min_length}"))

    def _apply_object(
        self,
        schema: dict[str, Json],
        base: str,
        instance: dict[str, Json],
        path: str,
        problems: list[Problem],
    ) -> None:
        properties = schema.get("properties")
        known: dict[str, Json] = properties if isinstance(properties, dict) else {}
        for name, subschema in known.items():
            if name in instance and isinstance(subschema, dict):
                self._apply(
                    subschema, base, instance[name], f"{path}/{_escape(name)}", problems
                )
        required = schema.get("required")
        if isinstance(required, list):
            for required_name in required:
                if str(required_name) not in instance:
                    problems.append(
                        Problem(path, f"is missing required property {required_name!r}")
                    )
        additional = schema.get("additionalProperties")
        if additional is not None and additional is not True:
            for name, member in instance.items():
                if name in known:
                    continue
                if isinstance(additional, dict):
                    self._apply(
                        additional,
                        base,
                        member,
                        f"{path}/{_escape(name)}",
                        problems,
                    )
                else:
                    problems.append(Problem(path, f"has unexpected property {name!r}"))

    def _apply_array(
        self,
        schema: dict[str, Json],
        base: str,
        instance: list[Json],
        path: str,
        problems: list[Problem],
    ) -> None:
        items = schema.get("items")
        if isinstance(items, dict):
            for index, element in enumerate(instance):
                self._apply(items, base, element, f"{path}/{index}", problems)
        min_items = schema.get("minItems")
        if isinstance(min_items, int) and len(instance) < min_items:
            problems.append(Problem(path, f"has fewer than {min_items} items"))
        if schema.get("uniqueItems") is True:
            seen = {canonical.dumps(element) for element in instance}
            if len(seen) != len(instance):
                problems.append(Problem(path, "has duplicate items"))


def _check_supported(
    schema: Json, base: str, where: str, pending: list[tuple[str, str, str]]
) -> None:
    """Refuse any keyword or type outside the subset, and collect $refs to resolve later."""
    if not isinstance(schema, dict):
        raise UnsupportedSchemaError(f"{where or '/'}: a schema must be an object")
    for key, value in schema.items():
        here = f"{where}/{key}"
        if key not in KEYWORDS:
            raise UnsupportedSchemaError(f"{here}: unsupported keyword")
        if key == "$ref" and isinstance(value, str):
            pending.append((value, base, here))
        elif key in ("properties", "$defs") and isinstance(value, dict):
            for name, subschema in value.items():
                _check_supported(subschema, base, f"{here}/{_escape(name)}", pending)
        elif key == "items" or (
            key == "additionalProperties" and isinstance(value, dict)
        ):
            _check_supported(value, base, here, pending)
        elif key == "oneOf" and isinstance(value, list):
            for index, branch in enumerate(value):
                _check_supported(branch, base, f"{here}/{index}", pending)
        elif key == "type":
            names = [value] if isinstance(value, str) else value
            if not isinstance(names, list) or any(name not in TYPES for name in names):
                raise UnsupportedSchemaError(f"{here}: unsupported type {value!r}")
