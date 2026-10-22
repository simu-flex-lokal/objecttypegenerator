import numpy as np
import pytest

from objecttypegenerator.domain.hot_water import hot_water_demand


def test_one_and_two_family_houses_use_the_simplified_procedure():
    """VDI 4645, 9.5.2: 2 · 1.45 kWh per person and day; storage 2 · 25 l per person at 60 °C."""
    demand = hot_water_demand(np.array([2, 1, 3]), np.array([0, 1, 1]), buildings=2)

    assert demand.daily_kwh == pytest.approx([2 * 1.45 * 2, 2 * 1.45 * 4])
    assert demand.storage_litres == pytest.approx([100.0, 200.0])


def test_buildings_with_more_than_two_households_use_tapping_profiles():
    """VDI 4645, 9.5.1: J2 for one person, J3 otherwise, plus 1 kWh line losses per dwelling and day."""
    demand = hot_water_demand(np.array([1, 2, 4]), np.zeros(3, dtype=int), buildings=1)

    assert demand.daily_kwh[0] == pytest.approx(2.1 + 2 * 5.845 + 3 * 1.0)


def test_detailed_storage_holds_the_peak_hour_with_mixing_allowance():
    """VDI 4645, annex K per dwelling: 2.24 kWh / (1.163 Wh/(l K) · 50 K) plus 1/24 kWh / (1.163 · 5 K), × 1.15."""
    demand = hot_water_demand(np.full(3, 2), np.zeros(3, dtype=int), buildings=1)

    per_dwelling = 1.15 * (2240 / (1.163 * 50) + 1000 / 24 / (1.163 * 5))
    assert demand.storage_litres[0] == pytest.approx(3 * per_dwelling)


def test_more_than_ten_persons_need_the_detailed_procedure():
    demand = hot_water_demand(np.array([6, 5]), np.zeros(2, dtype=int), buildings=1)

    assert demand.daily_kwh[0] == pytest.approx(2 * (5.845 + 1.0))


def test_buildings_without_households_need_no_hot_water():
    demand = hot_water_demand(np.array([2]), np.array([1]), buildings=2)

    assert demand.daily_kwh[0] == 0 and demand.storage_litres[0] == 0
