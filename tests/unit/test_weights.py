import numpy as np

from objekttypegenerator.domain.categories import Axis, HouseType, MunicipalityType, Tenure
from objekttypegenerator.domain.weights import household_weights, with_independent_axis

# Two Gemeinden: a rural one with houses only and a city with flats only.
HOUSEHOLDS = np.array([[100.0, 20.0, 0.0, 0.0, 0.0], [0.0, 0.0, 300.0, 200.0, 500.0]])
OWNER_QUOTES = np.array([[0.9, 0.5, 0.2, 0.2, 0.2], [0.8, 0.5, 0.3, 0.2, 0.1]])
TYPES = np.array([MunicipalityType.RURAL, MunicipalityType.LARGE_CITY])


def test_owner_households_of_houses_are_summed_per_municipality_type():
    weights = household_weights(HOUSEHOLDS, OWNER_QUOTES, TYPES)

    assert weights.values[HouseType.EFH_ZFH, Tenure.OWNER, MunicipalityType.RURAL] == 100 * 0.9 + 20 * 0.5


def test_tenant_households_of_flats_are_summed_over_dwelling_classes():
    weights = household_weights(HOUSEHOLDS, OWNER_QUOTES, TYPES)

    expected = 300 * 0.7 + 200 * 0.8 + 500 * 0.9
    assert weights.values[HouseType.MFH, Tenure.TENANT, MunicipalityType.LARGE_CITY] == expected


def test_weights_preserve_the_total_number_of_households():
    assert household_weights(HOUSEHOLDS, OWNER_QUOTES, TYPES).values.sum() == HOUSEHOLDS.sum()


def test_independent_axis_sums_back_to_the_original_weights():
    weights = household_weights(HOUSEHOLDS, OWNER_QUOTES, TYPES)
    shares = np.array([0.577, 0.135, 0.063, 0.225])

    extended = with_independent_axis(weights, Axis.CONSTRUCTION_PERIOD, shares)

    np.testing.assert_allclose(extended.summed_to(weights.axes).values, weights.values)
