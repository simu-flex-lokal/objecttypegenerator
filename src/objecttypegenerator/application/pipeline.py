"""The generation run: households, tenure and technologies (Objekttypen) for residential buildings.

Library entry point (``objecttypegenerator.api`` wraps it with the file adapters)::

    reference = prepare_reference_data(ReferenceInputs(census, technologies, construction_period_shares,
                                                       design_temperatures, tabula), settings=settings)
    result = run_generation(buildings_frame, reference, settings, surfaces=surfaces_frame)

Both frames follow the schema in ``input_schema`` and may come from any source; nothing here reads from or writes
to a database.
"""

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from objecttypegenerator.application.building_description import Stock, describe_buildings
from objecttypegenerator.application.input_schema import BuildingInputs, ParsedInput, parse_buildings
from objecttypegenerator.application.outcome import MunicipalityOutcome
from objecttypegenerator.application.population import Population, populate
from objecttypegenerator.application.random_streams import RandomStreams
from objecttypegenerator.application.reference_data import ReferenceData
from objecttypegenerator.application.result_tables import (
    building_physics_table,
    building_surfaces_table,
    building_table,
    household_table,
)
from objecttypegenerator.application.settings import RunSettings
from objecttypegenerator.application.technology_sizing import (
    HEAT_PUMP,
    PV,
    roof_pv_kwp,
    size_technologies,
    technology_parameters,
    without_suitable_roof,
)
from objecttypegenerator.domain.arrays import IntArray
from objecttypegenerator.domain.categories import (
    Axis,
    MunicipalityType,
    Tenure,
    construction_period_of,
    house_type_of,
)
from objecttypegenerator.domain.construction_years import sample_construction_years
from objecttypegenerator.domain.draws import UnitAttributes, Units, distribute_technologies, one_hot
from objecttypegenerator.domain.weights import DWELLING_CLASS_HOUSE_TYPES


@dataclass(frozen=True)
class Diagnostics:
    """Counts of a run that a caller should see."""

    buildings: int
    households: int
    skipped_non_residential: int
    skipped_uninhabited: int  # residential buildings without occupants
    reestimated_households: int
    house_type_conflicts: int  # SFH/TH with ≥ 3 households or MFH/AB with ≤ 2 households
    unsized_heat_pumps: int  # heat pumps in buildings not enclosed by LOD2 surfaces
    unplaced_units: int = 0  # units of a fixed technology count without an eligible building
    unenclosed_buildings: int = 0  # buildings without wall, roof or floor surfaces: no transmission heat loss
    unplaced_pv_systems: int = 0  # rooftop PV systems on buildings without roof surfaces


@dataclass(frozen=True)
class GenerationResult:
    """Tables per building and per household (German columns), the building description (``building_physics``,
    ``building_surfaces``, English columns with units) and the diagnostics."""

    buildings: pd.DataFrame
    households: pd.DataFrame
    building_physics: pd.DataFrame
    building_surfaces: pd.DataFrame
    diagnostics: Diagnostics


def run_generation(
    buildings: pd.DataFrame,
    reference: ReferenceData,
    settings: RunSettings,
    *,
    surfaces: pd.DataFrame | None = None,
) -> GenerationResult:
    """Generates the Objekttypen and building description of every Gemeinde contained in ``buildings``."""
    parsed = parse_buildings(buildings, surfaces)
    outcomes = [generate_municipality(inputs, reference, settings) for inputs in parsed.by_municipality.values()]
    return _result(outcomes, parsed, settings)


def generate_municipality(
    buildings: BuildingInputs, reference: ReferenceData, settings: RunSettings
) -> MunicipalityOutcome:
    """Households, building description, technologies and their sizes of one Gemeinde."""
    streams = RandomStreams(settings.seed, buildings.ags)
    outcome = _distributed(_stock(buildings, reference, settings, streams=streams), reference, settings,
                           streams=streams)
    with_sizes = replace(outcome, sizes=size_technologies(outcome, settings.sizing, rng_for=streams.for_step))
    return replace(with_sizes, roof_pv_kwp=roof_pv_kwp(with_sizes, settings.sizing),
                   parameters=technology_parameters(with_sizes, settings.sizing))


def _stock(
    buildings: BuildingInputs, reference: ReferenceData, settings: RunSettings, *, streams: RandomStreams
) -> Stock:
    population = populate(buildings, reference, settings.households, rng_for=streams.for_step)
    years = sample_construction_years(buildings.construction_year, bounds=settings.construction_years,
                                      rng=streams.for_step("construction_year"))
    return Stock(buildings, population, years)


