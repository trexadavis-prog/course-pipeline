"""Render the import-linter layer contracts as small Mermaid diagrams.

The contracts in ``pyproject.toml`` ARE the architecture (ADR 0002); this script
is how a reader sees them without reading TOML. Every layers contract is drawn,
not just the top-level one, so a package that grows its own internal layering
appears here the moment the linter starts enforcing it. Layer lists are read
from the contracts and never restated here, so a diagram cannot describe a
layering the linter does not enforce. ``tests/test_architecture_docs.py`` fails
if the committed output and this renderer disagree.
"""

from __future__ import annotations

import tomllib
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = ROOT / "pyproject.toml"
OUTPUT = ROOT / "docs" / "architecture-layers.md"

#: Separator import-linter uses for modules sharing one layer.
SAME_LAYER = " | "


def layer_contracts() -> list[tuple[str, list[str]]]:
    """Every layers contract as ``(container, layers top-first)``."""
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    contracts = data["tool"]["importlinter"]["contracts"]
    return [
        (
            str(contract["containers"][0]),
            [str(layer) for layer in contract["layers"]],
        )
        for contract in contracts
        if contract["type"] == "layers"
    ]


def render() -> str:
    lines = [
        "# Enforced architecture layers",
        "",
        "<!-- GENERATED FILE. Run `python scripts/render_architecture_layers.py`. -->",
        "",
        "Dependencies flow downward only: a module may import from any layer below",
        "it and from none above it. Names sharing a node share a layer and may not",
        "import each other. The source of truth is the `[tool.importlinter]` layers",
        "contracts in `pyproject.toml` -- see ADR 0002.",
        "",
        "A container's own `__init__` is not a layer, so its imports are",
        "unconstrained -- which is what lets a package import its own submodules",
        "for their registration side effects without inverting the layering.",
    ]
    for index, (container, layers) in enumerate(layer_contracts()):
        node_ids = [f"C{index}L{depth}" for depth, _ in enumerate(layers)]
        lines.extend(["", f"## `{container}`", "", "```mermaid", "flowchart TD"])
        for node_id, layer in zip(node_ids, layers, strict=True):
            # Nested same-quote f-strings are a 3.12 feature; the floor is 3.11.
            label = layer.replace(SAME_LAYER, " / ")
            lines.append(f'    {node_id}["{label}"]')
        lines.extend(f"    {upper} --> {lower}" for upper, lower in pairwise(node_ids))
        lines.append("```")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    OUTPUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
