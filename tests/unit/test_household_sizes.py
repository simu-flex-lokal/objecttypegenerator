import numpy as np
import pytest

from objecttypegenerator.domain.census import HouseholdSizeCounts
from objecttypegenerator.domain.household_sizes import (
    Occupancy,
    RawOccupancy,
    assign_household_sizes,
    mean_household_sizes,
    normalize_occupancy,
    resolve_size_shares,
    sample_household_sizes,
    size_probabilities,
)
from objecttypegenerator.domain.municipality_tables import MunicipalityIndex

# Zensus 5000H-2002, Germany, column "3 - 6 Wohnungen".
MFH_SHARES = (0.517, 0.282, 0.103, 0.063, 0.022, 0.013)
# Zensus 5000H-2002, Germany, column "2 Wohnungen".
TWO_DWELLING_SHARES = (0.413, 0.340, 0.124, 0.083, 0.026, 0.014)
NATIONAL = np.tile(np.array([20.8, 38.1, 18.2, 15.5, 4.9, 2.4]), (5, 1))


def counts_for(per_municipality: dict[str, list[float]]) -> HouseholdSizeCounts:
    """Same size counts in every dwelling class of a Gemeinde."""
    rows = np.array([np.tile(np.array(sizes, dtype=float), (5, 1)) for sizes in per_municipality.values()])
    return HouseholdSizeCounts(MunicipalityIndex(tuple(per_municipality)), rows, NATIONAL)


def split(persons: int, households: int, shares: tuple[float, ...] = MFH_SHARES, seed: int = 0) -> tuple[int, ...]:
    return sample_household_sizes(persons, households, shares, rng=np.random.default_rng(seed))


@pytest.mark.parametrize(("persons", "households"), [(2, 2), (7, 3), (12, 5), (40, 13), (63, 30), (25, 4), (90, 9)])
def test_sizes_sum_to_the_persons_of_the_building(persons, households):
    assert sum(split(persons, households)) == persons


@pytest.mark.parametrize(("persons", "households"), [(2, 2), (7, 3), (40, 13), (90, 9)])
def test_one_size_per_household(persons, households):
    assert len(split(persons, households)) == households


def test_single_household_gets_every_person():
    assert split(9, 1) == (9,)


def test_as_many_persons_as_households_gives_single_person_households():
    assert split(5, 5) == (1, 1, 1, 1, 1)


def test_large_building_does_not_underflow():
    assert sum(split(900, 400)) == 900


def test_same_seed_gives_the_same_sizes():
    assert split(40, 13, seed=3) == split(40, 13, seed=3)


def test_split_follows_the_conditional_probabilities():
    """4 persons in 2 households: 2 + 2 has weight .340², 1 + 3 has 2 · .413 · .124, i.e. 53 % vs. 47 %."""
    rng = np.random.default_rng(1)

    draws = [sample_household_sizes(4, 2, TWO_DWELLING_SHARES, rng=rng) for _ in range(20_000)]

    expected = 0.340**2 / (0.340**2 + 2 * 0.413 * 0.124)
    assert draws.count((2, 2)) / len(draws) == pytest.approx(expected, abs=0.015)


def test_sizes_drawn_independently_are_recovered_from_their_sums():
    """Self-consistency: buildings made of sizes drawn from the shares are split back into the same distribution."""
    rng = np.random.default_rng(2)
    probabilities = size_probabilities(TWO_DWELLING_SHARES, largest_size=40)
    true_sizes = rng.choice(np.arange(1, 41), size=(5_000, 2), p=probabilities / probabilities.sum())

    split_sizes = [size for pair in true_sizes for size in sample_household_sizes(int(pair.sum()), 2,
                                                                                  TWO_DWELLING_SHARES, rng=rng)]

    shares = [np.bincount(np.minimum(sizes, 6), minlength=7)[1:] / len(sizes) for sizes in (true_sizes.ravel(),
                                                                                           split_sizes)]
    np.testing.assert_allclose(shares[1], shares[0], atol=0.015)


def test_more_households_than_persons_is_rejected():
    with pytest.raises(ValueError):
        split(2, 3)


def test_households_are_assigned_to_their_buildings():
    occupancy = Occupancy(np.array([3, 4]), np.array([1, 2]), np.array([False, False]))

    households = assign_household_sizes(occupancy, np.array([MFH_SHARES, MFH_SHARES]), rng=np.random.default_rng(0))

    assert households.building_index.tolist() == [0, 1, 1]


def test_size_shares_use_the_municipality_with_enough_households():
    shares = resolve_size_shares(counts_for({"05334002": [60, 40, 0, 0, 0, 0]}), min_households=50)

    np.testing.assert_allclose(shares.values[0, 0], [0.6, 0.4, 0, 0, 0, 0])


def test_size_shares_fall_back_to_the_land_for_small_municipalities():
    counts = counts_for({"05334002": [10, 10, 0, 0, 0, 0], "05334004": [100, 0, 0, 0, 0, 0]})

    shares = resolve_size_shares(counts, min_households=50)

    np.testing.assert_allclose(shares.values[0, 0], [110 / 120, 10 / 120, 0, 0, 0, 0])


def test_size_shares_fall_back_to_germany_for_unknown_values():
    counts = counts_for({"01001000": [np.nan, 50, 50, 0, 0, 0]})

    shares = resolve_size_shares(counts, min_households=500)

    np.testing.assert_allclose(shares.values[0, 0], NATIONAL[0] / NATIONAL[0].sum())


def test_mean_household_size_of_a_municipality():
    sizes = mean_household_sizes(counts_for({"05334002": [1, 1, 0, 0, 0, 0]}))

    assert sizes.values[0] == pytest.approx(1.5)


def raw(occupants: list[int], households: list[float], cell_mean: list[float]) -> RawOccupancy:
    return RawOccupancy(np.array(occupants), np.array(households, dtype=float), np.array(cell_mean, dtype=float))


def test_missing_households_are_estimated_from_the_cell_mean():
    occupancy = normalize_occupancy(raw([10], [np.nan], [2.0]), np.array([4.0]), max_mean_size=6)

    assert occupancy.households.tolist() == [5]


def test_implausible_households_are_estimated_from_the_municipality_mean():
    occupancy = normalize_occupancy(raw([20], [1], [np.nan]), np.array([2.0]), max_mean_size=6)

    assert occupancy.households.tolist() == [10]


def test_plausible_households_are_kept():
    occupancy = normalize_occupancy(raw([5], [2], [1.0]), np.array([1.0]), max_mean_size=6)

    assert occupancy.households.tolist() == [2]


def test_households_never_exceed_occupants():
    occupancy = normalize_occupancy(raw([2], [3], [1.0]), np.array([1.0]), max_mean_size=6)

    assert occupancy.households.tolist() == [2]
