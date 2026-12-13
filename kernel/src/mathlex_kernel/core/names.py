"""Named derivations, library data and kinds (ADR 0016; ``prelude.md`` §10,
``claims.md`` §1).

A package may name derivations (templates with parameters) and data (a list of
dates, such as a holiday calendar). :func:`expand` replaces every citation in an
expression before it is checked, so what the language checks and evaluates is
an ordinary prelude tree: no variables, no user functions (ADR 0005). Expansion
ends because the names a package can see cite each other in no cycle (refused
when the names are read) and because an expanded expression holds at most
:data:`MAX_NODES` nodes.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import cast

from mathlex_kernel.core.canonical import Json
from mathlex_kernel.core.values import DeriveError, iso_date

Obj = dict[str, Json]
Ref = tuple[str, str]
#: The most nodes (leaves and operations) one expanded expression may hold.
MAX_NODES = 10_000
#: The value types a kind may declare.
KIND_TYPES = ("text", "number", "bool", "date")


class NamesError(ValueError):
    """A package's derivations or data are malformed, or cite each other in a cycle."""


@dataclass(frozen=True)
class Definition:
    params: tuple[str, ...]
    body: Json


@dataclass(frozen=True)
class Kind:
    """A claim kind a package defines: its value type, and the derivation (one
    parameter, ``value``) that renders a value as the text a document shows."""

    type: str
    render: Ref | None = None


@dataclass(frozen=True)
class Names:
    """The names one expression may cite: ``package``'s own and its imports'."""

    derivations: Mapping[Ref, Definition] = field(default_factory=dict)
    data: Mapping[Ref, list[str]] = field(default_factory=dict)
    #: package -> the packages its names may cite: itself and its imports.
    visible: Mapping[str, frozenset[str]] = field(default_factory=dict)
    package: str = ""
    kinds: Mapping[str, Kind] = field(default_factory=dict)

    @classmethod
    def read(
        cls,
        package: str,
        visible: Mapping[str, frozenset[str]],
        derivations: Mapping[str, Json],
        data: Mapping[str, Json],
        kinds: Mapping[str, Json] | None = None,
    ) -> Names:
        """Each package's derivations, data and kinds blobs; a malformed one,
        derivations that cite each other in a cycle, or a kind defined twice, is a
        :class:`NamesError`."""
        named: dict[Ref, Definition] = {}
        for owner, blob in derivations.items():
            for name, entry in _entries(blob, f"derivations of {owner}").items():
                params = entry.get("params")
                if set(entry) != {"params", "body"} or not (
                    isinstance(params, list)
                    and all(isinstance(p, str) and p for p in params)
                    and len(set(params)) == len(params)
                ):
                    raise NamesError(
                        f"derivation {owner}:{name} has params, distinct names, and a body"
                    )
                named[owner, name] = Definition(
                    tuple(cast(list[str], params)), entry["body"]
                )
        values: dict[Ref, list[str]] = {}
        for owner, blob in data.items():
            for name, entry in _entries(blob, f"data of {owner}").items():
                dates = entry.get("value")
                if entry.get("type") != "dates" or set(entry) != {"type", "value"}:
                    raise NamesError(f"data {owner}:{name} is a dates list")
                if not isinstance(dates, list):
                    raise NamesError(f"data {owner}:{name} is a dates list")
                for date in dates:
                    try:
                        iso_date(date, f"/{name}")
                    except DeriveError as error:
                        raise NamesError(f"data {owner}:{name}: {error}") from error
                values[owner, name] = cast(list[str], dates)
        _acyclic(named)
        defined: dict[str, Kind] = {}
        for owner, blob in (kinds or {}).items():
            for kind, entry in _entries(blob, f"kinds of {owner}").items():
                if kind in defined:
                    raise NamesError(f"kind {kind} is defined twice")
                defined[kind] = _kind(owner, kind, entry, named)
        return cls(named, values, visible, package, defined)


def expand(expression: Json, names: Names) -> Json:
    """``expression`` with every citation replaced, or a ``DeriveError``."""
    return _Expansion(names).expand(expression, names.package, None, "")


