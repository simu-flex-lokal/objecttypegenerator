"""Interfaces to the outside world; implemented by the adapters and injected by the composition root."""

from typing import TYPE_CHECKING, Protocol

import pandas as pd

if TYPE_CHECKING:
    from objekttypegenerator.application.pipeline import GenerationResult


class BuildingSource(Protocol):
    def municipalities(self) -> list[str]:
        """Gemeindeschlüssel of all Gemeinden with residential buildings."""
        ...

    def load(self, ags: str) -> pd.DataFrame:
        """Residential buildings of one Gemeinde in the input schema (see ``input_schema``)."""
        ...


class ResultSink(Protocol):
    def write(self, result: "GenerationResult", ags: str) -> None:
        """Replaces all stored results of the Gemeinde ``ags`` by ``result``."""
        ...
