"""Size distributions from the Marktstammdatenregister (PLANNING.md, sections 3, 4 and 8).

Reads the SQLite database written by the ``open-mastr`` bulk download (tables ``solar_extended``,
``storage_extended``, ``storage_units``) and keeps, as in PLANNING.md: building PV of households, in operation,
≤ 30 kW, commissioned until the end of the KfW 2025 survey. Storage units are linked to their PV unit via
``GemeinsamRegistrierteSolareinheitMastrNummer``; the ratio usable capacity / PV power is kept.

The column names and catalogue texts follow the open-mastr bulk tables; ``derive_mastr_distributions`` should be checked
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
    COUNTS_FILE,
    PV_KWP_FILE,
    write_counts,
    write_quantiles,
)
from objecttypegenerator.application.technology_sizing import BATTERY, PV
from objecttypegenerator.domain.arrays import FloatArray

DEFAULT_DATABASE = Path.home() / ".open-MaStR" / "data" / "sqlite" / "open-mastr.db"
SURVEY_END = pd.Timestamp("2025-03-31")
MAX_HOUSEHOLD_PV_KW = 30.0
RATIO_UPPER_QUANTILE = 0.999

UNIT_ID, STORAGE_ID, LINKED_PV = "EinheitMastrNummer", "SpeMastrNummer", "GemeinsamRegistrierteSolareinheitMastrNummer"
STORAGE_UNIT_ID, USABLE_CAPACITY = "MastrNummer", "NutzbareSpeicherkapazitaet"
MUNICIPALITY = "Gemeindeschluessel"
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


def derive_mastr_distributions(
    database: Path, output_directory: Path, ags: str | None = None, *, cutoff: pd.Timestamp = SURVEY_END
) -> dict[str, int]:
    """Writes the quantile files of Germany, or of one Gemeinde into ``<output_directory>/<ags>``, and returns the
    number of MaStR units behind each. A kind of unit the Gemeinde does not have gets no file.

    A Gemeinde also gets the counts of its PV units and batteries, which then fix how many are distributed. Batteries
    are counted whether or not they are linked to a PV unit; the ratio below only knows the linked ones.
    """
    tables = read_mastr_tables(database, ags)
    directory = output_directory / ags if ags else output_directory
    samples = {
        PV_KWP_FILE: rooftop_pv_kwp(tables.solar, cutoff),
        BATTERY_RATIO_FILE: without_extreme_ratios(battery_kwh_per_kwp(tables, cutoff)),
        BALCONY_PV_KWP_FILE: balcony_pv_kwp(tables.solar, cutoff),
    }
    for file_name, values in samples.items():
        if len(values):
            write_quantiles(directory / file_name, values)
    if ags:
        write_counts(directory / COUNTS_FILE, {PV: len(samples[PV_KWP_FILE]),
                                               BATTERY: int(_in_operation_until(tables.storage, cutoff).sum())})
    return {file_name: len(values) for file_name, values in samples.items()}


def read_mastr_tables(database: Path, ags: str | None = None) -> MastrTables:
    """Only the columns in use: the full export (millions of rows, about 75 columns) does not fit into memory."""
    units, parameters = (f"WHERE {MUNICIPALITY} = ?", (ags,)) if ags else ("", ())
    # storage_units has no Gemeinde of its own
    storage_units = f"WHERE {STORAGE_UNIT_ID} IN (SELECT {STORAGE_ID} FROM storage_extended {units})" if ags else ""
    with sqlite3.connect(database) as connection:
        return MastrTables(
            pd.read_sql(f"SELECT {UNIT_ID}, {POWER}, {STATUS}, {COMMISSIONED}, {SOLAR_KIND}, {USAGE} "
                        f"FROM solar_extended {units}", connection, params=parameters),
            pd.read_sql(f"SELECT {STORAGE_ID}, {LINKED_PV}, {STATUS}, {COMMISSIONED} FROM storage_extended {units}",
                        connection, params=parameters),
            pd.read_sql(f"SELECT {STORAGE_UNIT_ID}, {USABLE_CAPACITY} FROM storage_units {storage_units}",
                        connection, params=parameters),
        )


def rooftop_pv_kwp(solar: pd.DataFrame, cutoff: pd.Timestamp = SURVEY_END) -> FloatArray:
    return _household_rooftop_pv(solar, cutoff)[POWER].to_numpy(dtype=np.float64)


def balcony_pv_kwp(solar: pd.DataFrame, cutoff: pd.Timestamp = SURVEY_END) -> FloatArray:
    plug_in = _in_operation_until(solar, cutoff) & _contains_any(solar[SOLAR_KIND], PLUG_IN_MARKERS)
    return solar.loc[plug_in, POWER].to_numpy(dtype=np.float64)


def battery_kwh_per_kwp(tables: MastrTables, cutoff: pd.Timestamp = SURVEY_END) -> FloatArray:
    """Usable storage capacity per kWp of the linked household rooftop PV unit."""
    storage = tables.storage[_in_operation_until(tables.storage, cutoff)]
    capacity = storage.merge(tables.storage_units[[STORAGE_UNIT_ID, USABLE_CAPACITY]],
                             left_on=STORAGE_ID, right_on=STORAGE_UNIT_ID)
    pv = _household_rooftop_pv(tables.solar, cutoff)[[UNIT_ID, POWER]]
    pv = pv.rename(columns={UNIT_ID: LINKED_PV, POWER: "pv_kw"})
    linked = capacity.merge(pv, on=LINKED_PV)
    ratio = pd.to_numeric(linked[USABLE_CAPACITY], errors="coerce") / linked["pv_kw"]
    return ratio[np.isfinite(ratio) & (ratio > 0)].to_numpy(dtype=np.float64)


def without_extreme_ratios(ratios: FloatArray) -> FloatArray:
    """Drops the top of the ratios, which holds registration errors (up to 18,000 kWh/kWp). Sampling interpolates
    between the quantiles, so a single such value would otherwise spoil the whole top interval."""
    return ratios[ratios <= np.quantile(ratios, RATIO_UPPER_QUANTILE)] if len(ratios) else ratios


def _household_rooftop_pv(solar: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    selected = (
        _in_operation_until(solar, cutoff)
        & _contains_any(solar[SOLAR_KIND], ROOFTOP_MARKERS)
        & (solar[USAGE] == HOUSEHOLD)
        & (pd.to_numeric(solar[POWER], errors="coerce") <= MAX_HOUSEHOLD_PV_KW)
    )
    return solar[selected].assign(**{POWER: pd.to_numeric(solar.loc[selected, POWER])})


def _in_operation_until(units: pd.DataFrame, cutoff: pd.Timestamp) -> pd.Series:
    commissioned = pd.to_datetime(units[COMMISSIONED], errors="coerce")
    return (units[STATUS] == IN_OPERATION) & (commissioned <= cutoff)


def _contains_any(texts: pd.Series, markers: tuple[str, ...]) -> pd.Series:
    return texts.fillna("").str.contains("|".join(markers), regex=True)
