"""Settings of a generation run, independent of where they are read from."""

from dataclasses import dataclass, field
from typing import Mapping

import numpy as np

from objecttypegenerator.domain.calibration import CalibrationSettings
from objecttypegenerator.domain.categories import Axis, ConstructionPeriod, HouseType
from objecttypegenerator.domain.construction_years import YearBounds
from objecttypegenerator.domain.errors import ParameterError
from objecttypegenerator.domain.heat_load import Ventilation
from objecttypegenerator.domain.refurbishment import RefurbishmentShares
from objecttypegenerator.domain.sizing import (
    PV_SIZE_CLASS_EDGES_KWP,
    BufferStorageRule,
    Distribution,
    Fixed,
    Uniform,
)
from objecttypegenerator.domain.supply_temperature import SupplyTemperatureRule
from objecttypegenerator.domain.technologies import FixedConditionalTechnology, TechnologyTarget, UnitLevel
from objecttypegenerator.domain.technology_parameters import PvPlane, ThermalStorageParameters
from objecttypegenerator.domain.tensors import AxisTensor

THERMAL_MASS_CLASSES = ("very light", "light", "medium", "heavy", "very heavy")  # DIN EN ISO 13790, table 12

# Shares of the TABULA variants .001, .002, .003 of wall, roof, floor and window per construction period. Assumptions
# until calibrated against published refurbishment rates of the German stock.
ASSUMED_REFURBISHMENT_SHARES = {
    ConstructionPeriod.UNTIL_1978: ((0.60, 0.35, 0.05), (0.35, 0.55, 0.10), (0.80, 0.18, 0.02), (0.15, 0.75, 0.10)),
    ConstructionPeriod.Y1979_1994: ((0.85, 0.13, 0.02), (0.65, 0.30, 0.05), (0.95, 0.05, 0.00), (0.40, 0.55, 0.05)),
    ConstructionPeriod.Y1995_2001: ((0.97, 0.03, 0.00), (0.95, 0.05, 0.00), (1.00, 0.00, 0.00), (0.85, 0.15, 0.00)),
    ConstructionPeriod.FROM_2002: ((1.00, 0.00, 0.00), (1.00, 0.00, 0.00), (1.00, 0.00, 0.00), (1.00, 0.00, 0.00)),
}


# Technologies the KfW does not survey (PLANNING.md, sections 6 and 9). Assumptions until survey data arrive (AP 2.3):
# every heat pump comes with a thermal storage; every building with a battery, a thermal storage or an electric vehicle
# has an energy management system (HEMS), set per house type.
ASSUMED_CONDITIONAL_TECHNOLOGIES = (
    FixedConditionalTechnology("thermal_storage", UnitLevel.BUILDING, ("heat_pump",), AxisTensor.constant(1.0)),
    FixedConditionalTechnology("hems", UnitLevel.BUILDING, ("battery", "thermal_storage", "electric_vehicle"),
                               AxisTensor((Axis.HOUSE_TYPE,), np.array([1.0, 1.0]))),
)


@dataclass(frozen=True)
class HouseholdSettings:
    max_mean_household_size: float = 6.0
    min_households_for_municipality: int = 50


@dataclass(frozen=True)
class BuildingSettings:
    """Rules of the building description (D17): the design heat load after DIN EN 12831-1, section 8, with
    θ_int = 20 °C for dwellings (table B.14, DIN/TS 12831-1 table 32), the refurbishment state of the stock, the
    supply temperature and the mass class of the 5R1C zone (tsib uses ``medium`` throughout)."""

    indoor_temperature_c: float = 20.0
    ventilation: Ventilation = field(default_factory=Ventilation)
    refurbishment: RefurbishmentShares = field(
        default_factory=lambda: RefurbishmentShares(np.array([ASSUMED_REFURBISHMENT_SHARES[period]
                                                              for period in ConstructionPeriod]))
    )
    supply_temperature: SupplyTemperatureRule = field(default_factory=SupplyTemperatureRule)
    thermal_mass_class: str = "medium"

    def __post_init__(self) -> None:
        if self.thermal_mass_class not in THERMAL_MASS_CLASSES:
            raise ParameterError(f"thermal_mass_class must be one of {THERMAL_MASS_CLASSES}")


