"""The dependency rule: the domain and application layers never depend on adapters or external systems."""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parents[1] / "src" / "objekttypegenerator"
FORBIDDEN_IN_CORE = ("objekttypegenerator.adapters", "objekttypegenerator.cli", "sqlalchemy",
                     "psycopg2", "open_mastr", "yaml")
FORBIDDEN_IN_DOMAIN = FORBIDDEN_IN_CORE + ("objekttypegenerator.application", "logging", "pandas")


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    return names | {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}


def violations(layer: str, forbidden: tuple[str, ...]) -> list[str]:
    return [
        f"{path.relative_to(PACKAGE)} imports {module}"
        for path in sorted((PACKAGE / layer).rglob("*.py"))
        for module in imported_modules(path)
        if module.startswith(forbidden)
    ]


@pytest.mark.parametrize(("layer", "forbidden"), [("domain", FORBIDDEN_IN_DOMAIN), ("application", FORBIDDEN_IN_CORE)])
def test_layer_does_not_import_outer_layers(layer, forbidden):
    assert violations(layer, forbidden) == []
