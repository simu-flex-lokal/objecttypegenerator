"""Output tables per building and per household (German column names as in PLANNING.md, table T.1) and the building
description per building and per envelope surface (English column names with units, D17)."""

import numpy as np
import pandas as pd

from objecttypegenerator.application.outcome import MunicipalityOutcome
from objecttypegenerator.domain.arrays import IntArray
from objecttypegenerator.domain.categories import HouseType, MunicipalityType
from objecttypegenerator.domain.object_types import object_type_labels
from objecttypegenerator.domain.tabula import Element
from objecttypegenerator.domain.technologies import UnitLevel

PRESENCE_COLUMNS = {
    "pv": "pv_vorhanden",
    "battery": "batterie_vorhanden",
    "heat_pump": "waermepumpe_vorhanden",
    "thermal_storage": "waermespeicher_vorhanden",
    "electric_vehicle": "eauto_vorhanden",
    "balcony_pv": "balkonkraftwerk_vorhanden",
    "hems": "hems_vorhanden",
}
SIZE_COLUMNS = {
    "pv": "pv_leistung_kwp",
    "battery": "batterie_kapazitaet_kwh",
    "heat_pump": "waermepumpe_leistung_kw",
    "thermal_storage": "waermespeicher_volumen_l",
    "balcony_pv": "balkonkraftwerk_leistung_kwp",
}
#: The technical parameters that follow from a size, per technology (``technology_parameters``).
PARAMETER_COLUMNS = {
    "battery": {"power_kw": "batterie_leistung_kw"},
    "heat_pump": {"backup_heater_kw": "heizstab_leistung_kw"},
    "thermal_storage": {
        "capacity_kwh": "waermespeicher_kapazitaet_kwh",
        "standby_loss_kw": "waermespeicher_bereitschaftsverlust_kw",
        "efficiency_ratio": "waermespeicher_wirkungsgrad",
    },
    "balcony_pv": {"tilt_deg": "balkonkraftwerk_neigung_grad", "azimuth_deg": "balkonkraftwerk_azimut_grad"},
}
HOUSE_TYPE_LABELS = {HouseType.EFH_ZFH: "EFH/ZFH", HouseType.MFH: "MFH"}
MUNICIPALITY_TYPE_LABELS = {
    MunicipalityType.RURAL: "Landgemeinde",
    MunicipalityType.SMALL_TOWN: "Kleinstadt",
    MunicipalityType.MEDIUM_TOWN: "Mittelstadt",
    MunicipalityType.LARGE_CITY: "Großstadt",
}


ELEMENT_NAMES = {element: element.name.lower() for element in Element}


def building_table(outcome: MunicipalityOutcome) -> pd.DataFrame:
    """One row per building: occupancy and the building-level technologies."""
    buildings, population = outcome.buildings, outcome.population
    columns = {
        "building_objectid": list(buildings.objectid),
        "gemeindeschluessel": buildings.ags,
        "haustyp": [HOUSE_TYPE_LABELS[HouseType(house)] for house in outcome.house_types],
        "gemeindetyp": MUNICIPALITY_TYPE_LABELS[outcome.municipality_type],
        "baujahr": outcome.construction_years,
        "personen": population.occupancy.occupants,
        "haushalte": population.occupancy.households,
        "haushalte_neu_geschaetzt": population.occupancy.reestimated,
        "eigentuemeranteil": population.owner_share,
    }
    return pd.DataFrame(columns | _technology_columns(outcome, UnitLevel.BUILDING))


def household_table(outcome: MunicipalityOutcome) -> pd.DataFrame:
    """One row per household: persons, tenure, household-level technologies and object type."""
    households = outcome.population.households
    columns = {
        "building_objectid": np.array(outcome.buildings.objectid, dtype=object)[households.building_index],
        "gemeindeschluessel": outcome.buildings.ags,
        "haushalt_nr": _number_within_building(households.building_index),
        "personen": households.persons,
        "eigentum": outcome.population.is_owner,
    }
    technologies = _technology_columns(outcome, UnitLevel.HOUSEHOLD)
    return pd.DataFrame(columns | technologies | {"objekttyp": _object_types(outcome)})


def building_physics_table(outcome: MunicipalityOutcome) -> pd.DataFrame:
    """One row per building: TABULA archetype and the physics of the building description."""
    description = outcome.description
    return pd.DataFrame({
        "objectid": list(outcome.buildings.objectid),
        "tabula_archetype": list(description.archetype),
        "heated_area_m2": description.heated_area_m2,
        "g_value": description.g_value,
        "thermal_mass_class": description.thermal_mass_class,
        "transmission_w_per_k": description.transmission_w_per_k,
        "ventilation_w_per_k": description.ventilation_w_per_k,
        "design_outdoor_temperature_c": description.design_outdoor_temperature_c,
        "design_heat_load_kw": description.design_heat_load_kw,
        "supply_temperature_c": description.supply_temperature_c,
        "hot_water_kwh_per_day": description.hot_water.daily_kwh,
    })


def building_surfaces_table(outcome: MunicipalityOutcome) -> pd.DataFrame:
    """One row per envelope surface, windows included, with PV on the roofs; a building that is not enclosed (see
    ``BuildingDescription``) lists the surfaces it has."""
    envelope = outcome.description.envelope
    surfaces = envelope.surfaces
    table = pd.DataFrame({
        "objectid": np.asarray(outcome.buildings.objectid, dtype=object)[surfaces.building_index],
        "element": np.array([ELEMENT_NAMES[Element(element)] for element in surfaces.element], dtype=object),
        "azimuth_deg": surfaces.azimuth_deg,
        "tilt_deg": surfaces.tilt_deg,
        "area_m2": surfaces.area_m2,
        "u_value_w_per_m2k": envelope.u_value_w_per_m2k,
        "tabula_variant": envelope.variant,
        "pv_kwp": outcome.roof_pv_kwp,
    })
    return table.sort_values("objectid", kind="stable", ignore_index=True)


def _technology_columns(outcome: MunicipalityOutcome, level: UnitLevel) -> dict[str, np.ndarray]:
    columns: dict[str, np.ndarray] = {}
    for name, draw in outcome.draws.items():
        if draw.level is level:
            columns[PRESENCE_COLUMNS.get(name, f"{name}_vorhanden")] = draw.present
            if name in outcome.sizes:
                columns[SIZE_COLUMNS.get(name, f"{name}_groesse")] = outcome.sizes[name]
            for parameter, values in outcome.parameters.get(name, {}).items():
                columns[PARAMETER_COLUMNS[name][parameter]] = values
    return columns


def _object_types(outcome: MunicipalityOutcome) -> list[str]:
    index = outcome.population.households.building_index
    present = {name: draw.for_households(index).present for name, draw in outcome.draws.items()}
    return object_type_labels(present, households=len(index))


def _number_within_building(building_index: IntArray) -> IntArray:
    """1, 2, … per building; households of a building are consecutive."""
    first_of_building = np.searchsorted(building_index, building_index, side="left")
    return np.arange(len(building_index)) - first_of_building + 1
