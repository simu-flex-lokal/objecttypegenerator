"""Categories that condition the technology probabilities, and their mapping from InfDB attributes.

The category boundaries follow the KfW-Energiewendebarometer (house type, tenure, Gemeindetyp,
Baualtersklasse) and the Zensus 2022 table 5000H-2002 (dwellings per building).
"""

from enum import Enum, IntEnum
from typing import Sequence

import numpy as np

from objekttypegenerator.domain.arrays import IntArray
from objekttypegenerator.domain.errors import InputValidationError


class HouseType(IntEnum):
    """KfW house type; KfW calls MFH dwellings "Wohnung"."""

    EFH_ZFH = 0
    MFH = 1


class Tenure(IntEnum):
    OWNER = 0
    TENANT = 1


class MunicipalityType(IntEnum):
    """KfW Stadt- und Gemeindetyp (Landgemeinde, Kleinstadt, Mittelstadt, Großstadt)."""

    RURAL = 0
    SMALL_TOWN = 1
    MEDIUM_TOWN = 2
    LARGE_CITY = 3


class ConstructionPeriod(IntEnum):
    """KfW Baualtersklassen of the residential building (Bericht 2025, Grafik 5.5)."""

    UNTIL_1978 = 0
    Y1979_1994 = 1
    Y1995_2001 = 2
    FROM_2002 = 3


class DwellingClass(IntEnum):
    """Number of dwellings in the building, as in Zensus 5000H-2002 ("Wohnungen im Gebäude")."""

    ONE = 0
    TWO = 1
    THREE_TO_SIX = 2
    SEVEN_TO_TWELVE = 3
    THIRTEEN_OR_MORE = 4


class Axis(Enum):
    """Dimensions of the weight and rate tensors, in canonical order. Values are parameter-file keys."""

    HOUSE_TYPE = "house_type"
    TENURE = "tenure"
    MUNICIPALITY_TYPE = "municipality_type"
    CONSTRUCTION_PERIOD = "construction_period"

    @property
    def categories(self) -> type[IntEnum]:
        return _AXIS_CATEGORIES[self]

    @property
    def size(self) -> int:
        return len(self.categories)

    @property
    def position(self) -> int:
        return list(Axis).index(self)


_AXIS_CATEGORIES: dict[Axis, type[IntEnum]] = {
    Axis.HOUSE_TYPE: HouseType,
    Axis.TENURE: Tenure,
    Axis.MUNICIPALITY_TYPE: MunicipalityType,
    Axis.CONSTRUCTION_PERIOD: ConstructionPeriod,
}


def key_of(category: IntEnum) -> str:
    """Key of a category in parameter files, e.g. ``HouseType.EFH_ZFH`` -> ``"efh_zfh"``."""
    return category.name.lower()


def canonical_axes(axes: Sequence[Axis]) -> tuple[Axis, ...]:
    """Removes duplicates and orders axes like the weight tensor."""
    return tuple(sorted(set(axes), key=lambda axis: axis.position))


INFDB_HOUSE_TYPES = {"SFH": HouseType.EFH_ZFH, "TH": HouseType.EFH_ZFH, "MFH": HouseType.MFH, "AB": HouseType.MFH}

# Upper bounds of the dwelling classes ONE, TWO, THREE_TO_SIX, SEVEN_TO_TWELVE; everything above is 13+.
_DWELLING_CLASS_UPPER_BOUNDS = np.array([1, 2, 6, 12])

# Last construction year of the periods UNTIL_1978, Y1979_1994, Y1995_2001; everything later is FROM_2002.
_CONSTRUCTION_PERIOD_LAST_YEARS = np.array([1978, 1994, 2001])


def house_type_of(building_types: Sequence[str]) -> IntArray:
    """Maps InfDB ``building_type`` (SFH, TH, MFH, AB) to the KfW house type."""
    unknown = set(building_types) - INFDB_HOUSE_TYPES.keys()
    if unknown:
        raise InputValidationError(f"Unknown building types: {sorted(unknown)}")
    return np.array([INFDB_HOUSE_TYPES[building_type] for building_type in building_types], dtype=np.int64)


def dwelling_class_of(households: IntArray) -> IntArray:
    """Interprets the number of households as the number of occupied dwellings of the building."""
    return np.searchsorted(_DWELLING_CLASS_UPPER_BOUNDS, households, side="left").astype(np.int64)


def construction_period_of(years: IntArray) -> IntArray:
    return np.searchsorted(_CONSTRUCTION_PERIOD_LAST_YEARS, years, side="left").astype(np.int64)
