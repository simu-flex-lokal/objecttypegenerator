import numpy as np
import pytest

from objecttypegenerator.domain.calibration import Margin
from objecttypegenerator.domain.categories import Axis, HouseType, MunicipalityType
from objecttypegenerator.domain.draws import (
    Draw,
    UnitAttributes,
    Units,
    distribute_technologies,
    draw_technology,
    one_hot,
    technology_probability,
    unit_probability,
)
from objecttypegenerator.domain.errors import CalibrationError, ParameterError
from objecttypegenerator.domain.technologies import (
    CalibratedTechnology,
    ExcludedBy,
    FixedConditionalTechnology,
    FixedProbability,
    Requires,
    UnitLevel,
    distribution_order,
)
from objecttypegenerator.domain.tensors import AxisTensor

GROUP_AXES = (Axis.HOUSE_TYPE, Axis.TENURE)
BUILDING, HOUSEHOLD = UnitLevel.BUILDING, UnitLevel.HOUSEHOLD
GROUP_MARGIN = Margin(GROUP_AXES, np.array([[0.34, 0.09], [0.09, 0.06]]))

# KfW 2025 Tab. 4 rates without regional detail: PV and battery per house type × tenure.
PV_RATES = AxisTensor(GROUP_AXES, np.array([[0.34, 0.09], [0.09, 0.06]]))
BATTERY_RATES = AxisTensor(GROUP_AXES, np.array([[0.22, 0.02], [0.05, 0.02]]))
BKW_RATES = AxisTensor(GROUP_AXES, np.array([[0.06, 0.02], [0.05, 0.02]]))


def calibrated(name: str, unit: UnitLevel = BUILDING, dependency=None) -> CalibratedTechnology:
    if dependency is None:
        return CalibratedTechnology(name, unit, 0.16, (GROUP_MARGIN,))
    return CalibratedTechnology(name, unit, 0.16, (GROUP_MARGIN,), dependency)


def mfh_buildings(owner_share: float, n: int) -> UnitAttributes:
    return UnitAttributes({
        Axis.HOUSE_TYPE: one_hot(np.full(n, HouseType.MFH), 2),
        Axis.TENURE: np.tile([owner_share, 1 - owner_share], (n, 1)),
        Axis.MUNICIPALITY_TYPE: one_hot(np.full(n, MunicipalityType.RURAL), 4),
    })


def units_with_two_households_each(n_buildings: int) -> Units:
    buildings = mfh_buildings(0.5, n_buildings)
    building_index = np.repeat(np.arange(n_buildings), 2)
    tenure = one_hot(np.tile([0, 1], n_buildings), 2)
    households = UnitAttributes({
        Axis.HOUSE_TYPE: buildings.shares[Axis.HOUSE_TYPE][building_index],
        Axis.TENURE: tenure,
        Axis.MUNICIPALITY_TYPE: buildings.shares[Axis.MUNICIPALITY_TYPE][building_index],
    })
    return Units(buildings, households, building_index)


def rng_for(name: str) -> np.random.Generator:
    return np.random.default_rng(len(name))


def test_fixed_probability_replaces_the_calibrated_one_in_its_category():
    fixed = FixedProbability(Axis.HOUSE_TYPE, ((HouseType.EFH_ZFH, 1.0),))
    spec = CalibratedTechnology("heat_pump", BUILDING, 0.16, (GROUP_MARGIN,), fixed=fixed)
    units = UnitAttributes({
        Axis.HOUSE_TYPE: one_hot(np.array([HouseType.EFH_ZFH, HouseType.MFH]), 2),
        Axis.TENURE: np.tile([0.5, 0.5], (2, 1)),
    })

    probability = technology_probability(spec, units, rates={"heat_pump": PV_RATES}, parents={})

    assert probability.tolist() == pytest.approx([1.0, 0.075])


