"""Output tables per building and per household (German column names as in PLANNING.md, table T.1)."""

import numpy as np
import pandas as pd

from objekttypegenerator.application.outcome import MunicipalityOutcome
from objekttypegenerator.domain.arrays import IntArray
from objekttypegenerator.domain.categories import HouseType, MunicipalityType
from objekttypegenerator.domain.object_types import object_type_labels
from objekttypegenerator.domain.technologies import UnitLevel

PRESENCE_COLUMNS = {
    "pv": "pv_vorhanden",
    "battery": "batterie_vorhanden",
    "heat_pump": "waermepumpe_vorhanden",
    "thermal_storage": "waermespeicher_vorhanden",
    "electric_vehicle": "eauto_vorhanden",
    "balcony_pv": "balkonkraftwerk_vorhanden",
}
SIZE_COLUMNS = {
    "pv": "pv_leistung_kwp",
    "battery": "batterie_kapazitaet_kwh",
    "heat_pump": "waermepumpe_leistung_kw",
    "thermal_storage": "waermespeicher_volumen_l",
    "balcony_pv": "balkonkraftwerk_leistung_kwp",
}
HOUSE_TYPE_LABELS = {HouseType.EFH_ZFH: "EFH/ZFH", HouseType.MFH: "MFH"}
MUNICIPALITY_TYPE_LABELS = {
    MunicipalityType.RURAL: "Landgemeinde",
    MunicipalityType.SMALL_TOWN: "Kleinstadt",
    MunicipalityType.MEDIUM_TOWN: "Mittelstadt",
    MunicipalityType.LARGE_CITY: "Großstadt",
}


def building_table(outcome: MunicipalityOutcome) -> pd.DataFrame:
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


def _technology_columns(outcome: MunicipalityOutcome, level: UnitLevel) -> dict[str, np.ndarray]:
    columns: dict[str, np.ndarray] = {}
    for name, draw in outcome.draws.items():
        if draw.level is level:
            columns[PRESENCE_COLUMNS.get(name, f"{name}_vorhanden")] = draw.present
            if name in outcome.sizes:
                columns[SIZE_COLUMNS.get(name, f"{name}_groesse")] = outcome.sizes[name]
    return columns


def _object_types(outcome: MunicipalityOutcome) -> list[str]:
    index = outcome.population.households.building_index
    present = {name: draw.for_households(index).present for name, draw in outcome.draws.items()}
    return object_type_labels(present, households=len(index))


def _number_within_building(building_index: IntArray) -> IntArray:
    """1, 2, … per building; households of a building are consecutive."""
    first_of_building = np.searchsorted(building_index, building_index, side="left")
    return np.arange(len(building_index)) - first_of_building + 1