class _Expansion:
    def __init__(self, names: Names) -> None:
        self.names = names
        self.nodes = 0

    def count(self, nodes: int, path: str) -> None:
        self.nodes += nodes
        if self.nodes > MAX_NODES:
            raise DeriveError(
                "too_large", f"the expansion exceeds {MAX_NODES} nodes", path
            )

    def expand(
        self,
        e: Json,
        package: str,
        env: Mapping[str, tuple[Json, int]] | None,
        path: str,
    ) -> Json:
        if not isinstance(e, dict):
            return e
        if "param" in e:
            name = e["param"]
            if env is None or set(e) != {"param"} or name not in env:
                raise DeriveError("param", f"no parameter {name!r} here", path)
            tree, size = env[cast(str, name)]
            self.count(size, path)
            return tree
        if "use" in e:
            owner, definition = self.cite(
                e, "use", self.names.derivations, package, path
            )
            args = e.get("args")
            if set(e) != {"use", "args"} or not isinstance(args, dict):
                raise DeriveError("args", "a citation has use and args", path)
            if set(args) != set(definition.params):
                wanted = ", ".join(definition.params) or "none"
                raise DeriveError("args", f"the arguments are {wanted}", path)
            bound: dict[str, tuple[Json, int]] = {}
            for param in definition.params:
                before = self.nodes
                tree = self.expand(args[param], package, env, f"{path}/args/{param}")
                bound[param] = (tree, self.nodes - before)
            self.nodes -= sum(size for _, size in bound.values())
            return self.expand(definition.body, owner, bound, path)
        self.count(1, path)
        if "op" not in e:
            return e
        out = dict(e)
        if isinstance(e.get("args"), list):
            out["args"] = [
                self.expand(arg, package, env, f"{path}/args/{index}")
                for index, arg in enumerate(cast(list[Json], e["args"]))
            ]
        if isinstance(e.get("opts"), dict):
            out["opts"] = {
                key: self.datum(value, package, f"{path}/opts/{key}")
                for key, value in cast(Obj, e["opts"]).items()
            }
        return out

    def datum(self, value: Json, package: str, path: str) -> Json:
        if not isinstance(value, dict) or "data" not in value:
            return value
        if set(value) != {"data"}:
            raise DeriveError("syntax", "a data citation has data only", path)
        return list(self.cite(value, "data", self.names.data, package, path)[1])

    def cite[T](
        self, e: Obj, key: str, table: Mapping[Ref, T], package: str, path: str
    ) -> tuple[str, T]:
        ref = e[key]
        if not isinstance(ref, dict) or set(ref) != {"package", "name"}:
            raise DeriveError("syntax", f"{key} names a package and a name", path)
        owner, name = ref["package"], ref["name"]
        if not isinstance(owner, str) or not isinstance(name, str):
            raise DeriveError("syntax", f"{key} names a package and a name", path)
        if (
            owner not in self.names.visible.get(package, frozenset())
            or (owner, name) not in table
        ):
            raise DeriveError("unknown_name", f"no {key} {owner}:{name} here", path)
        return owner, table[owner, name]


def _kind(owner: str, kind: str, entry: Obj, named: Mapping[Ref, Definition]) -> Kind:
    """A kind of ``owner``: in its namespace, a value type, and a renderer that is one
    of its derivations taking ``value``."""
    render = entry.get("render")
    if (
        not kind.startswith(f"{owner}.")
        or entry.get("type") not in KIND_TYPES
        or set(entry) - {"type", "render"}
    ):
        raise NamesError(f"kind {kind} of {owner}: in {owner}'s namespace, with a type")
    if render is None:
        return Kind(cast(str, entry["type"]))
    if not isinstance(render, str) or named.get((owner, render)) is None:
        raise NamesError(f"kind {kind}: render names a derivation of {owner}")
    if named[owner, render].params != ("value",):
        raise NamesError(f"kind {kind}: its renderer takes one parameter, value")
    return Kind(cast(str, entry["type"]), (owner, render))


def _entries(blob: Json, what: str) -> dict[str, Obj]:
    if not isinstance(blob, dict) or not all(
        isinstance(v, dict) for v in blob.values()
    ):
        raise NamesError(f"{what}: an object of named entries")
    return cast(dict[str, Obj], blob)


def _acyclic(named: Mapping[Ref, Definition]) -> None:
    """No derivation reaches itself through the ones it cites."""
    done: set[Ref] = set()

    def visit(ref: Ref, trail: tuple[Ref, ...]) -> None:
        if ref in trail:
            cycle = " -> ".join(
                f"{p}:{n}" for p, n in (*trail[trail.index(ref) :], ref)
            )
            raise NamesError(f"named derivations cite each other in a cycle: {cycle}")
        if ref in done or ref not in named:
            return
        for cited in _cites(named[ref].body):
            visit(cited, (*trail, ref))
        done.add(ref)

    for ref in sorted(named):
        visit(ref, ())


def _cites(e: Json) -> list[Ref]:
    if isinstance(e, list):
        return [ref for item in e for ref in _cites(item)]
    if not isinstance(e, dict):
        return []
    found = [ref for value in e.values() for ref in _cites(value)]
    use = e.get("use")
    if isinstance(use, dict) and isinstance(use.get("package"), str):
        found.insert(0, (cast(str, use["package"]), cast(str, use.get("name"))))
    return found