def test_fixed_probability_of_one_places_the_technology_in_every_unit_of_the_category():
    fixed = FixedProbability(Axis.HOUSE_TYPE, ((HouseType.MFH, 1.0),))
    spec = CalibratedTechnology("heat_pump", BUILDING, 0.16, (GROUP_MARGIN,), fixed=fixed)

    draws = distribute_technologies([spec], {"heat_pump": PV_RATES}, units_with_two_households_each(500),
                                    rng_for=rng_for)

    assert draws["heat_pump"].present.all()


def test_fixed_probability_needs_an_independent_technology():
    fixed = FixedProbability(Axis.HOUSE_TYPE, ((HouseType.MFH, 1.0),))

    with pytest.raises(ParameterError, match="fixed probability"):
        CalibratedTechnology("battery", BUILDING, 0.16, (GROUP_MARGIN,), Requires("pv"), fixed)


def test_owner_share_mixes_the_owner_and_tenant_rates():
    probability = unit_probability(PV_RATES, mfh_buildings(0.5, 1))

    assert probability[0] == pytest.approx(0.075)


def test_owner_building_gets_the_owner_cell():
    probability = unit_probability(PV_RATES, mfh_buildings(1.0, 1))

    assert probability[0] == pytest.approx(0.09)


def test_parents_are_ordered_before_their_dependents():
    specs = [calibrated("battery", dependency=Requires("pv")), calibrated("pv")]

    assert [spec.name for spec in distribution_order(specs)] == ["pv", "battery"]


def test_cyclic_dependencies_are_rejected():
    specs = [calibrated("a", dependency=Requires("b")), calibrated("b", dependency=Requires("a"))]

    with pytest.raises(ParameterError, match="Cyclic"):
        distribution_order(specs)


def test_unknown_parent_is_rejected():
    with pytest.raises(ParameterError, match="unknown"):
        distribution_order([calibrated("battery", dependency=Requires("pv"))])


def test_building_technology_cannot_depend_on_a_household_technology():
    specs = [calibrated("ev", HOUSEHOLD), calibrated("wallbox", dependency=Requires("ev"))]

    with pytest.raises(ParameterError, match="household"):
        distribution_order(specs)


def test_required_technology_is_only_drawn_where_its_prerequisite_is_present():
    specs = [calibrated("pv"), calibrated("battery", dependency=Requires("pv"))]
    rates = {"pv": PV_RATES, "battery": BATTERY_RATES}

    draws = distribute_technologies(specs, rates, units_with_two_households_each(20_000), rng_for=rng_for)

    assert not np.any(draws["battery"].present & ~draws["pv"].present)


def test_required_technology_keeps_its_unconditional_share():
    specs = [calibrated("pv"), calibrated("battery", dependency=Requires("pv"))]
    rates = {"pv": PV_RATES, "battery": BATTERY_RATES}

    draws = distribute_technologies(specs, rates, units_with_two_households_each(200_000), rng_for=rng_for)

    assert draws["battery"].present.mean() == pytest.approx(0.035, abs=4 * np.sqrt(0.035 / 200_000))


def test_fixed_count_places_exactly_that_many_units():
    specs = [calibrated("pv"), calibrated("battery", dependency=Requires("pv"))]
    rates = {"pv": PV_RATES, "battery": BATTERY_RATES}

    draws = distribute_technologies(specs, rates, units_with_two_households_each(1_000), rng_for=rng_for,
                                    counts={"pv": 100, "battery": 40})

    assert draws["pv"].present.sum() == 100 and draws["battery"].present.sum() == 40
    assert not np.any(draws["battery"].present & ~draws["pv"].present)


def test_technology_without_a_count_stays_a_bernoulli_draw():
    specs = [calibrated("pv"), calibrated("battery", dependency=Requires("pv"))]
    rates = {"pv": PV_RATES, "battery": BATTERY_RATES}
    units = units_with_two_households_each(1_000)

    with_count = distribute_technologies(specs, rates, units, rng_for=rng_for, counts={"pv": 100})
    without = distribute_technologies(specs, rates, units, rng_for=rng_for)

    assert with_count["pv"].present.sum() == 100
    assert with_count["battery"].present.sum() <= 100
    assert not np.array_equal(with_count["pv"].present, without["pv"].present)


