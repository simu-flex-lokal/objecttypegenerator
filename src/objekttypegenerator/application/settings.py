"""Settings of a generation run, independent of where they are read from."""

from dataclasses import dataclass, field
from typing import Mapping

from objekttypegenerator.domain.calibration import CalibrationSettings
from objekttypegenerator.domain.categories import HouseType
from objekttypegenerator.domain.construction_years import YearBounds
from objekttypegenerator.domain.heat_load import Ventilation
from objekttypegenerator.domain.sizing import Distribution, Fixed, ThermalStorageRule, Uniform


@dataclass(frozen=True)
class HouseholdSettings:
    max_mean_household_size: float = 6.0
    min_households_for_municipality: int = 50


@dataclass(frozen=True)
class HeatPumpSizing:
    """Design heat load after DIN EN 12831; θ_i = 20 °C is an open point (PLANNING.md, section 5)."""

    indoor_temperature_c: float = 20.0
    ventilation: Ventilation = field(default_factory=Ventilation)


@dataclass(frozen=True)
class SizingSettings:
    """Size distributions; MaStR-derived quantiles replace the fallbacks where available."""

    pv_kwp: Mapping[HouseType, Distribution] = field(
        default_factory=lambda: {HouseType.EFH_ZFH: Uniform(3.0, 10.0), HouseType.MFH: Uniform(5.0, 20.0)}
    )
    battery_kwh_per_kwp: Distribution = field(default_factory=lambda: Fixed(1.0))
    balcony_pv_kwp: Distribution = field(default_factory=lambda: Fixed(0.8))
    heat_pump: HeatPumpSizing = field(default_factory=HeatPumpSizing)
    thermal_storage: ThermalStorageRule = field(default_factory=lambda: ThermalStorageRule(25.0, 50.0))


@dataclass(frozen=True)
class RunSettings:
    seed: int = 42
    construction_years: YearBounds = field(default_factory=lambda: YearBounds(1860, 2022))
    households: HouseholdSettings = field(default_factory=HouseholdSettings)
    calibration: CalibrationSettings = field(default_factory=CalibrationSettings)
    sizing: SizingSettings = field(default_factory=SizingSettings)
