"""The kernel's embedded schemas are byte-identical to the published ones (json-schema-subset.md §6)."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PUBLISHED = REPO / "schemas"
EMBEDDED = REPO / "kernel" / "src" / "mathlex_kernel" / "schemas"


def _json_files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.glob("*.json")}


def test_embedded_schemas_match_published() -> None:
    published = _json_files(PUBLISHED)
    embedded = _json_files(EMBEDDED)
    assert published, "no published schemas found"
    assert embedded.keys() == published.keys()
    different = sorted(name for name in published if published[name] != embedded[name])
    assert different == [], (
        f"run: cp schemas/*.json kernel/src/mathlex_kernel/schemas/ ({different})"
    )


def test_embedded_folder_holds_only_schemas_and_a_readme() -> None:
    names = sorted(p.name for p in EMBEDDED.iterdir() if p.name != "__pycache__")
    assert all(n.endswith(".json") or n == "README.md" for n in names), names
