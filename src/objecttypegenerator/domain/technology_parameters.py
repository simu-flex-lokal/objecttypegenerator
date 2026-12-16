"""Technical parameters that follow from the size of a technology: the power of a battery, the heat a thermal storage
holds, its standby loss and efficiency, the plane of PV modules, and the backup heater beside a heat pump. Each is NaN
where the size is NaN, i.e. where the technology is absent."""

from dataclasses import dataclass

import numpy as np

from objecttypegenerator.domain.arrays import FloatArray
from objecttypegenerator.domain.errors import ParameterError

#: Heat of water per litre and kelvin, kWh/(l·K): c_w = 1.163 Wh/(l·K) (VDI 4645).
WATER_KWH_PER_L_K = 1.163e-3
W_PER_KW = 1000.0
#: The exponent of the volume in the standby loss S = a + b·V^0.4 of Regulation (EU) No 812/2013, annex II.
STANDBY_VOLUME_EXPONENT = 0.4
MAX_TILT_DEG = 180.0
FULL_CIRCLE_DEG = 360.0


def backup_heater_kw(heat_pump_kw: FloatArray, design_heat_load_kw: FloatArray, ratio: float) -> FloatArray:
    """The power of the electric backup heater beside a heat pump, kW of heat at one kW of electricity: ``ratio`` times
    the design heat load where the heat pump is sized; NaN where it is not."""
    return np.where(np.isfinite(heat_pump_kw), ratio * design_heat_load_kw, np.nan)


@dataclass(frozen=True)
class ThermalStorageParameters:
    """The thermal storage as the dispatch sees it: the usable temperature spread of its water (K), its efficiency per
    direction, charging and discharging each, and its standby loss S = a + b·V^0.4 (W, V in litres)."""

    temperature_spread_k: float = 10.0
    # Lossless, cycling the storage would cost nothing, and within an interval of constant price every schedule of it
    # would be optimal: the dispatch would return an arbitrary one, the same kind in every building.
    efficiency_ratio: float = 0.99
    # a and b of the limit of energy label class B for hot water storage tanks, Regulation (EU) No 812/2013, annex II.
    standby_loss_base_w: float = 12.0
    standby_loss_volume_w: float = 5.93

    def __post_init__(self) -> None:
        problems = []
        if not self.temperature_spread_k > 0:
            problems.append("temperature_spread_k must be positive")
        if not 0 < self.efficiency_ratio <= 1:
            problems.append("efficiency_ratio must lie in (0, 1]")
        if self.standby_loss_base_w < 0 or self.standby_loss_volume_w < 0:
            problems.append("the standby loss coefficients must not be negative")
        if problems:
            raise ParameterError("; ".join(problems))


@dataclass(frozen=True)
class PvPlane:
    """The plane of PV modules: tilt from the horizontal (0 = facing up, 90 = vertical) and azimuth clockwise from
    north (180 = south), in degrees."""

    tilt_deg: float
    azimuth_deg: float

    def __post_init__(self) -> None:
        problems = []
        if not 0 <= self.tilt_deg <= MAX_TILT_DEG:
            problems.append(f"tilt_deg {self.tilt_deg} is not in [0, {MAX_TILT_DEG:g}]")
        if not 0 <= self.azimuth_deg < FULL_CIRCLE_DEG:
            problems.append(f"azimuth_deg {self.azimuth_deg} is not in [0, {FULL_CIRCLE_DEG:g})")
        if problems:
            raise ParameterError("; ".join(problems))


def battery_power_kw(capacity_kwh: FloatArray, c_rate_per_h: float) -> FloatArray:
    """The charge and discharge power of batteries of ``capacity_kwh`` (kW) at ``c_rate_per_h`` (1/h)."""
    return c_rate_per_h * capacity_kwh


def thermal_storage_capacity_kwh(volume_l: FloatArray, parameters: ThermalStorageParameters) -> FloatArray:
    """The heat thermal storages of ``volume_l`` litres hold over their temperature spread (kWh)."""
    return volume_l * WATER_KWH_PER_L_K * parameters.temperature_spread_k


def thermal_storage_standby_loss_kw(volume_l: FloatArray, parameters: ThermalStorageParameters) -> FloatArray:
    """The constant standby loss of thermal storages of ``volume_l`` litres (kW)."""
    volume_term = np.power(volume_l, STANDBY_VOLUME_EXPONENT)
    return (parameters.standby_loss_base_w + parameters.standby_loss_volume_w * volume_term) / W_PER_KW


def where_sized(size: FloatArray, value: float) -> FloatArray:
    """``value`` where ``size`` is known, NaN where the technology is absent."""
    return np.where(np.isfinite(size), value, np.nan)
