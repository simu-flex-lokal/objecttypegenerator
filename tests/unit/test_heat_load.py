import numpy as np
import pytest

from objekttypegenerator.domain.errors import InputValidationError
from objekttypegenerator.domain.heat_load import (
    DesignTemperatures,
    Ventilation,
    design_heat_load_kw,
    heated_areas_m2,
)

LOCATIONS = DesignTemperatures(np.array([50.78, 54.32]), np.array([6.09, 10.12]), np.array([-12.0, -10.0]))


def test_ventilation_heat_loss_of_100_square_metres():
    """ρ·c_p · n · A · h = 1.2 · 1006 J/(m³K) · 0.6 1/h · 100 m² · 2.5 m / 3600 s/h ≈ 50.3 W/K."""
    loss = Ventilation(air_change_per_hour=0.6, room_height_m=2.5).heat_loss_w_per_k(np.array([100.0]))

    assert loss[0] == pytest.approx(50.3, abs=0.1)


def test_design_heat_load_is_the_heat_loss_times_the_temperature_difference():
    load = design_heat_load_kw(np.array([200.0]), np.array([50.0]), np.array([32.0]))

    assert load[0] == pytest.approx(8.0)


def test_unknown_transmission_heat_loss_gives_no_heat_load():
    assert np.isnan(design_heat_load_kw(np.array([np.nan]), np.array([50.0]), np.array([32.0]))[0])


def test_design_temperature_of_the_nearest_reference_location():
    temperatures = LOCATIONS.nearest(np.array([50.9, 54.0]), np.array([6.2, 9.8]))

    assert temperatures.tolist() == [-12.0, -10.0]


def test_buildings_far_from_every_reference_location_are_rejected():
    with pytest.raises(InputValidationError):
        LOCATIONS.nearest(np.array([40.0]), np.array([6.0]))


def test_heated_area_is_households_times_the_dwelling_area_of_the_cell():
    assert heated_areas_m2(np.array([2]), np.array([80.0])).tolist() == [160.0]


def test_buildings_without_cell_value_get_the_household_weighted_mean_dwelling_area():
    areas = heated_areas_m2(np.array([1, 3, 2]), np.array([120.0, 60.0, np.nan]))

    assert areas[2] == pytest.approx(2 * (120 + 3 * 60) / 4)


def test_heated_area_is_unknown_without_any_cell_value():
    assert np.isnan(heated_areas_m2(np.array([1, 2]), np.array([np.nan, np.nan]))).all()
