"""Refurbishment draws, supply temperatures and the placement of rooftop PV against hand values."""

import numpy as np
import pytest

from objecttypegenerator.application.settings import ASSUMED_REFURBISHMENT_SHARES, BuildingSettings
from objecttypegenerator.domain.categories import ConstructionPeriod
from objecttypegenerator.domain.envelope import Surfaces
from objecttypegenerator.domain.errors import ParameterError
from objecttypegenerator.domain.refurbishment import RefurbishmentShares, draw_variants
from objecttypegenerator.domain.roof_pv import faces_upward, place_pv, south_deviation_deg
from objecttypegenerator.domain.supply_temperature import SupplyTemperatureRule
from objecttypegenerator.domain.tabula import Element

SHARES = BuildingSettings().refurbishment


def test_drawn_variants_follow_the_shares_of_their_construction_period():
    periods = np.full(200_000, ConstructionPeriod.UNTIL_1978)

    variants = draw_variants(periods, SHARES, rng=np.random.default_rng(1))

    for element in Element:
        frequencies = np.bincount(variants[:, element], minlength=4)[1:] / len(periods)
        np.testing.assert_allclose(frequencies, ASSUMED_REFURBISHMENT_SHARES[ConstructionPeriod.UNTIL_1978][element],
                                   atol=0.005)


def test_new_buildings_keep_their_existing_state():
    variants = draw_variants(np.full(1_000, ConstructionPeriod.FROM_2002), SHARES, rng=np.random.default_rng(1))

    assert (variants == 1).all()


@pytest.mark.parametrize("shares", [np.full((4, 4, 3), 0.5), np.full((4, 3), 1 / 3), np.tile([1.2, -0.2, 0.0],
                                                                                              (4, 4, 1))])
def test_shares_must_be_distributions_per_period_and_element(shares):
    with pytest.raises(ParameterError):
        RefurbishmentShares(shares)


@pytest.mark.parametrize(("year", "dwellings", "supply_c"), [
    (1980, 1, 55.0),  # tsib 70 °C, capped
    (2000, 10, 55.0),  # tsib 65 °C, capped
    (2001, 1, 50.0),  # after 1990 and 2000: 70 − 20
    (2005, 8, 55.0),  # more than six dwellings: 75 − 20
    (2011, 1, 40.0),
    (2015, 7, 45.0),
])
def test_supply_temperature_is_tsibs_default_with_the_cap_before_2001(year, dwellings, supply_c):
    rule = SupplyTemperatureRule()

    assert rule.supply_temperatures_c(np.array([year]), np.array([dwellings]))[0] == supply_c


@pytest.mark.parametrize(("tilt", "azimuth", "deviation"), [
    (30.0, 180.0, 0.0), (30.0, 90.0, 90.0), (30.0, 0.0, 180.0), (30.0, 350.0, 170.0), (5.0, 0.0, 0.0),
    (30.0, np.nan, 0.0),
])
def test_deviation_from_south(tilt, azimuth, deviation):
    assert south_deviation_deg(np.array([tilt]), np.array([azimuth]))[0] == pytest.approx(deviation)


ROOFS = Surfaces(  # building 0: north, south and east roof; building 2: a south roof
    building_index=np.array([0, 0, 0, 2]),
    element=np.full(4, Element.ROOF),
    area_m2=np.array([30.0, 30.0, 20.0, 10.0]),
    tilt_deg=np.full(4, 30.0),
    azimuth_deg=np.array([0.0, 180.0, 90.0, 180.0]),
)
CAPACITY_KWP = np.array([3.0, 3.0, 2.0, 1.0])


def test_pv_fills_the_roof_closest_to_south_first():
    placed = place_pv(np.array([4.0, np.nan, 0.5]), ROOFS, CAPACITY_KWP)

    np.testing.assert_allclose(placed, [0.0, 3.0, 1.0, 0.5])


def test_pv_beyond_the_roof_capacity_is_spread_in_proportion_to_it():
    placed = place_pv(np.array([10.0, 0.0, 0.0]), ROOFS, CAPACITY_KWP)

    np.testing.assert_allclose(placed, [3.75, 3.75, 2.5, 0.0])


def test_the_larger_of_two_equally_oriented_roofs_comes_first():
    roofs = Surfaces(np.zeros(2, dtype=np.int64), np.full(2, Element.ROOF), np.array([10.0, 20.0]), np.full(2, 30.0),
                     np.full(2, 180.0))

    np.testing.assert_allclose(place_pv(np.array([2.5]), roofs, np.array([1.0, 2.0])), [0.5, 2.0])


def test_only_roofs_tilted_up_to_the_vertical_face_upward():
    np.testing.assert_array_equal(faces_upward(np.array([0.0, 45.0, 90.0, 90.5, 180.0])),
                                  [True, True, True, False, False])
