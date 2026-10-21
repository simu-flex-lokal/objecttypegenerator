"""Intermediate result of one Gemeinde: everything distributed and sized, before it becomes tables."""

from dataclasses import dataclass, field
from typing import Mapping

from objekttypegenerator.application.input_schema import BuildingInputs
from objekttypegenerator.application.population import Population
from objekttypegenerator.domain.arrays import FloatArray, IntArray
from objekttypegenerator.domain.categories import MunicipalityType
from objekttypegenerator.domain.draws import Draw


@dataclass(frozen=True)
class MunicipalityOutcome:
    buildings: BuildingInputs
    population: Population
    house_types: IntArray
    municipality_type: MunicipalityType
    construction_years: IntArray
    draws: Mapping[str, Draw]
    sizes: Mapping[str, FloatArray] = field(default_factory=dict)