def _distributed(
    stock: Stock, reference: ReferenceData, settings: RunSettings, *, streams: RandomStreams
) -> MunicipalityOutcome:
    buildings, population, years = stock.buildings, stock.population, stock.construction_years
    description = describe_buildings(stock, reference, settings.building, rng=streams.for_step("refurbishment"))
    house_types = house_type_of(buildings.building_type)
    municipality_type = MunicipalityType(int(reference.municipality_types.lookup([buildings.ags])[0]))
    units = _units(population, house_types=house_types, municipality_type=municipality_type,
                   periods=construction_period_of(years))
    draws = distribute_technologies(reference.technologies, reference.rates, units,
                                    rng_for=lambda name: streams.for_step(f"draw:{name}"),
                                    counts=settings.technology_counts.get(buildings.ags),
                                    allowed={PV: ~without_suitable_roof(buildings)})
    return MunicipalityOutcome(buildings, population, house_types, municipality_type, years, draws, description)


def _units(
    population: Population, *, house_types: IntArray, municipality_type: MunicipalityType, periods: IntArray
) -> Units:
    """Categories per building (tenure mixed with the owner share q) and per household (own tenure)."""
    n, index = len(house_types), population.households.building_index
    buildings = UnitAttributes({
        Axis.HOUSE_TYPE: one_hot(house_types, Axis.HOUSE_TYPE.size),
        Axis.TENURE: np.column_stack([population.owner_share, 1 - population.owner_share]),
        Axis.MUNICIPALITY_TYPE: one_hot(np.full(n, municipality_type), Axis.MUNICIPALITY_TYPE.size),
        Axis.CONSTRUCTION_PERIOD: one_hot(periods, Axis.CONSTRUCTION_PERIOD.size),
    })
    tenure = np.where(population.is_owner, Tenure.OWNER, Tenure.TENANT)
    households = UnitAttributes({axis: shares[index] for axis, shares in buildings.shares.items()}
                                | {Axis.TENURE: one_hot(tenure, Axis.TENURE.size)})
    return Units(buildings, households, index)


def _result(outcomes: list[MunicipalityOutcome], parsed: ParsedInput, settings: RunSettings) -> GenerationResult:
    return GenerationResult(
        _concatenated([building_table(outcome) for outcome in outcomes]),
        _concatenated([household_table(outcome) for outcome in outcomes]),
        _concatenated([building_physics_table(outcome) for outcome in outcomes]),
        _concatenated([building_surfaces_table(outcome) for outcome in outcomes]),
        _diagnostics(outcomes, parsed, settings),
    )


def _concatenated(tables: list[pd.DataFrame]) -> pd.DataFrame:
    return pd.concat(tables, ignore_index=True) if tables else pd.DataFrame()


def _diagnostics(outcomes: list[MunicipalityOutcome], parsed: ParsedInput, settings: RunSettings) -> Diagnostics:
    return Diagnostics(
        buildings=sum(len(outcome.buildings) for outcome in outcomes),
        households=sum(len(outcome.population.households.persons) for outcome in outcomes),
        skipped_non_residential=parsed.skipped_non_residential,
        skipped_uninhabited=parsed.skipped_uninhabited,
        reestimated_households=sum(int(outcome.population.occupancy.reestimated.sum()) for outcome in outcomes),
        house_type_conflicts=sum(_house_type_conflicts(outcome) for outcome in outcomes),
        unsized_heat_pumps=sum(_unsized_heat_pumps(outcome) for outcome in outcomes),
        unplaced_units=sum(_unplaced_units(outcome, settings) for outcome in outcomes),
        unenclosed_buildings=sum(int((~outcome.description.is_enclosed).sum()) for outcome in outcomes),
        unplaced_pv_systems=sum(_unplaced_pv_systems(outcome) for outcome in outcomes),
    )


def _house_type_conflicts(outcome: MunicipalityOutcome) -> int:
    by_dwellings = DWELLING_CLASS_HOUSE_TYPES[outcome.population.dwelling_class]
    return int(np.sum(by_dwellings != outcome.house_types))


def _unplaced_units(outcome: MunicipalityOutcome, settings: RunSettings) -> int:
    counts = settings.technology_counts.get(outcome.buildings.ags, {})
    return sum(max(0, count - int(outcome.draws[name].present.sum()))
               for name, count in counts.items() if name in outcome.draws)


def _unplaced_pv_systems(outcome: MunicipalityOutcome) -> int:
    if PV not in outcome.sizes:
        return 0
    surfaces = outcome.description.envelope.surfaces
    placed = np.bincount(surfaces.building_index, weights=outcome.roof_pv_kwp, minlength=len(outcome.buildings))
    return int((outcome.draws[PV].present & (placed == 0)).sum())


def _unsized_heat_pumps(outcome: MunicipalityOutcome) -> int:
    if HEAT_PUMP not in outcome.sizes:
        return 0
    return int(np.isnan(outcome.sizes[HEAT_PUMP][outcome.draws[HEAT_PUMP].present]).sum())
