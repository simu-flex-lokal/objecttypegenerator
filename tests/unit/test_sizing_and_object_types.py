import numpy as np
import pytest

from objecttypegenerator.domain.categories import HouseType
from objecttypegenerator.domain.object_types import object_type_labels
from objecttypegenerator.domain.sizing import (
    BufferStorageRule,
    EmpiricalQuantiles,
    Fixed,
    Uniform,
    size_battery,
    size_heat_pump,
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


def test_pv_never_exceeds_the_roof_potential_where_given():
    house_types = np.full(4, HouseType.EFH_ZFH)
    distributions = {HouseType.EFH_ZFH: Fixed(8.0)}
    max_kwp = np.array([4.0, 20.0, np.nan, 0.0])  # small roof, big roof, no roof, zero roof

    sizes = size_pv(np.full(4, True), house_types, distributions, rng=RNG, max_kwp=max_kwp)

    assert sizes.tolist() == [4.0, 8.0, 8.0, 8.0]


def test_pv_power_lost_on_small_roofs_moves_to_big_roofs():
    """Half the roofs hold 6 kWp, half 40 kWp: the small roofs take small classes, the big roofs larger ones, and the
    total stays n · mean of the distribution (11 kWp), where a plain cap would lose about 15 %."""
    n = 4000
    roof = np.where(np.arange(n) % 2 == 0, 6.0, 40.0)
    house_types = np.full(n, HouseType.EFH_ZFH)

    sizes = size_pv(np.full(n, True), house_types, {HouseType.EFH_ZFH: Uniform(2.0, 20.0)},
                    rng=np.random.default_rng(1), max_kwp=roof)

    assert np.all(sizes <= roof)
    assert sizes.sum() == pytest.approx(n * 11.0, rel=0.02)
    assert sizes[roof == 40.0].mean() > 11.0


def test_pv_fills_the_roofs_as_far_as_possible_when_they_are_too_small():
    n = 1000
    roof = np.full(n, 5.0)

    sizes = size_pv(np.full(n, True), np.full(n, HouseType.EFH_ZFH), {HouseType.EFH_ZFH: Uniform(2.0, 20.0)},
                    rng=np.random.default_rng(2), max_kwp=roof)

    assert np.all(sizes <= 5.0)
    assert sizes.mean() > 4.0


def test_pv_follows_its_distribution_where_no_roof_restricts_it():
    n = 20000
    sizes = size_pv(np.full(n, True), np.full(n, HouseType.EFH_ZFH), {HouseType.EFH_ZFH: Uniform(2.0, 20.0)},
                    rng=np.random.default_rng(3), max_kwp=np.full(n, np.nan))

    assert sizes.mean() == pytest.approx(11.0, rel=0.01)
    assert np.mean(sizes <= 5.0) == pytest.approx(3.0 / 18.0, abs=0.01)


def test_pv_sizes_are_unchanged_without_a_roof_cap():
    house_types = np.array([HouseType.EFH_ZFH, HouseType.MFH])
    distributions = {HouseType.EFH_ZFH: Fixed(5.0), HouseType.MFH: Fixed(12.0)}

    sizes = size_pv(np.array([True, True]), house_types, distributions, rng=RNG, max_kwp=None)

    assert sizes.tolist() == [5.0, 12.0]


def test_battery_capacity_scales_with_pv_power():
    capacity = size_battery(np.array([True]), np.array([8.0]), Fixed(1.25), rng=RNG)

    assert capacity.tolist() == [10.0]


def test_heat_pump_delivers_the_design_day_outside_the_blocking_hours():
    """VDI 4645, annex K: (25 kW · 24 h + 61.3 kWh) / (24 h − 4 h) ≈ 33 kW."""
    power = size_heat_pump(np.array([25.0]), np.array([61.3]), blocking_hours_per_day=4.0)

    assert power[0] == pytest.approx(33.07, abs=0.01)


def test_heat_pump_without_blocking_adds_the_mean_hot_water_power():
    power = size_heat_pump(np.array([6.0]), np.array([12.0]), blocking_hours_per_day=0.0)

    assert power.tolist() == [6.5]


def test_thermal_storage_is_buffer_plus_hot_water_storage():
    volume = size_thermal_storage(np.array([True, False]), np.array([8.0, 8.0]), np.array([150.0, 150.0]),
                                  rule=BufferStorageRule(), blocking_hours_per_day=0.0)

    assert volume[0] == 8 * 20 + 150 and np.isnan(volume[1])


def test_blocking_hours_enlarge_the_buffer():
    volume = size_thermal_storage(np.array([True]), np.array([10.0]), np.array([0.0]), rule=BufferStorageRule(),
                                  blocking_hours_per_day=2.0)

    assert volume.tolist() == [10 * (20 + 35 * 2)]


def test_object_type_lists_technologies_in_fixed_order():
    present = {"electric_vehicle": np.array([True]), "pv": np.array([True]), "battery": np.array([False])}

    assert object_type_labels(present, households=1) == ["PV+EV"]


def test_household_without_technology_is_labelled_keine():
    assert object_type_labels({"pv": np.array([False])}, households=1) == ["keine"]
