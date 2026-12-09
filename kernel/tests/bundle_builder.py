"""Builds bundle directories for tests and vectors. Standard library only."""

from __future__ import annotations

from pathlib import Path

from mathlex_kernel.core import canonical
from mathlex_kernel.core.canonical import Json

PREFIX = "sha256:"


class BundleBuilder:
    """Collects blobs by address and writes them beside a ``bundle.json``."""

    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}

    def add(self, data: bytes) -> str:
        """Add raw bytes; return their address."""
        address = canonical.content_address(data)
        self.blobs[address] = data
        return address

    def add_json(self, value: Json) -> str:
        """Add a JSON value as canonical bytes; return its address."""
        return self.add(canonical.dumps(value))

    def write(
        self, root: Path, bundle: Json, *, raw_bundle: bytes | None = None
    ) -> None:
        """Write ``bundle.json`` (canonical unless ``raw_bundle`` is given) and every blob."""
        (root / "blobs").mkdir(parents=True, exist_ok=True)
        data = canonical.dumps(bundle) if raw_bundle is None else raw_bundle
        (root / "bundle.json").write_bytes(data)
        for address, blob in self.blobs.items():
            (root / "blobs" / address[len(PREFIX) :]).write_bytes(blob)
