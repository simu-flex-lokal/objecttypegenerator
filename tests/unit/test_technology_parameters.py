import numpy as np
import pytest

from objecttypegenerator.domain.errors import ParameterError
from objecttypegenerator.domain.technology_parameters import (
    PvPlane,
    ThermalStorageParameters,
    backup_heater_kw,
    battery_power_kw,
    thermal_storage_capacity_kwh,
    thermal_storage_standby_loss_kw,
    where_sized,
)

PARAMETERS = ThermalStorageParameters()


def test_battery_power_is_the_c_rate_times_the_capacity():
    np.testing.assert_allclose(battery_power_kw(np.array([10.0, np.nan]), 0.5), [5.0, np.nan])


def test_thermal_storage_holds_the_heat_of_its_water_over_the_temperature_spread():
    """1024 l · 1.163 Wh/(l·K) · 10 K = 11.90912 kWh."""
    np.testing.assert_allclose(thermal_storage_capacity_kwh(np.array([1024.0, np.nan]), PARAMETERS),
                               [11.90912, np.nan])


def test_standby_loss_is_the_class_b_limit_of_regulation_812_2013():
    """S = 12 + 5.93 · V^0.4 W: 1024^0.4 = 16 gives 106.88 W, 32^0.4 = 4 gives 35.72 W."""
    np.testing.assert_allclose(thermal_storage_standby_loss_kw(np.array([1024.0, 32.0, np.nan]), PARAMETERS),
                               [0.10688, 0.03572, np.nan])


def test_the_backup_heater_is_the_ratio_times_the_design_heat_load_where_a_heat_pump_is_sized():
    heat_pump_kw, design_heat_load_kw = np.array([10.0, np.nan, 8.0]), np.array([9.0, 7.0, 6.0])
    np.testing.assert_allclose(backup_heater_kw(heat_pump_kw, design_heat_load_kw, 1.0), [9.0, np.nan, 6.0])
    np.testing.assert_allclose(backup_heater_kw(heat_pump_kw, design_heat_load_kw, 0.5), [4.5, np.nan, 3.0])


def test_a_parameter_without_formula_is_set_where_the_technology_is_sized():
    np.testing.assert_array_equal(where_sized(np.array([3.0, np.nan]), 0.99), [0.99, np.nan])


def test_thermal_storage_parameters_list_every_problem():
    with pytest.raises(ParameterError, match="temperature_spread_k.*efficiency_ratio.*standby"):
        ThermalStorageParameters(temperature_spread_k=0.0, efficiency_ratio=1.2, standby_loss_base_w=-1.0)


def test_a_pv_plane_lies_within_tilt_and_azimuth_range():
    with pytest.raises(ParameterError, match=r"tilt_deg 190.0 is not in \[0, 180\]; azimuth_deg 360.0"):
        PvPlane(tilt_deg=190.0, azimuth_deg=360.0)
