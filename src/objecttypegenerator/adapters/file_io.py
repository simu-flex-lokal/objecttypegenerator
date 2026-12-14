"""Results to CSV files."""

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from objecttypegenerator.application.pipeline import GenerationResult


class CsvResultSink:
    """``ResultSink`` writing ``buildings_<AGS>.csv``, ``households_<AGS>.csv``, ``building_physics_<AGS>.csv``
    and ``building_surfaces_<AGS>.csv`` into a directory."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def write(self, result: "GenerationResult", ags: str) -> None:
        """Writes the four tables of ``result``."""
        self._directory.mkdir(parents=True, exist_ok=True)
        tables = {"buildings": result.buildings, "households": result.households,
                  "building_physics": result.building_physics, "building_surfaces": result.building_surfaces}
        for name, table in tables.items():
            table.to_csv(self._directory / f"{name}_{ags}.csv", index=False)
