"""Reads the KfW technology parameters, the construction-period shares, the DIN EN 12831 design temperatures
and the run configuration."""

from dataclasses import dataclass
from importlib import resources
from itertools import product
from pathlib import Path
from typing import Any, Callable, Mapping, TypeVar

import numpy as np
import pandas as pd
import yaml

from objecttypegenerator.adapters.mastr_derive import SURVEY_END
from objecttypegenerator.application.settings import HeatPumpSizing, HouseholdSettings, RunSettings, SizingSettings
from objecttypegenerator.domain.calibration import CalibrationSettings, Margin
from objecttypegenerator.domain.categories import Axis, ConstructionPeriod, HouseType, canonical_axes, key_of
from objecttypegenerator.domain.construction_years import YearBounds
from objecttypegenerator.domain.errors import ObjectTypeGeneratorError
from objecttypegenerator.domain.heat_load import DesignTemperatures, Ventilation
from objecttypegenerator.domain.sizing import BufferStorageRule, Distribution, Fixed, Uniform
from objecttypegenerator.domain.technologies import (
    CalibratedTechnology,
    Dependency,
    ExcludedBy,
    FixedConditionalTechnology,
    FixedProbability,
    Independent,
    Requires,
    TechnologySpec,
    UnitLevel,
)

PACKAGE_PREFIX = "package:"
PERCENT = 100.0
CONFIG_SECTION = "objecttypegenerator"

T = TypeVar("T")


class ParameterFileError(ObjectTypeGeneratorError):
    """A parameter or configuration file is malformed."""


@dataclass(frozen=True)
class DatabaseSettings:
    """Connection to the PostgreSQL/PostGIS database of the InfDB."""

    host: str
    port: int
    name: str
    user: str
    password: str


@dataclass(frozen=True)
class RunConfiguration:
    """Everything the composition root needs; ``database`` is ``None`` without a ``database`` section."""

    settings: RunSettings
    technologies_path: Path
    construction_period_shares_path: Path
    design_temperatures_path: Path
    zensus_directory: Path
    derived_directory: Path
    mastr_cutoff: pd.Timestamp
    input_schema: str
    heat_loss_schema: str
    output_schema: str
    database: DatabaseSettings | None


def load_technologies(path: Path) -> tuple[TechnologySpec, ...]:
    entries = _read_yaml(path).get("technologies") or {}
    try:
        return tuple(_technology(name, entry) for name, entry in entries.items())
    except (KeyError, TypeError, ValueError) as error:
        raise ParameterFileError(f"{path}: {error}") from error


def load_construction_period_shares(path: Path) -> dict[ConstructionPeriod, float]:
    shares = _read_yaml(path).get("shares") or {}
    try:
        return {period: float(shares[key_of(period)]) / PERCENT for period in ConstructionPeriod}
    except KeyError as error:
        raise ParameterFileError(f"{path}: missing share for {error}") from error


def load_design_temperatures(path: Path) -> DesignTemperatures:
    try:
        table = pd.read_csv(path, comment="#", dtype={"postcode": str})
        return DesignTemperatures(tuple(table["postcode"]),
                                  *(table[column].to_numpy(dtype=np.float64)
                                    for column in ("latitude", "longitude", "design_temperature_c")))
    except (OSError, KeyError, ValueError) as error:
        raise ParameterFileError(f"Cannot read design temperatures from {path}: {error}") from error


def load_run_configuration(path: Path) -> RunConfiguration:
    """Reads the tool section of ``config-objecttypegenerator.yml``; relative paths are relative to its folder."""
    section = _read_yaml(path).get(CONFIG_SECTION)
    if not isinstance(section, dict):
        raise ParameterFileError(f"{path}: section {CONFIG_SECTION!r} is missing")
    try:
        return _run_configuration(section, path.parent)
    except (KeyError, TypeError, ValueError) as error:
        raise ParameterFileError(f"{path}: {error}") from error


def resolve_path(value: str, base_directory: Path) -> Path:
    """``package:<path>`` points to the data files shipped with this package, e.g. ``package:kfw/kfw_2025.yaml``."""
    if value.startswith(PACKAGE_PREFIX):
        return Path(str(resources.files("objecttypegenerator") / "data" / value[len(PACKAGE_PREFIX):]))
    return (base_directory / value).resolve()


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ParameterFileError(f"Cannot read {path}: {error}") from error
    if not isinstance(content, dict):
        raise ParameterFileError(f"{path} does not contain a mapping")
    return content


def _technology(name: str, entry: Mapping[str, Any]) -> TechnologySpec:
    unit = UnitLevel(entry["unit"])
    if "conditional_probability" in entry:
        return FixedConditionalTechnology(name, unit, entry["requires"], entry["conditional_probability"] / PERCENT)
    margins = tuple(_margin(margin) for margin in entry["margins"])
    return CalibratedTechnology(name, unit, entry["all"] / PERCENT, margins, _dependency(entry),
                                _fixed_probability(entry.get("fixed_probability")))


def _fixed_probability(entry: Mapping[str, Any] | None) -> FixedProbability | None:
    """``{<axis>: {<category>: <percent>, ...}}`` with exactly one axis."""
    if entry is None:
        return None
    if len(entry) != 1:
        raise ValueError("fixed_probability takes exactly one axis")
    (axis_name, values), = entry.items()
    axis = Axis(axis_name)
    by_key = {key_of(category): category for category in axis.categories}
    unknown = set(values) - by_key.keys()
    if unknown:
        raise ValueError(f"fixed_probability: unknown {axis_name} categories {sorted(unknown)}")
    return FixedProbability(axis, tuple((int(by_key[key]), float(value) / PERCENT) for key, value in values.items()))


