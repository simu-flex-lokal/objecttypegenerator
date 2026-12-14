"""Buildings from and results to CSV files – for runs without a database."""

from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from objecttypegenerator.application.input_schema import empty_surfaces

if TYPE_CHECKING:
    from objecttypegenerator.application.pipeline import GenerationResult

KEY_COLUMNS = {"objectid": str, "gemeindeschluessel": str}


class CsvBuildingSource:
    """``BuildingSource`` reading a buildings CSV and, optionally, a surfaces CSV in the input schema (see
    ``application.input_schema``)."""

    def __init__(self, path: Path, *, surfaces: Path | None = None) -> None:
        self._buildings = pd.read_csv(path, dtype=KEY_COLUMNS)
        self._surfaces = empty_surfaces() if surfaces is None else pd.read_csv(surfaces, dtype={"objectid": str})

    def municipalities(self) -> list[str]:
        """Gemeindeschlüssel of all Gemeinden in the buildings file."""
        return sorted(self._buildings["gemeindeschluessel"].dropna().unique())

    def load(self, ags: str) -> pd.DataFrame:
        """Buildings of ``ags``."""
        return self._buildings[self._buildings["gemeindeschluessel"] == ags].reset_index(drop=True)

    def load_surfaces(self, ags: str) -> pd.DataFrame:
        """Surfaces of the buildings of ``ags``."""
        return self._surfaces[self._surfaces["objectid"].isin(self.load(ags)["objectid"])].reset_index(drop=True)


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
