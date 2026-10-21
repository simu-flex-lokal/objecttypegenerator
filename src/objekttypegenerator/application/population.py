"""Households, their sizes and tenure for the buildings of one Gemeinde (PLANNING.md, sections 1 and 2)."""

from dataclasses import dataclass
from typing import Callable

import numpy as np

from objekttypegenerator.application.input_schema import BuildingInputs
from objekttypegenerator.application.reference_data import ReferenceData
from objekttypegenerator.application.settings import HouseholdSettings
from objekttypegenerator.domain.arrays import BoolArray, FloatArray, IntArray
from objekttypegenerator.domain.categories import dwelling_class_of
from objekttypegenerator.domain.household_sizes import (
    Households,
    Occupancy,
    RawOccupancy,
    assign_household_sizes,
    normalize_occupancy,
)
from objekttypegenerator.domain.tenure import draw_tenure, owner_share


@dataclass(frozen=True)
class Population:
    occupancy: Occupancy
    households: Households
    is_owner: BoolArray
    owner_share: FloatArray
    dwelling_class: IntArray


def populate(
    buildings: BuildingInputs,
    reference: ReferenceData,
    settings: HouseholdSettings,
    *,
    rng_for: Callable[[str], np.random.Generator],
) -> Population:
    occupancy = _occupancy(buildings, reference, settings)
    dwelling_class = dwelling_class_of(occupancy.households)
    households = assign_household_sizes(occupancy, _size_shares(buildings, reference, dwelling_class),
                                        rng=rng_for("household_sizes"))
    owner_quotes = _owner_quotes(buildings, reference, dwelling_class)[households.building_index]
    is_owner = draw_tenure(owner_quotes, rng=rng_for("tenure"))
    share = owner_share(is_owner, households.building_index, len(buildings))
    return Population(occupancy, households, is_owner, share, dwelling_class)


def _occupancy(buildings: BuildingInputs, reference: ReferenceData, settings: HouseholdSettings) -> Occupancy:
    raw = RawOccupancy(buildings.occupants, buildings.households, buildings.mean_household_size_cell)
    municipality_mean = reference.mean_household_sizes.lookup([buildings.ags])[0]
    return normalize_occupancy(raw, np.full(len(buildings), municipality_mean),
                               max_mean_size=settings.max_mean_household_size)


def _size_shares(buildings: BuildingInputs, reference: ReferenceData, dwelling_class: IntArray) -> FloatArray:
    """Household-size shares per building, shape ``(n, 6)``."""
    return reference.size_shares.lookup([buildings.ags])[0][dwelling_class]


def _owner_quotes(buildings: BuildingInputs, reference: ReferenceData, dwelling_class: IntArray) -> FloatArray:
    return reference.owner_quotes.lookup([buildings.ags])[0][dwelling_class]
