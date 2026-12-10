"""ERR-1 failure records: claim, rule, expected, found and location.

Every rejection the kernel makes is one of these, never an exception that
escapes. The shape is ``schemas/verdict.v1.json#/$defs/failure``.
"""

from __future__ import annotations

from dataclasses import dataclass

from mathlex_kernel.core.canonical import Json

ERROR_CLASSES = (
    "value_vs_source",
    "spec_or_mapping",
    "form_text",
    "presentation",
    "stale_source",
    "bundle",
    "rule",
)


@dataclass(frozen=True)
class Failure:
    """One failure. ``code`` is a dotted name; ``error_class`` is one of ERROR_CLASSES."""

    code: str
    error_class: str
    message: str
    claim: str | None = None
    rule: str | None = None
    expected: str | None = None
    found: str | None = None
    at: Json = None

    def to_json(self) -> dict[str, Json]:
        """The failure as verdict JSON, with only the fields that are set."""
        out: dict[str, Json] = {
            "code": self.code,
            "error_class": self.error_class,
            "message": self.message,
        }
        for key in ("claim", "rule", "expected", "found", "at"):
            value: Json = getattr(self, key)
            if value is not None:
                out[key] = value
        return out
