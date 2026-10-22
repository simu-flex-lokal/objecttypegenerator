"""Size distributions from the Marktstammdatenregister (PLANNING.md, sections 3, 4 and 8).

Reads the SQLite database written by the ``open-mastr`` bulk download (tables ``solar_extended``,
``storage_extended``, ``storage_units``) and keeps, as in PLANNING.md: building PV of households, in operation,
≤ 30 kW, commissioned until the end of the KfW 2025 survey. Storage units are linked to their PV unit via
``GemeinsamRegistrierteSolareinheitMastrNummer``; the ratio usable capacity / PV power is kept.

The column names and catalogue texts follow the open-mastr bulk tables; ``derive-mastr`` should be checked
against a fresh download (learning test ``tests/integration/test_mastr_derive.py``).
"""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from objecttypegenerator.adapters.quantile_files import (
    BALCONY_PV_KWP_FILE,
    BATTERY_RATIO_FILE,
    PV_KWP_FILE,
    write_quantiles,
)
from objecttypegenerator.domain.arrays import FloatArray

DEFAULT_DATABASE = Path.home() / ".open-MaStR" / "data" / "sqlite" / "open-mastr.db"
SURVEY_END = pd.Timestamp("2025-03-31")
MAX_HOUSEHOLD_PV_KW = 30.0

UNIT_ID, STORAGE_ID, LINKED_PV = "EinheitMastrNummer", "SpeMastrNummer", "GemeinsamRegistrierteSolareinheitMastrNummer"
STORAGE_UNIT_ID, USABLE_CAPACITY = "MastrNummer", "NutzbareSpeicherkapazitaet"
POWER, STATUS, COMMISSIONED = "Bruttoleistung", "EinheitBetriebsstatus", "Inbetriebnahmedatum"
SOLAR_KIND, USAGE = "ArtDerSolaranlage", "Nutzungsbereich"
IN_OPERATION, HOUSEHOLD = "In Betrieb", "Haushalt"
ROOFTOP_MARKERS = ("Hausdach", "Gebäude")  # "Bauliche Anlagen (Hausdach, Gebäude und Fassade)"
PLUG_IN_MARKERS = ("Steckerfertig", "Balkonkraftwerk")


@dataclass(frozen=True)
class MastrTables:
    solar: pd.DataFrame
    storage: pd.DataFrame
    storage_units: pd.DataFrame


def derive_mastr_distributions(database: Path, output_directory: Path) -> dict[str, int]:
    """Writes the three quantile files and returns the number of MaStR units behind each."""
    tables = read_mastr_tables(database)
    samples = {
        PV_KWP_FILE: rooftop_pv_kwp(tables.solar),
        BATTERY_RATIO_FILE: battery_kwh_per_kwp(tables),
        BALCONY_PV_KWP_FILE: balcony_pv_kwp(tables.solar),
    }
    for file_name, values in samples.items():
        write_quantiles(output_directory / file_name, values)
    return {file_name: len(values) for file_name, values in samples.items()}


def read_mastr_tables(database: Path) -> MastrTables:
    with sqlite3.connect(database) as connection:
        return MastrTables(
            pd.read_sql("SELECT * FROM solar_extended", connection),
            pd.read_sql("SELECT * FROM storage_extended", connection),
            pd.read_sql("SELECT * FROM storage_units", connection),
        )


def rooftop_pv_kwp(solar: pd.DataFrame) -> FloatArray:
    return _household_rooftop_pv(solar)[POWER].to_numpy(dtype=np.float64)


def balcony_pv_kwp(solar: pd.DataFrame) -> FloatArray:
    plug_in = _in_operation_before_survey_end(solar) & _contains_any(solar[SOLAR_KIND], PLUG_IN_MARKERS)
    return solar.loc[plug_in, POWER].to_numpy(dtype=np.float64)


def battery_kwh_per_kwp(tables: MastrTables) -> FloatArray:
    """Usable storage capacity per kWp of the linked household rooftop PV unit."""
    storage = tables.storage[_in_operation_before_survey_end(tables.storage)]
    capacity = storage.merge(tables.storage_units[[STORAGE_UNIT_ID, USABLE_CAPACITY]],
                             left_on=STORAGE_ID, right_on=STORAGE_UNIT_ID)
    pv = _household_rooftop_pv(tables.solar)[[UNIT_ID, POWER]].rename(columns={UNIT_ID: LINKED_PV, POWER: "pv_kw"})
    linked = capacity.merge(pv, on=LINKED_PV)
    ratio = pd.to_numeric(linked[USABLE_CAPACITY], errors="coerce") / linked["pv_kw"]
    return ratio[np.isfinite(ratio) & (ratio > 0)].to_numpy(dtype=np.float64)


def _household_rooftop_pv(solar: pd.DataFrame) -> pd.DataFrame:
    selected = (
        _in_operation_before_survey_end(solar)
        & _contains_any(solar[SOLAR_KIND], ROOFTOP_MARKERS)
        & (solar[USAGE] == HOUSEHOLD)
        & (pd.to_numeric(solar[POWER], errors="coerce") <= MAX_HOUSEHOLD_PV_KW)
    )
    return solar[selected].assign(**{POWER: pd.to_numeric(solar.loc[selected, POWER])})


def _in_operation_before_survey_end(units: pd.DataFrame) -> pd.Series:
    commissioned = pd.to_datetime(units[COMMISSIONED], errors="coerce")
    return (units[STATUS] == IN_OPERATION) & (commissioned <= SURVEY_END)


def _contains_any(texts: pd.Series, markers: tuple[str, ...]) -> pd.Series:
    return texts.fillna("").str.contains("|".join(markers), regex=True)
