"""Reads the KfW technology parameters, the construction-period shares, the DIN/TS 12831-1 design temperatures, the
TABULA table and the run configuration."""

import re
from dataclasses import dataclass, field
from importlib import resources
from itertools import product
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence, TypeVar

import numpy as np
import pandas as pd
import yaml

from objecttypegenerator.adapters.mastr_derive import SURVEY_END
from objecttypegenerator.adapters.zensus_csv import load_census_tables
from objecttypegenerator.application.reference_data import ReferenceInputs
from objecttypegenerator.application.settings import (
    BuildingSettings,
    HeatPumpSizing,
    HouseholdSettings,
    RunSettings,
    SizingSettings,
)
from objecttypegenerator.domain.calibration import CalibrationSettings, Margin
from objecttypegenerator.domain.categories import Axis, ConstructionPeriod, HouseType, canonical_axes, key_of
from objecttypegenerator.domain.construction_years import YearBounds
from objecttypegenerator.domain.errors import ObjectTypeGeneratorError
from objecttypegenerator.domain.heat_load import DesignTemperatures, Ventilation
from objecttypegenerator.domain.refurbishment import RefurbishmentShares
from objecttypegenerator.domain.sizing import BufferStorageRule, Distribution, Fixed, Uniform
from objecttypegenerator.domain.supply_temperature import SupplyTemperatureRule
from objecttypegenerator.domain.tabula import Element, TabulaTable
from objecttypegenerator.domain.technologies import (
    CalibratedTechnology,
    Dependency,
    ExcludedBy,
    FixedConditionalTechnology,
    Independent,
    Requires,
    TechnologySpec,
    TechnologyTarget,
    UnitLevel,
)
from objecttypegenerator.domain.technology_parameters import PvPlane, ThermalStorageParameters
from objecttypegenerator.domain.tensors import AxisTensor

PACKAGE_PREFIX = "package:"
PERCENT = 100.0
CONFIG_SECTION = "objecttypegenerator"
AGS_PATTERN = r"\d{8}"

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


def package_file(relative_path: str) -> Path:
    """A data file shipped with the package, e.g. ``package_file("kfw/kfw_2025.yaml")``."""
    return Path(str(resources.files("objecttypegenerator") / "data" / relative_path))


@dataclass(frozen=True)
class ReferencePaths:
    """Files of the reference data; all but the Zensus directory default to the tables shipped with the package."""

    zensus_directory: Path
    technologies: Path = field(default_factory=lambda: package_file("kfw/kfw_2025.yaml"))
    construction_period_shares: Path = field(
        default_factory=lambda: package_file("kfw/construction_period_shares.yaml"))
    design_temperatures: Path = field(default_factory=lambda: package_file("din_ts_12831/design_temperatures.csv"))
    tabula: Path = field(default_factory=lambda: package_file("tabula/tabula_de.csv"))


@dataclass(frozen=True)
class RunConfiguration:
    """Everything a configuration file holds; ``database`` is ``None`` without a ``database`` section."""

    settings: RunSettings
    reference: ReferencePaths
    derived_directory: Path
    mastr_cutoff: pd.Timestamp
    input_schema: str
    database: DatabaseSettings | None


def load_reference_inputs(paths: ReferencePaths) -> ReferenceInputs:
    """Reads every reference table."""
    return ReferenceInputs(
        census=load_census_tables(paths.zensus_directory),
        technologies=load_technologies(paths.technologies),
        construction_period_shares=load_construction_period_shares(paths.construction_period_shares),
        design_temperatures=load_design_temperatures(paths.design_temperatures),
        tabula=load_tabula(paths.tabula),
    )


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


def load_tabula(path: Path) -> TabulaTable:
    """The TABULA table (``data/tabula/tabula_de.csv``, see ``source.txt`` there)."""
    names = [element.name.lower() for element in Element]
    try:
        table = pd.read_csv(path)
        return TabulaTable(
            archetype=tuple(table["archetype"].astype(str)),
            building_type=tuple(table["building_type"].astype(str)),
            first_year=table["first_year"].to_numpy(dtype=np.int64),
            last_year=table["last_year"].to_numpy(dtype=np.int64),
            variant=table["variant"].to_numpy(dtype=np.int64),
            u_value_w_per_m2k=table[[f"u_{name}_w_per_m2k" for name in names]].to_numpy(dtype=np.float64),
            area_m2=table[[f"area_{name}_m2" for name in names]].to_numpy(dtype=np.float64),
            g_value=table["g_value"].to_numpy(dtype=np.float64),
        )
    except (OSError, KeyError, ValueError) as error:
        raise ParameterFileError(f"Cannot read the TABULA table {path}: {error}") from error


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
        return package_file(value[len(PACKAGE_PREFIX):])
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
    margins = tuple(_margin(margin) for margin in entry["margins"])
    return CalibratedTechnology(name, unit, entry["all"] / PERCENT, margins, _dependency(entry))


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
    defaults = ReferencePaths(Path())
    return RunConfiguration(
        settings=_run_settings(section),
        reference=ReferencePaths(
            zensus_directory=resolve_path(run["zensus_directory"], base),
            technologies=_path(run, "technologies", base, default=defaults.technologies),
            construction_period_shares=_path(run, "construction_period_shares", base,
                                             default=defaults.construction_period_shares),
            design_temperatures=_path(run, "design_temperatures", base, default=defaults.design_temperatures),
            tabula=_path(run, "tabula", base, default=defaults.tabula),
        ),
        derived_directory=resolve_path(run["derived_directory"], base),
        mastr_cutoff=pd.Timestamp(run.get("mastr_cutoff_date", SURVEY_END)),
        input_schema=data.get("input", {}).get("schema", "basedata"),
        database=_database_settings(section.get("database")),
    )


