"""Intermediate result of one Gemeinde: everything distributed and sized, before it becomes tables."""

from dataclasses import dataclass, field
from typing import Mapping

import numpy as np

from objecttypegenerator.application.building_description import BuildingDescription
from objecttypegenerator.application.input_schema import BuildingInputs
from objecttypegenerator.application.population import Population
from objecttypegenerator.domain.arrays import FloatArray, IntArray
from objecttypegenerator.domain.categories import MunicipalityType
from objecttypegenerator.domain.draws import Draw


@dataclass(frozen=True)
class MunicipalityOutcome:
    """Buildings, households, building description, drawn technologies, their sizes and the technical parameters that
    follow from them (per technology, by parameter); ``roof_pv_kwp`` holds the PV per surface of the description's
    envelope."""

    buildings: BuildingInputs
    population: Population
    house_types: IntArray
    municipality_type: MunicipalityType
    construction_years: IntArray
    draws: Mapping[str, Draw]
    description: BuildingDescription
    sizes: Mapping[str, FloatArray] = field(default_factory=dict)
    roof_pv_kwp: FloatArray = field(default_factory=lambda: np.zeros(0))
    parameters: Mapping[str, Mapping[str, FloatArray]] = field(default_factory=dict)