def _dependency(entry: Mapping[str, Any]) -> Dependency:
    if "requires" in entry and "excluded_by" in entry:
        raise ValueError("a technology can either require or be excluded by another one, not both")
    if "requires" in entry:
        return Requires(entry["requires"])
    if "excluded_by" in entry:
        return ExcludedBy(entry["excluded_by"])
    return Independent()


def _margin(entry: Mapping[str, Any]) -> Margin:
    """Nested ``values`` follow the listed axis order; the margin is stored in canonical axis order."""
    listed = tuple(Axis(axis) for axis in entry["axes"])
    axes = canonical_axes(listed)
    shares = np.zeros(tuple(axis.size for axis in axes))
    for categories in product(*(axis.categories for axis in listed)):
        value: Any = entry["values"]
        for category in categories:
            value = value[key_of(category)]
        by_axis = dict(zip(listed, categories, strict=True))
        shares[tuple(by_axis[axis] for axis in axes)] = float(value) / PERCENT
    return Margin(axes, shares, entry.get("source", ""))


def _run_configuration(section: Mapping[str, Any], base: Path) -> RunConfiguration:
    run, data = section["run"], section.get("data", {})
    return RunConfiguration(
        settings=_run_settings(section),
        technologies_path=resolve_path(run["technologies"], base),
        construction_period_shares_path=resolve_path(run["construction_period_shares"], base),
        design_temperatures_path=resolve_path(run["design_temperatures"], base),
        zensus_directory=resolve_path(run["zensus_directory"], base),
        derived_directory=resolve_path(run["derived_directory"], base),
        mastr_cutoff=pd.Timestamp(run.get("mastr_cutoff_date", SURVEY_END)),
        input_schema=data.get("input", {}).get("schema", "basedata"),
        heat_loss_schema=data.get("input", {}).get("heat_loss_schema", "ro_heat"),
        output_schema=data.get("output", {}).get("schema", "objecttypegenerator"),
        database=_database_settings(section.get("database")),
    )


def _database_settings(entry: Mapping[str, Any] | None) -> DatabaseSettings | None:
    if entry is None:
        return None
    return DatabaseSettings(host=str(entry["host"]), port=int(entry["port"]), name=str(entry["name"]),
                            user=str(entry["user"]), password=str(entry["password"]))


def _run_settings(section: Mapping[str, Any]) -> RunSettings:
    defaults = RunSettings()
    return RunSettings(
        seed=int(section["run"].get("seed", defaults.seed)),
        construction_years=_optional(section, "construction_years", lambda e: YearBounds(**e),
                                     default=defaults.construction_years),
        households=_optional(section, "households", lambda e: HouseholdSettings(**e), default=defaults.households),
        calibration=_optional(section, "calibration", lambda e: CalibrationSettings(**e),
                              default=defaults.calibration),
        sizing=_optional(section, "sizing", _sizing_settings, default=defaults.sizing),
    )


def _sizing_settings(entry: Mapping[str, Any]) -> SizingSettings:
    defaults = SizingSettings()
    return SizingSettings(
        pv_kwp=_optional(entry, "pv_kwp", lambda e: _by_house_type(e, _distribution), default=defaults.pv_kwp),
        battery_kwh_per_kwp=_optional(entry, "battery_kwh_per_kwp", _distribution,
                                      default=defaults.battery_kwh_per_kwp),
        pv_roof_usable_fraction=float(entry.get("pv_roof_usable_fraction", defaults.pv_roof_usable_fraction)),
        pv_kwp_per_m2=float(entry.get("pv_kwp_per_m2", defaults.pv_kwp_per_m2)),
        pv_size_classes_kwp=_optional(entry, "pv_size_classes_kwp", lambda e: tuple(float(v) for v in e),
                                      default=defaults.pv_size_classes_kwp),
        balcony_pv_kwp=_optional(entry, "balcony_pv_kwp", _distribution, default=defaults.balcony_pv_kwp),
        heat_pump=_optional(entry, "heat_pump", _heat_pump_sizing, default=defaults.heat_pump),
        thermal_storage=_optional(entry, "thermal_storage", lambda e: BufferStorageRule(**e),
                                  default=defaults.thermal_storage),
    )


def _heat_pump_sizing(entry: Mapping[str, Any]) -> HeatPumpSizing:
    defaults = HeatPumpSizing()
    return HeatPumpSizing(
        indoor_temperature_c=float(entry.get("indoor_temperature_c", defaults.indoor_temperature_c)),
        blocking_hours_per_day=float(entry.get("blocking_hours_per_day", defaults.blocking_hours_per_day)),
        ventilation=_optional(entry, "ventilation", lambda e: Ventilation(**e), default=defaults.ventilation),
    )


def _optional(entry: Mapping[str, Any], key: str, parse: Callable[[Any], T], *, default: T) -> T:
    return parse(entry[key]) if key in entry else default


def _by_house_type(entry: Mapping[str, Any], parse: Callable[[Any], T]) -> dict[HouseType, T]:
    return {house_type: parse(entry[key_of(house_type)]) for house_type in HouseType}


def _distribution(entry: Mapping[str, Any]) -> Distribution:
    if "uniform" in entry:
        low, high = entry["uniform"]
        return Uniform(float(low), float(high))
    if "fixed" in entry:
        return Fixed(float(entry["fixed"]))
    raise ValueError(f"Unknown distribution {dict(entry)}; use 'uniform: [low, high]' or 'fixed: value'")
