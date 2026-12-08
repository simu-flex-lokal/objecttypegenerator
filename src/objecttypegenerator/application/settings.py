"""Settings of a generation run, independent of where they are read from."""

from dataclasses import dataclass, field
from typing import Mapping

from objecttypegenerator.domain.calibration import CalibrationSettings
from objecttypegenerator.domain.categories import HouseType
from objecttypegenerator.domain.construction_years import YearBounds
from objecttypegenerator.domain.heat_load import Ventilation
from objecttypegenerator.domain.sizing import (
    PV_SIZE_CLASS_EDGES_KWP,
    BufferStorageRule,
    Distribution,
    Fixed,
    Uniform,
)


@dataclass(frozen=True)
class HouseholdSettings:
    max_mean_household_size: float = 6.0
    min_households_for_municipality: int = 50


@dataclass(frozen=True)
class HeatPumpSizing:
    """Design heat load after DIN EN 12831-1, section 8; θ_int = 20 °C for dwellings (table B.14, DIN/TS 12831-1
    table 32). The heat pump also covers hot water and the utility's daily blocking hours (VDI 4645, equation 5)."""

    indoor_temperature_c: float = 20.0
    blocking_hours_per_day: float = 0.0
    ventilation: Ventilation = field(default_factory=Ventilation)

    def __post_init__(self) -> None:
        if not 0 <= self.blocking_hours_per_day < 24:
            raise ValueError("blocking_hours_per_day must lie in [0, 24)")


@dataclass(frozen=True)
class SizingSettings:
    """Size distributions; MaStR-derived quantiles replace the fallbacks where available."""

    pv_kwp: Mapping[HouseType, Distribution] = field(
        default_factory=lambda: {HouseType.EFH_ZFH: Uniform(3.0, 10.0), HouseType.MFH: Uniform(5.0, 20.0)}
    )
    # Roof PV potential of a building = roof_area_m2 · usable_fraction · kwp_per_m2. Where a roof area is given
    # (input column ``roof_area_m2``), the systems are fitted to the roofs by size class (``fit_to_roofs``).
    pv_roof_usable_fraction: float = 0.4
    pv_kwp_per_m2: float = 0.205
    pv_size_classes_kwp: tuple[float, ...] = PV_SIZE_CLASS_EDGES_KWP
    battery_kwh_per_kwp: Distribution = field(default_factory=lambda: Fixed(1.0))
    balcony_pv_kwp: Distribution = field(default_factory=lambda: Fixed(0.8))
    heat_pump: HeatPumpSizing = field(default_factory=HeatPumpSizing)
    thermal_storage: BufferStorageRule = field(default_factory=BufferStorageRule)


@dataclass(frozen=True)
class RunSettings:
    seed: int = 42
    construction_years: YearBounds = field(default_factory=lambda: YearBounds(1860, 2022))
    households: HouseholdSettings = field(default_factory=HouseholdSettings)
    calibration: CalibrationSettings = field(default_factory=CalibrationSettings)
    sizing: SizingSettings = field(default_factory=SizingSettings)
    technology_counts: Mapping[str, Mapping[str, int]] = field(default_factory=dict)  # Gemeinde → technology → units
