"""Zensus 2022 tables at Gemeinde level, as plain data (parsed by ``adapters.zensus_csv``).

Unknown values (Zensus sign ``.``) are NaN. Counts marked ``-`` are zero.
"""

from dataclasses import dataclass
from enum import IntEnum

from objecttypegenerator.domain.arrays import FloatArray, IntArray
from objecttypegenerator.domain.municipality_tables import MunicipalityIndex


class CensusFlag(IntEnum):
    """Zensus sign attached to each value."""

    EXACT = 0  # "e"
    LIMITED = 1  # "()" – limited reliability
    NO_VALUE = 2  # "-" – nothing to count, e.g. no dwellings of this type
    UNKNOWN = 3  # "." – secret or unknown


class OwnershipBuildingType(IntEnum):
    """Building types of table 4000W-0016 (Eigentumsquote nach Gebäudetyp (Größe))."""

    EFH_DETACHED = 0
    EFH_SEMI_DETACHED = 1
    EFH_TERRACED = 2
    ZFH_DETACHED = 3
    ZFH_SEMI_DETACHED = 4
    ZFH_TERRACED = 5
    MFH_3_TO_6 = 6
    MFH_7_TO_12 = 7
    MFH_13_OR_MORE = 8


class BuildingForm(IntEnum):
    """Bauweise of table 3000G-1009."""

    DETACHED = 0
    SEMI_DETACHED = 1
    TERRACED = 2


@dataclass(frozen=True)
class HouseholdSizeCounts:
    """5000H-2002: households per Gemeinde × dwelling class (5) × household size (1 … 6+)."""

    municipalities: MunicipalityIndex
    counts: FloatArray  # (m, 5, 6)
    national: FloatArray  # (5, 6)


@dataclass(frozen=True)
class OwnershipQuotes:
    """4000W-0016: owner-occupied share of dwellings per building type, per Gemeinde and per Bundesland."""

    municipalities: MunicipalityIndex
    quotes: FloatArray  # (m, 9) in [0, 1]
    flags: IntArray  # (m, 9) CensusFlag
    land_codes: tuple[str, ...]
    land_quotes: FloatArray  # (16, 9)


@dataclass(frozen=True)
class BuildingFormCounts:
    """3000G-1009: buildings with living space per Gemeinde and Bauweise."""

    municipalities: MunicipalityIndex
    counts: FloatArray  # (m, 3)
    national: FloatArray  # (3,)


@dataclass(frozen=True)
class CensusTables:
    household_sizes: HouseholdSizeCounts
    ownership: OwnershipQuotes
    building_forms: BuildingFormCounts