def _path(entry: Mapping[str, Any], key: str, base: Path, *, default: Path) -> Path:
    return resolve_path(entry[key], base) if key in entry else default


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
        building=_optional(section, "building_description", _building_settings, default=defaults.building),
        conditional_technologies=_optional(section, "conditional_technologies", _conditional_technologies,
                                           default=defaults.conditional_technologies),
        technology_targets=_optional(section, "technology_targets", _technology_targets,
                                     default=defaults.technology_targets),
        technology_counts=_optional(section, "technology_counts", _technology_counts,
                                    default=defaults.technology_counts),
    )


def _building_settings(entry: Mapping[str, Any]) -> BuildingSettings:
    defaults = BuildingSettings()
    return BuildingSettings(
        indoor_temperature_c=float(entry.get("indoor_temperature_c", defaults.indoor_temperature_c)),
        ventilation=_optional(entry, "ventilation", lambda e: Ventilation(**e), default=defaults.ventilation),
        refurbishment=_optional(entry, "refurbishment_shares", _refurbishment_shares,
                                default=defaults.refurbishment),
        supply_temperature=_optional(entry, "supply_temperature", _supply_temperature_rule,
                                     default=defaults.supply_temperature),
        thermal_mass_class=str(entry.get("thermal_mass_class", defaults.thermal_mass_class)),
    )


def _refurbishment_shares(entry: Mapping[str, Any]) -> RefurbishmentShares:
    """Per construction period and element the shares of the variants 1, 2, 3."""
    return RefurbishmentShares(np.array([[entry[key_of(period)][element.name.lower()] for element in Element]
                                         for period in ConstructionPeriod], dtype=np.float64))


def _supply_temperature_rule(entry: Mapping[str, Any]) -> SupplyTemperatureRule:
    values = dict(entry)
    if "reduction_after_years" in values:
        values["reduction_after_years"] = tuple(int(year) for year in values["reduction_after_years"])
    return SupplyTemperatureRule(**values)


def _conditional_technologies(entry: Mapping[str, Any]) -> tuple[FixedConditionalTechnology, ...]:
    return tuple(FixedConditionalTechnology(name, UnitLevel(spec["unit"]), _prerequisites(spec["requires"]),
                                            _probability(spec["probability"]))
                 for name, spec in entry.items())


def _prerequisites(value: str | Sequence[str]) -> tuple[str, ...]:
    """One prerequisite, or a list of which at least one must be present."""
    return (value,) if isinstance(value, str) else tuple(value)


def _probability(value: float | Mapping[str, Any]) -> AxisTensor:
    """One probability (0–1) for every unit, or one per house type."""
    if isinstance(value, Mapping):
        by_house_type = _by_house_type(value, float)
        return AxisTensor((Axis.HOUSE_TYPE,), np.array([by_house_type[house_type] for house_type in HouseType]))
    return AxisTensor.constant(float(value))


def _technology_targets(entry: Mapping[str, Any]) -> dict[str, TechnologyTarget]:
    return {str(name): TechnologyTarget(total=None if target.get("total") is None else float(target["total"]),
                                        alpha=float(target.get("alpha", 0.0)))
            for name, target in entry.items()}


def _technology_counts(entry: Mapping[str, Any]) -> dict[str, dict[str, int]]:
    """Gemeinde keys must be quoted, since YAML reads 05374040 as a number."""
    invalid = [ags for ags in entry if not (isinstance(ags, str) and re.fullmatch(AGS_PATTERN, ags))]
    if invalid:
        raise ValueError(f"technology_counts needs quoted 8-digit Gemeindeschlüssel as keys, got {invalid}")
    return {ags: {str(name): int(units) for name, units in counts.items()} for ags, counts in entry.items()}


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
        battery_c_rate_per_h=float(entry.get("battery_c_rate_per_h", defaults.battery_c_rate_per_h)),
        balcony_pv_kwp=_optional(entry, "balcony_pv_kwp", _distribution, default=defaults.balcony_pv_kwp),
        balcony_pv_plane=_optional(entry, "balcony_pv_plane", lambda e: PvPlane(**e),
                                   default=defaults.balcony_pv_plane),
        heat_pump=_optional(entry, "heat_pump", _heat_pump_sizing, default=defaults.heat_pump),
        thermal_storage=_optional(entry, "thermal_storage", lambda e: BufferStorageRule(**e),
                                  default=defaults.thermal_storage),
        thermal_storage_parameters=_optional(entry, "thermal_storage_parameters",
                                             lambda e: ThermalStorageParameters(**e),
                                             default=defaults.thermal_storage_parameters),
    )


def _heat_pump_sizing(entry: Mapping[str, Any]) -> HeatPumpSizing:
    defaults = HeatPumpSizing()
    return HeatPumpSizing(
        blocking_hours_per_day=float(entry.get("blocking_hours_per_day", defaults.blocking_hours_per_day)),
        backup_heater_ratio=float(entry.get("backup_heater_ratio", defaults.backup_heater_ratio)),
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
