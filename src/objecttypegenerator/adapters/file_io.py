"""Buildings from and results to CSV files – for runs without a database."""

from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from objecttypegenerator.application.pipeline import GenerationResult

KEY_COLUMNS = {"objectid": str, "gemeindeschluessel": str}


class CsvBuildingSource:
    """``BuildingSource`` reading one CSV file in the input schema (see ``application.input_schema``)."""

    def __init__(self, path: Path) -> None:
        self._buildings = pd.read_csv(path, dtype=KEY_COLUMNS)

    def municipalities(self) -> list[str]:
        return sorted(self._buildings["gemeindeschluessel"].dropna().unique())

    def load(self, ags: str) -> pd.DataFrame:
        return self._buildings[self._buildings["gemeindeschluessel"] == ags].reset_index(drop=True)


class CsvResultSink:
    """``ResultSink`` writing ``buildings_<AGS>.csv`` and ``households_<AGS>.csv`` into a directory."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def write(self, result: "GenerationResult", ags: str) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        result.buildings.to_csv(self._directory / f"buildings_{ags}.csv", index=False)
        result.households.to_csv(self._directory / f"households_{ags}.csv", index=False)
