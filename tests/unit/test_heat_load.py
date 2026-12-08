import numpy as np
import pytest

from objecttypegenerator.domain.errors import InputValidationError
from objecttypegenerator.domain.heat_load import (
    DesignTemperatures,
    Ventilation,
    design_heat_load_kw,
    heated_areas_m2,
)

LOCATIONS = DesignTemperatures(("52062", "24103", "82475"), np.array([50.78, 54.32, np.nan]),
                               np.array([6.09, 10.12, np.nan]), np.array([-7.1, -9.9, -19.2]))


def test_ventilation_heat_loss_of_100_square_metres():
    """ρ·c_p · n · A · h = 0.34 Wh/(m³K) · 0.5 1/h · 100 m² · 2.5 m = 42.5 W/K."""
    loss = Ventilation().heat_loss_w_per_k(np.array([100.0]), np.array([1980]), np.array([np.nan]))

    assert loss[0] == pytest.approx(42.5)


def test_air_change_follows_the_construction_year_classes_of_table_b12():
    rates = Ventilation().air_changes_per_hour(np.array([1976, 1977, 1994, 1995, 2020]), np.full(5, np.nan))

    assert rates.tolist() == [1.0, 0.5, 0.5, 0.25, 0.25]


def test_windows_replaced_from_1995_on_make_an_old_building_airtight():
    rates = Ventilation().air_changes_per_hour(np.array([1900, 1900, 1985]), np.array([1994.0, 1995.0, 2010.0]))

    assert rates.tolist() == [1.0, 0.25, 0.25]


def test_design_heat_load_is_the_heat_loss_times_the_temperature_difference():
    load = design_heat_load_kw(np.array([200.0]), np.array([50.0]), np.array([32.0]))

    assert load[0] == pytest.approx(8.0)


def test_unknown_transmission_heat_loss_gives_no_heat_load():
    assert np.isnan(design_heat_load_kw(np.array([np.nan]), np.array([50.0]), np.array([32.0]))[0])


def test_design_temperature_of_the_postcode_wins_over_the_location():
    temperatures = LOCATIONS.of_buildings(("24103", "82475"), np.array([50.9, 50.9]), np.array([6.2, 6.2]))

    assert temperatures.tolist() == [-9.9, -19.2]


def test_buildings_without_listed_postcode_get_the_nearest_postcode_location():
    temperatures = LOCATIONS.of_buildings(("", "99999"), np.array([50.9, 54.0]), np.array([6.2, 9.8]))

    assert temperatures.tolist() == [-7.1, -9.9]


def test_buildings_without_listed_postcode_far_from_every_postcode_location_are_rejected():
    with pytest.raises(InputValidationError):
        LOCATIONS.of_buildings(("",), np.array([40.0]), np.array([6.0]))


def test_heated_area_is_households_times_the_dwelling_area_of_the_cell():
    assert heated_areas_m2(np.array([2]), np.array([80.0])).tolist() == [160.0]


def test_buildings_without_cell_value_get_the_household_weighted_mean_dwelling_area():
    areas = heated_areas_m2(np.array([1, 3, 2]), np.array([120.0, 60.0, np.nan]))

    assert areas[2] == pytest.approx(2 * (120 + 3 * 60) / 4)


def test_heated_area_is_unknown_without_any_cell_value():
    assert np.isnan(heated_areas_m2(np.array([1, 2]), np.array([np.nan, np.nan]))).all()
