import numpy as np
import pytest

from objecttypegenerator.domain.categories import DwellingClass, MunicipalityType
from objecttypegenerator.domain.census import BuildingFormCounts, CensusFlag, OwnershipQuotes
from objecttypegenerator.domain.municipality_tables import MunicipalityIndex
from objecttypegenerator.domain.municipality_types import classify_by_population
from objecttypegenerator.domain.tenure import draw_tenure, owner_share, resolve_owner_quotes

E, LIMITED, NO_VALUE = CensusFlag.EXACT, CensusFlag.LIMITED, CensusFlag.NO_VALUE
INDEX = MunicipalityIndex(("05334002",))
LAND_QUOTES = np.array([[0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.2, 0.15, 0.1]])


def ownership(quotes: list[float], flags: list[CensusFlag]) -> OwnershipQuotes:
    return OwnershipQuotes(INDEX, np.array([quotes], dtype=float), np.array([flags]), ("05",), LAND_QUOTES)


def forms(detached: float, semi: float, terraced: float) -> BuildingFormCounts:
    return BuildingFormCounts(INDEX, np.array([[detached, semi, terraced]]), np.array([60.0, 15.0, 25.0]))


def test_efh_quote_is_the_bauweise_weighted_mean():
    quotes = ownership([0.8, 0.6, 0.4, 0.5, 0.5, 0.5, 0.2, 0.2, 0.2], [E] * 9)

    resolved = resolve_owner_quotes(quotes, forms(50, 25, 25))

    assert resolved.values[0, DwellingClass.ONE] == pytest.approx(0.8 * 0.5 + 0.6 * 0.25 + 0.4 * 0.25)


def test_bauweise_without_dwellings_gets_no_weight():
    quotes = ownership([0.8, np.nan, 0.4, 0.5, 0.5, 0.5, 0.2, 0.2, 0.2], [E, NO_VALUE] + [E] * 7)

    resolved = resolve_owner_quotes(quotes, forms(50, 25, 25))

    assert resolved.values[0, DwellingClass.ONE] == pytest.approx((0.8 * 50 + 0.4 * 25) / 75)


def test_limited_value_is_replaced_by_the_land_value():
    quotes = ownership([0.8, 0.6, 0.4, 0.5, 0.5, 0.5, 0.9, 0.2, 0.2], [E] * 6 + [LIMITED, E, E])

    resolved = resolve_owner_quotes(quotes, forms(50, 25, 25))

    assert resolved.values[0, DwellingClass.THREE_TO_SIX] == pytest.approx(0.2)


def test_missing_building_forms_fall_back_to_national_weights_of_land_values():
    quotes = ownership([0.8, 0.6, 0.4, 0.5, 0.5, 0.5, 0.2, 0.2, 0.2], [E] * 9)

    resolved = resolve_owner_quotes(quotes, forms(0, 0, 0))

    assert resolved.values[0, DwellingClass.TWO] == pytest.approx(0.6 * 0.6 + 0.5 * 0.15 + 0.4 * 0.25)


def test_tenure_frequency_follows_the_owner_quote():
    is_owner = draw_tenure(np.full(100_000, 0.3), rng=np.random.default_rng(3))

    assert is_owner.mean() == pytest.approx(0.3, abs=0.01)


def test_owner_share_per_building():
    share = owner_share(np.array([True, False, True, True]), np.array([0, 0, 1, 2]), 3)

    assert share.tolist() == [0.5, 1.0, 1.0]


@pytest.mark.parametrize(
    ("population", "municipality_type"),
    [(4_999, MunicipalityType.RURAL), (5_000, MunicipalityType.SMALL_TOWN), (19_999, MunicipalityType.SMALL_TOWN),
     (20_000, MunicipalityType.MEDIUM_TOWN), (99_999, MunicipalityType.MEDIUM_TOWN),
     (100_000, MunicipalityType.LARGE_CITY)],
)
def test_municipality_type_thresholds(population, municipality_type):
    assert classify_by_population(np.array([population]))[0] == municipality_type
