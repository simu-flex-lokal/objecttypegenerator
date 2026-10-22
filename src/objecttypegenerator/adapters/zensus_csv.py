"""Reads the Zensus 2022 CSV exports (Zensus-Datenbank, "wide" layout) into domain tables.

Layout of every file: UTF-8 with BOM, ``;`` separated, 3 title lines, 3 header rows (area label, measure,
unit), data rows starting with the reference date, then one or more category columns and ``value;flag``
pairs per area, and a 3-line footer. Decimal comma. Gemeinde areas are labelled ``"<12-digit ARS> <Name>"``.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from objecttypegenerator.domain.census import (
    BuildingFormCounts,
    CensusFlag,
    CensusTables,
    HouseholdSizeCounts,
    OwnershipQuotes,
)
from objecttypegenerator.domain.errors import ObjectTypeGeneratorError
from objecttypegenerator.domain.municipality_tables import MunicipalityIndex

TITLE_LINES = 3
HEADER_ROWS = 3
DATE_PATTERN = r"\d{2}\.\d{2}\.\d{4}"
NO_VALUE, UNKNOWN_VALUE, LIMITED_FLAG = "-", ".", "()"

HOUSEHOLD_SIZE_LABELS = ("1 Person", "2 Personen", "3 Personen", "4 Personen", "5 Personen", "6 und mehr Personen")
DWELLING_CLASS_LABELS = ("1 Wohnung", "2 Wohnungen", "3 - 6 Wohnungen", "7 - 12 Wohnungen", "13 und mehr Wohnungen")
OWNERSHIP_BUILDING_TYPE_LABELS = (
    "Freistehendes Einfamilienhaus",
    "Einfamilienhaus: Doppelhaushälfte",
    "Einfamilienhaus: Reihenhaus",
    "Freistehendes Zweifamilienhaus",
    "Zweifamilienhaus: Doppelhaushälfte",
    "Zweifamilienhaus: Reihenhaus",
    "Mehrfamilienhaus: 3 - 6 Wohnungen",
    "Mehrfamilienhaus: 7 - 12 Wohnungen",
    "Mehrfamilienhaus: 13 und mehr Wohnungen",
)
BUILDING_FORM_LABELS = (
    "Freistehendes Ein- oder Mehrfamilienhaus",
    "Doppelhaushälfte (Ein- oder Mehrfamilienhaus)",
    "Gereihtes Ein- oder Mehrfamilienhaus",
)
DEFAULT_FILE_NAMES = {
    "household_sizes": ("5000H-2002_de_Gemeinden.csv", "5000H-2002_de.csv"),
    "ownership": ("4000W-0016_de_Gemeinden.csv", "4000W-0016_de.csv"),
    "building_forms": ("3000G-1009_de_Gemeinden.csv", "3000G-1009_de.csv"),
}


class CensusFormatError(ObjectTypeGeneratorError):
    """A Zensus file does not have the expected layout or categories."""


@dataclass(frozen=True)
class WideTable:
    """Raw cells of a Zensus export: one row per category combination, one column per area."""

    areas: tuple[str, ...]
    categories: pd.DataFrame
    values: np.ndarray
    flags: np.ndarray

    def rows_of(self, *labels: str) -> int:
        """Position of the data row with the given category labels."""
        match = np.ones(len(self.categories), dtype=bool)
        for column, label in zip(self.categories.columns, labels, strict=True):
            match &= (self.categories[column] == label).to_numpy()
        if match.sum() != 1:
            raise CensusFormatError(f"Expected exactly one row for categories {labels}")
        return int(np.flatnonzero(match)[0])


def load_census_tables(directory: Path) -> CensusTables:
    """Loads the three Zensus tables from ``directory`` using their export file names."""
    sizes, ownership, forms = (
        [directory / name for name in DEFAULT_FILE_NAMES[key]]
        for key in ("household_sizes", "ownership", "building_forms")
    )
    return CensusTables(
        load_household_size_counts(*sizes),
        load_ownership_quotes(*ownership),
        load_building_form_counts(*forms),
    )


def load_household_size_counts(municipalities_path: Path, national_path: Path) -> HouseholdSizeCounts:
    """5000H-2002 (households by size × dwellings in building)."""
    local = read_wide_table(municipalities_path, key_columns=2, columns_per_area=2)
    national = read_wide_table(national_path, key_columns=2, columns_per_area=2)
    return HouseholdSizeCounts(
        _municipality_index(local.areas),
        np.moveaxis(_size_by_dwelling_counts(local), -1, 0),
        _size_by_dwelling_counts(national)[..., 0],
    )


def load_ownership_quotes(municipalities_path: Path, laender_path: Path) -> OwnershipQuotes:
    """4000W-0016 (Eigentumsquote by building type) for Gemeinden and Bundesländer."""
    local = read_wide_table(municipalities_path, key_columns=1, columns_per_area=2)
    laender = read_wide_table(laender_path, key_columns=1, columns_per_area=2)
    rows = [local.rows_of(label) for label in OWNERSHIP_BUILDING_TYPE_LABELS]
    land_rows = [laender.rows_of(label) for label in OWNERSHIP_BUILDING_TYPE_LABELS]
    return OwnershipQuotes(
        _municipality_index(local.areas),
        _rates(local.values[rows]).T,
        _flags(local.values[rows], local.flags[rows]).T,
        tuple(area.split(" ", 1)[0] for area in laender.areas),
        _rates(laender.values[land_rows]).T,
    )


def load_building_form_counts(municipalities_path: Path, national_path: Path) -> BuildingFormCounts:
    """3000G-1009 (buildings with living space by Bauweise)."""
    local = read_wide_table(municipalities_path, key_columns=1, columns_per_area=4)
    national = read_wide_table(national_path, key_columns=1, columns_per_area=4)
    rows = [local.rows_of(label) for label in BUILDING_FORM_LABELS]
    national_rows = [national.rows_of(label) for label in BUILDING_FORM_LABELS]
    return BuildingFormCounts(
        _municipality_index(local.areas),
        _counts(local.values[rows]).T,
        _counts(national.values[national_rows])[:, 0],
    )


def read_wide_table(path: Path, *, key_columns: int, columns_per_area: int) -> WideTable:
    """Reads the value and flag of the first ``value;flag`` pair of every area."""
    raw = pd.read_csv(path, sep=";", header=None, skiprows=TITLE_LINES, dtype=str, encoding="utf-8-sig",
                      keep_default_na=False, na_filter=False)
    data = raw.iloc[HEADER_ROWS:]
    data = data[data[0].str.fullmatch(DATE_PATTERN)]
    value_columns = list(range(1 + key_columns, raw.shape[1], columns_per_area))
    if not value_columns or data.empty:
        raise CensusFormatError(f"No data rows found in {path}")
    return WideTable(
        areas=tuple(raw.iloc[0, value_columns]),
        categories=data.iloc[:, 1 : 1 + key_columns].reset_index(drop=True),
        values=data.iloc[:, value_columns].to_numpy(dtype=str),
        flags=data.iloc[:, [column + 1 for column in value_columns]].to_numpy(dtype=str),
    )


def ags_of(area_label: str) -> str:
    """8-digit Gemeindeschlüssel (AGS) from a ``"<ARS> <Name>"`` label: ARS digits 1–5 and 10–12."""
    ars = area_label[:12]
    if not re.fullmatch(r"\d{12}", ars):
        raise CensusFormatError(f"Area label does not start with a 12-digit ARS: {area_label!r}")
    return ars[:5] + ars[9:]


def _municipality_index(areas: tuple[str, ...]) -> MunicipalityIndex:
    return MunicipalityIndex(tuple(ags_of(area) for area in areas))


def _size_by_dwelling_counts(table: WideTable) -> np.ndarray:
    """Counts with shape ``(5 dwelling classes, 6 sizes, areas)``."""
    rows = [[table.rows_of(size, dwelling) for size in HOUSEHOLD_SIZE_LABELS] for dwelling in DWELLING_CLASS_LABELS]
    return _counts(table.values[np.array(rows)])


def _counts(values: np.ndarray) -> np.ndarray:
    """Counts: ``-`` is zero, ``.`` unknown (NaN)."""
    return _numbers(np.where(values == NO_VALUE, "0", values))


def _rates(values: np.ndarray) -> np.ndarray:
    """Percentages as fractions; ``-`` (nothing to count) and ``.`` are NaN."""
    return _numbers(np.where(values == NO_VALUE, UNKNOWN_VALUE, values)) / 100


def _numbers(values: np.ndarray) -> np.ndarray:
    cleaned = np.char.replace(values.astype(str), ",", ".")
    return np.where(cleaned == UNKNOWN_VALUE, "nan", cleaned).astype(np.float64)


def _flags(values: np.ndarray, flags: np.ndarray) -> np.ndarray:
    result = np.full(values.shape, CensusFlag.EXACT, dtype=np.int64)
    result[flags == LIMITED_FLAG] = CensusFlag.LIMITED
    result[values == NO_VALUE] = CensusFlag.NO_VALUE
    result[values == UNKNOWN_VALUE] = CensusFlag.UNKNOWN
    return result
