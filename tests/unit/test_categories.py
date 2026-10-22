import numpy as np
import pytest

from objecttypegenerator.domain.categories import (
    ConstructionPeriod,
    DwellingClass,
    HouseType,
    construction_period_of,
    dwelling_class_of,
    house_type_of,
)
from objecttypegenerator.domain.construction_years import YearBounds, sample_construction_years, year_range_of
from objecttypegenerator.domain.errors import InputValidationError

BOUNDS = YearBounds(earliest=1850, latest=2022)


def test_infdb_building_types_map_to_kfw_house_types():
    assert house_type_of(["SFH", "TH", "MFH", "AB"]).tolist() == [HouseType.EFH_ZFH] * 2 + [HouseType.MFH] * 2


def test_unknown_building_type_raises():
    with pytest.raises(InputValidationError, match="Commercial"):
        house_type_of(["SFH", "Commercial"])


@pytest.mark.parametrize(
    ("households", "dwelling_class"),
    [(1, DwellingClass.ONE), (2, DwellingClass.TWO), (3, DwellingClass.THREE_TO_SIX), (6, DwellingClass.THREE_TO_SIX),
     (7, DwellingClass.SEVEN_TO_TWELVE), (12, DwellingClass.SEVEN_TO_TWELVE), (13, DwellingClass.THIRTEEN_OR_MORE)],
)
def test_dwelling_class_boundaries(households, dwelling_class):
    assert dwelling_class_of(np.array([households]))[0] == dwelling_class


@pytest.mark.parametrize(
    ("year", "period"),
    [(1978, ConstructionPeriod.UNTIL_1978), (1979, ConstructionPeriod.Y1979_1994),
     (1994, ConstructionPeriod.Y1979_1994), (1995, ConstructionPeriod.Y1995_2001),
     (2001, ConstructionPeriod.Y1995_2001), (2002, ConstructionPeriod.FROM_2002)],
)
def test_construction_period_boundaries(year, period):
    assert construction_period_of(np.array([year]))[0] == period


@pytest.mark.parametrize(
    ("year_class", "expected"),
    [("-1919", (1850, 1918)), ("1991-2000", (1991, 2000)), ("2020-", (2020, 2022))],
)
def test_year_range_of_infdb_classes(year_class, expected):
    assert year_range_of(year_class, BOUNDS) == expected


def test_sampled_years_stay_within_their_class():
    classes = ["1991-2000"] * 1000

    years = sample_construction_years(classes, bounds=BOUNDS, rng=np.random.default_rng(1))

    assert years.min() >= 1991 and years.max() <= 2000


def test_unknown_construction_year_class_raises():
    with pytest.raises(InputValidationError):
        sample_construction_years(["1990-1999"], bounds=BOUNDS, rng=np.random.default_rng(1))
