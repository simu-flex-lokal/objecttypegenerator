import numpy as np
import pytest

from objekttypegenerator.domain.categories import HouseType
from objekttypegenerator.domain.object_types import object_type_labels
from objekttypegenerator.domain.sizing import (
    EmpiricalQuantiles,
    Fixed,
    ThermalStorageRule,
    Uniform,
    size_battery,
    size_pv,
    size_thermal_storage,
    sized,
)

RNG = np.random.default_rng(7)


def test_empirical_quantiles_stay_within_their_range():
    samples = EmpiricalQuantiles(np.array([0.6, 0.8, 2.0])).sample(10_000, np.random.default_rng(1))

    assert samples.min() >= 0.6 and samples.max() <= 2.0


def test_empirical_quantiles_reproduce_the_median():
    samples = EmpiricalQuantiles(np.array([0.0, 5.0, 10.0])).sample(100_000, np.random.default_rng(1))

    assert np.median(samples) == pytest.approx(5.0, abs=0.1)


def test_decreasing_quantiles_are_rejected():
    with pytest.raises(ValueError):
        EmpiricalQuantiles(np.array([2.0, 1.0]))


def test_sizes_are_missing_where_the_technology_is_absent():
    sizes = sized(np.array([True, False]), Fixed(0.8), rng=RNG)

    assert sizes[0] == 0.8 and np.isnan(sizes[1])


def test_pv_is_sized_with_the_distribution_of_its_house_type():
    house_types = np.array([HouseType.EFH_ZFH, HouseType.MFH])
    distributions = {HouseType.EFH_ZFH: Fixed(5.0), HouseType.MFH: Uniform(10.0, 10.0)}

    sizes = size_pv(np.array([True, True]), house_types, distributions, rng=RNG)

    assert sizes.tolist() == [5.0, 10.0]


def test_battery_capacity_scales_with_pv_power():
    capacity = size_battery(np.array([True]), np.array([8.0]), Fixed(1.25), rng=RNG)

    assert capacity.tolist() == [10.0]


def test_thermal_storage_volume_follows_the_placeholder_rule():
    volume = size_thermal_storage(np.array([True]), np.array([8.0]), np.array([3.0]), rule=ThermalStorageRule(25, 50))

    assert volume.tolist() == [8 * 25 + 3 * 50]


def test_object_type_lists_technologies_in_fixed_order():
    present = {"electric_vehicle": np.array([True]), "pv": np.array([True]), "battery": np.array([False])}

    assert object_type_labels(present, households=1) == ["PV+EV"]


def test_household_without_technology_is_labelled_keine():
    assert object_type_labels({"pv": np.array([False])}, households=1) == ["keine"]
