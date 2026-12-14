"""The building description of one Gemeinde (D17): each building's TABULA archetype, the refurbishment state of its
envelope elements, its envelope on the LOD2 surfaces and the terms of its design heat load."""

from dataclasses import dataclass

import numpy as np

from objecttypegenerator.application.input_schema import BuildingInputs
from objecttypegenerator.application.population import Population
from objecttypegenerator.application.reference_data import ReferenceData
from objecttypegenerator.application.settings import BuildingSettings
from objecttypegenerator.domain.arrays import BoolArray, FloatArray, IntArray
from objecttypegenerator.domain.categories import construction_period_of
from objecttypegenerator.domain.envelope import Envelope, envelope, is_enclosed
from objecttypegenerator.domain.heat_load import design_heat_load_kw, heated_areas_m2
from objecttypegenerator.domain.hot_water import HotWaterDemand, hot_water_demand
from objecttypegenerator.domain.refurbishment import draw_variants
from objecttypegenerator.domain.tabula import Element, Variant


@dataclass(frozen=True)
class Stock:
    """The residential buildings of one Gemeinde with their households and drawn construction years."""

    buildings: BuildingInputs
    population: Population
    construction_years: IntArray


@dataclass(frozen=True)
class BuildingDescription:
    """Per building: TABULA archetype code, the drawn variant of each element (``Variant`` values, one column per
    ``Element``), the envelope, and the physics a building tool and the sizing need. Transmission heat loss and
    design heat load are NaN where a building is not enclosed by LOD2 surfaces."""

    archetype: tuple[str, ...]
    variants: IntArray
    envelope: Envelope
    is_enclosed: BoolArray
    heated_area_m2: FloatArray
    g_value: FloatArray
    thermal_mass_class: str
    transmission_w_per_k: FloatArray
    ventilation_w_per_k: FloatArray
    design_outdoor_temperature_c: FloatArray
    design_heat_load_kw: FloatArray
    supply_temperature_c: FloatArray
    hot_water: HotWaterDemand


@dataclass(frozen=True)
class _HeatLoad:
    heated_area_m2: FloatArray
    ventilation_w_per_k: FloatArray
    design_outdoor_temperature_c: FloatArray
    temperature_difference_k: FloatArray


def describe_buildings(
    stock: Stock, reference: ReferenceData, settings: BuildingSettings, *, rng: np.random.Generator
) -> BuildingDescription:
    """Assigns archetypes, draws the refurbishment state and derives envelope and heat load of every building."""
    buildings, years, tabula = stock.buildings, stock.construction_years, reference.tabula
    archetype_rows = tabula.archetype_rows(buildings.building_type, years)
    variants = draw_variants(construction_period_of(years), settings.refurbishment, rng=rng)
    element_rows = tabula.rows_of(archetype_rows[:, None], variants)
    building_envelope = envelope(buildings.surfaces, element_rows, tabula)
    enclosed = is_enclosed(buildings.surfaces, len(buildings))
    transmission = building_envelope.transmission_w_per_k(enclosed)
    tight_windows = variants[:, Element.WINDOW] >= Variant.USUAL_REFURBISHMENT
    heat_load = _heat_load(stock, reference, settings, has_tight_windows=tight_windows)
    households = stock.population.households
    return BuildingDescription(
        archetype=tuple(tabula.archetype[row] for row in archetype_rows),
        variants=variants,
        envelope=building_envelope,
        is_enclosed=enclosed,
        heated_area_m2=heat_load.heated_area_m2,
        g_value=tabula.g_value[element_rows[:, Element.WINDOW]],
        thermal_mass_class=settings.thermal_mass_class,
        transmission_w_per_k=transmission,
        ventilation_w_per_k=heat_load.ventilation_w_per_k,
        design_outdoor_temperature_c=heat_load.design_outdoor_temperature_c,
        design_heat_load_kw=design_heat_load_kw(transmission, heat_load.ventilation_w_per_k,
                                                heat_load.temperature_difference_k),
        supply_temperature_c=settings.supply_temperature.supply_temperatures_c(
            years, stock.population.occupancy.households),
        hot_water=hot_water_demand(households.persons, households.building_index, len(buildings)),
    )


def _heat_load(
    stock: Stock, reference: ReferenceData, settings: BuildingSettings, *, has_tight_windows: BoolArray
) -> _HeatLoad:
    """Heated area (households × mean dwelling area of the Zensus cell), H_V and the design temperatures."""
    buildings = stock.buildings
    area = heated_areas_m2(stock.population.occupancy.households, buildings.mean_dwelling_area_m2)
    outdoor = reference.design_temperatures.of_buildings(buildings.postcode, buildings.latitude, buildings.longitude)
    return _HeatLoad(
        heated_area_m2=area,
        ventilation_w_per_k=settings.ventilation.heat_loss_w_per_k(area, stock.construction_years, has_tight_windows),
        design_outdoor_temperature_c=outdoor,
        temperature_difference_k=settings.indoor_temperature_c - outdoor,
    )