def test_fixed_count_prefers_units_with_a_high_probability():
    probability = np.array([0.9] * 100 + [0.01] * 100)

    draw = draw_technology(calibrated("pv"), probability, {}, rng=np.random.default_rng(1), count=50)

    assert draw.present[:100].sum() >= 45


def test_fixed_count_is_capped_by_the_eligible_units():
    pv = Draw(np.array([True, True, False, False]), np.full(4, 0.5), BUILDING)
    spec = calibrated("battery", dependency=Requires("pv"))

    draw = draw_technology(spec, np.full(4, 0.2), {"pv": pv}, rng=np.random.default_rng(1), count=3)

    assert draw.present.tolist() == [True, True, False, False]


def test_fixed_count_of_zero_places_nothing():
    draw = draw_technology(calibrated("pv"), np.full(4, 0.5), {}, rng=np.random.default_rng(1), count=0)

    assert not draw.present.any()


def test_units_that_cannot_have_a_technology_never_get_it():
    allowed = np.arange(20_000) % 4 != 0

    draws = distribute_technologies([calibrated("pv")], {"pv": PV_RATES}, units_with_two_households_each(20_000),
                                    rng_for=rng_for, allowed={"pv": allowed})

    assert draws["pv"].present.any()
    assert not draws["pv"].present[~allowed].any()


def test_excluded_units_do_not_lower_the_calibrated_share():
    """A quarter of the buildings has no suitable roof; the others take their PV, the share stays 7.5 %."""
    n = 200_000
    allowed = np.arange(n) % 4 != 0

    draws = distribute_technologies([calibrated("pv")], {"pv": PV_RATES}, units_with_two_households_each(n),
                                    rng_for=rng_for, allowed={"pv": allowed})

    assert draws["pv"].present.mean() == pytest.approx(0.075, abs=4 * np.sqrt(0.075 / n))


def test_fixed_conditional_technology_follows_its_prerequisite():
    specs = [calibrated("heat_pump"), FixedConditionalTechnology("thermal_storage", BUILDING, "heat_pump", 1.0)]

    draws = distribute_technologies(specs, {"heat_pump": PV_RATES}, units_with_two_households_each(5_000),
                                    rng_for=rng_for)

    np.testing.assert_array_equal(draws["thermal_storage"].present, draws["heat_pump"].present)


def test_excluded_household_technology_never_meets_its_excluder():
    specs = [calibrated("pv"), calibrated("balcony_pv", HOUSEHOLD, ExcludedBy("pv"))]
    units = units_with_two_households_each(20_000)

    draws = distribute_technologies(specs, {"pv": PV_RATES, "balcony_pv": BKW_RATES}, units, rng_for=rng_for)

    assert not np.any(draws["balcony_pv"].present & draws["pv"].present[units.building_index])


def test_excluded_household_technology_keeps_its_unconditional_share():
    specs = [calibrated("pv"), calibrated("balcony_pv", HOUSEHOLD, ExcludedBy("pv"))]
    units = units_with_two_households_each(200_000)

    draws = distribute_technologies(specs, {"pv": PV_RATES, "balcony_pv": BKW_RATES}, units, rng_for=rng_for)

    expected = (0.05 + 0.02) / 2
    assert draws["balcony_pv"].present.mean() == pytest.approx(expected, abs=4 * np.sqrt(expected / 400_000))


def test_conditional_probability_above_one_raises():
    specs = [calibrated("pv"), calibrated("battery", dependency=Requires("pv"))]
    too_high = AxisTensor(GROUP_AXES, np.array([[0.5, 0.5], [0.5, 0.5]]))

    with pytest.raises(CalibrationError, match="battery"):
        distribute_technologies(specs, {"pv": PV_RATES, "battery": too_high}, units_with_two_households_each(10),
                                rng_for=rng_for)


def test_building_draw_is_repeated_for_its_households():
    draw = Draw(np.array([True, False]), np.array([0.3, 0.1]), BUILDING)

    assert draw.for_households(np.array([0, 0, 1])).present.tolist() == [True, True, False]