@dataclass(frozen=True)
class HeatPumpSizing:
    """The heat pump covers the design heat load, hot water and the utility's daily blocking hours (VDI 4645,
    equation 5); beside it an electric backup heater of ``backup_heater_ratio`` times the design heat load."""

    blocking_hours_per_day: float = 0.0
    # The dispatch holds the comfort floor at any outdoor temperature: below the design temperature, or with the
    # setpoint above the design's indoor temperature, the heat pump alone falls short (simuflex D34).
    backup_heater_ratio: float = 1.0

    def __post_init__(self) -> None:
        if not 0 <= self.blocking_hours_per_day < 24:
            raise ValueError("blocking_hours_per_day must lie in [0, 24)")
        if not (np.isfinite(self.backup_heater_ratio) and self.backup_heater_ratio >= 0):
            raise ValueError("backup_heater_ratio must be finite and not negative")


@dataclass(frozen=True)
class SizingSettings:
    """Size distributions, MaStR-derived quantiles replacing the fallbacks where available, and the technical
    parameters that follow from the sizes: the C-rate of the batteries (1/h), the plane of balcony PV and the
    parameters of the thermal storage."""

    pv_kwp: Mapping[HouseType, Distribution] = field(
        default_factory=lambda: {HouseType.EFH_ZFH: Uniform(3.0, 10.0), HouseType.MFH: Uniform(5.0, 20.0)}
    )
    # Roof PV potential of a building = area of its LOD2 roof surfaces · usable_fraction · kwp_per_m2. Where a
    # building has roof surfaces, the systems are fitted to the roofs by size class (``fit_to_roofs``).
    pv_roof_usable_fraction: float = 0.4
    pv_kwp_per_m2: float = 0.205
    pv_size_classes_kwp: tuple[float, ...] = PV_SIZE_CLASS_EDGES_KWP
    battery_kwh_per_kwp: Distribution = field(default_factory=lambda: Fixed(1.0))
    battery_c_rate_per_h: float = 0.5
    balcony_pv_kwp: Distribution = field(default_factory=lambda: Fixed(0.8))
    # Balcony PV hangs at the railing; the data hold no orientation, so it is taken vertical and facing south.
    balcony_pv_plane: PvPlane = field(default_factory=lambda: PvPlane(tilt_deg=90.0, azimuth_deg=180.0))
    heat_pump: HeatPumpSizing = field(default_factory=HeatPumpSizing)
    thermal_storage: BufferStorageRule = field(default_factory=BufferStorageRule)
    thermal_storage_parameters: ThermalStorageParameters = field(default_factory=ThermalStorageParameters)

    def __post_init__(self) -> None:
        if not self.battery_c_rate_per_h > 0:
            raise ParameterError("battery_c_rate_per_h must be positive")


@dataclass(frozen=True)
class RunSettings:
    """Settings of a generation run; ``conditional_technologies`` are the technologies without KfW shares, present with
    a set probability given their prerequisites, ``technology_targets`` set Hochlauf targets per calibrated technology,
    ``technology_counts`` the units placed per Gemeinde and technology."""

    seed: int = 42
    construction_years: YearBounds = field(default_factory=lambda: YearBounds(1860, 2022))
    households: HouseholdSettings = field(default_factory=HouseholdSettings)
    calibration: CalibrationSettings = field(default_factory=CalibrationSettings)
    sizing: SizingSettings = field(default_factory=SizingSettings)
    building: BuildingSettings = field(default_factory=BuildingSettings)
    conditional_technologies: tuple[FixedConditionalTechnology, ...] = ASSUMED_CONDITIONAL_TECHNOLOGIES
    technology_targets: Mapping[str, TechnologyTarget] = field(default_factory=dict)
    technology_counts: Mapping[str, Mapping[str, int]] = field(default_factory=dict)  # Gemeinde → technology → units
