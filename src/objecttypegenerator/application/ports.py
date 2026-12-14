"""Interfaces to the outside world; implemented by the adapters and wired by the calling program."""

from typing import TYPE_CHECKING, Protocol

import pandas as pd

if TYPE_CHECKING:
    from objecttypegenerator.application.pipeline import GenerationResult


class BuildingSource(Protocol):
    def municipalities(self) -> list[str]:
        """Gemeindeschlüssel of all Gemeinden with residential buildings."""
        ...

    def load(self, ags: str) -> pd.DataFrame:
        """Residential buildings of one Gemeinde in the input schema (see ``input_schema``)."""
        ...

    def load_surfaces(self, ags: str) -> pd.DataFrame:
        """LOD2 surfaces of the buildings of one Gemeinde in the surface schema (see ``input_schema``)."""
        ...


class ResultSink(Protocol):
    def write(self, result: "GenerationResult", ags: str) -> None:
        """Replaces all stored results of the Gemeinde ``ags`` by ``result``."""
        ...
