from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from objecttypegenerator.adapters.parameter_files import (
    DatabaseSettings,
    ParameterFileError,
    load_construction_period_shares,
    load_design_temperatures,
    load_run_configuration,
    load_tabula,
    load_technologies,
    package_file,
    resolve_path,
)
from objecttypegenerator.application.settings import BuildingSettings, RunSettings
from objecttypegenerator.domain.categories import Axis, ConstructionPeriod, HouseType, MunicipalityType, Tenure
from objecttypegenerator.domain.heat_load import Ventilation
from objecttypegenerator.domain.sizing import BufferStorageRule, Uniform
from objecttypegenerator.domain.supply_temperature import SupplyTemperatureRule
from objecttypegenerator.domain.technologies import (
    CalibratedTechnology,
    ExcludedBy,
    FixedConditionalTechnology,
    Requires,
    TechnologyTarget,
    UnitLevel,
)
from objecttypegenerator.domain.technology_parameters import PvPlane, ThermalStorageParameters

KFW_2025 = resolve_path("package:kfw/kfw_2025.yaml", Path.cwd())
CONFIG = Path(__file__).parents[2] / "configs" / "config-objecttypegenerator.yml"


@pytest.fixture(scope="module")
def technologies():
    return {spec.name: spec for spec in load_technologies(KFW_2025)}


def test_the_kfw_file_holds_the_five_surveyed_technologies(technologies):
    assert set(technologies) == {"pv", "battery", "heat_pump", "electric_vehicle", "balcony_pv"}


def test_pv_house_type_margin_matches_planning_table_t1(technologies):
    shares = technologies["pv"].margins[0].shares

    np.testing.assert_allclose(shares, [[0.34, 0.09], [0.09, 0.06]])


def test_battery_municipality_margin_matches_planning_table_t2(technologies):
    margin = technologies["battery"].margins[1]

    assert margin.shares[MunicipalityType.RURAL] == pytest.approx(0.18)


def test_heat_pump_uses_the_construction_period_margin(technologies):
    assert Axis.CONSTRUCTION_PERIOD in technologies["heat_pump"].axes


def test_battery_requires_pv(technologies):
    assert technologies["battery"].dependency == Requires("pv")


def test_balcony_pv_is_drawn_per_household_and_excluded_by_pv(technologies):
    spec = technologies["balcony_pv"]

    assert isinstance(spec, CalibratedTechnology) and (spec.unit, spec.dependency) == (
        UnitLevel.HOUSEHOLD, ExcludedBy("pv"))


def conditional_technologies(settings: RunSettings) -> dict[str, FixedConditionalTechnology]:
    return {spec.name: spec for spec in settings.conditional_technologies}


def test_the_run_configuration_gives_every_heat_pump_a_thermal_storage():
    spec = conditional_technologies(load_run_configuration(CONFIG).settings)["thermal_storage"]

    assert (spec.unit, spec.prerequisites) == (UnitLevel.BUILDING, ("heat_pump",))
    assert (spec.probability.axes, float(spec.probability.values)) == ((), 1.0)


def test_the_run_configuration_gives_hems_to_every_house_type_with_a_flexible_technology():
    spec = conditional_technologies(load_run_configuration(CONFIG).settings)["hems"]

    assert (spec.unit, spec.prerequisites) == (UnitLevel.BUILDING, ("battery", "thermal_storage", "electric_vehicle"))
    assert spec.probability.axes == (Axis.HOUSE_TYPE,)
    assert spec.probability.values[HouseType.EFH_ZFH] == 1.0 and spec.probability.values[HouseType.MFH] == 1.0


def test_the_conditional_technologies_of_the_run_configuration_are_the_defaults():
    configured = conditional_technologies(load_run_configuration(CONFIG).settings)
    defaults = conditional_technologies(RunSettings())

    assert configured.keys() == defaults.keys()
    for name, spec in configured.items():
        assert (spec.unit, spec.prerequisites, spec.axes) == (defaults[name].unit, defaults[name].prerequisites,
                                                              defaults[name].axes)
        np.testing.assert_array_equal(spec.probability.values, defaults[name].probability.values)


def test_a_conditional_technology_may_name_a_single_prerequisite(tmp_path):
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    config["objecttypegenerator"]["conditional_technologies"] = {
        "hems": {"unit": "building", "requires": "battery", "probability": {"efh_zfh": 0.5, "mfh": 0.25}}}
    path = tmp_path / "config.yml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")

    (spec,) = load_run_configuration(path).settings.conditional_technologies

    assert spec.prerequisites == ("battery",)
    np.testing.assert_array_equal(spec.probability.values, [0.5, 0.25])


def test_margin_values_follow_the_listed_axis_order(tmp_path):
    path = tmp_path / "kfw.yaml"
    path.write_text(
        "technologies:\n  pv:\n    unit: building\n    all: 10\n    margins:\n"
        "      - axes: [tenure, house_type]\n"
        "        values: {owner: {efh_zfh: 40, mfh: 30}, tenant: {efh_zfh: 20, mfh: 10}}\n",
        encoding="utf-8",
    )

    margin = load_technologies(path)[0].margins[0]

    assert margin.shares[HouseType.MFH, Tenure.OWNER] == pytest.approx(0.30)


def test_missing_category_is_reported(tmp_path):
    path = tmp_path / "kfw.yaml"
    path.write_text(
        "technologies:\n  pv:\n    unit: building\n    all: 10\n    margins:\n"
        "      - axes: [municipality_type]\n        values: {rural: 1, small_town: 2, medium_town: 3}\n",
        encoding="utf-8",
    )

    with pytest.raises(ParameterFileError, match="large_city"):
        load_technologies(path)


def test_construction_period_shares_are_fractions():
    shares = load_construction_period_shares(resolve_path("package:kfw/construction_period_shares.yaml", Path.cwd()))

    assert shares[ConstructionPeriod.FROM_2002] == pytest.approx(0.225)


def test_run_configuration_resolves_paths_relative_to_the_config_file():
    configuration = load_run_configuration(CONFIG)

    assert configuration.reference.zensus_directory == (CONFIG.parent / ".." / "additional-information").resolve()


def test_run_configuration_reads_the_pv_fallback():
    configuration = load_run_configuration(CONFIG)

    assert configuration.settings.sizing.pv_kwp[HouseType.MFH] == Uniform(5.0, 20.0)


def test_run_configuration_reads_the_heat_pump_sizing():
    configuration = load_run_configuration(CONFIG)

    assert configuration.settings.sizing.heat_pump.blocking_hours_per_day == 0
    assert configuration.settings.sizing.heat_pump.backup_heater_ratio == 1
    assert configuration.settings.sizing.thermal_storage == BufferStorageRule(
        litres_per_kw=20, litres_per_kw_and_blocking_hour=35)


def test_run_configuration_reads_the_technical_parameters():
    sizing = load_run_configuration(CONFIG).settings.sizing

    assert sizing.battery_c_rate_per_h == 0.5
    assert sizing.balcony_pv_plane == PvPlane(tilt_deg=90.0, azimuth_deg=180.0)
    assert sizing.thermal_storage_parameters == ThermalStorageParameters(
        temperature_spread_k=10.0, efficiency_ratio=0.99, standby_loss_base_w=12.0, standby_loss_volume_w=5.93)


def test_run_configuration_reads_the_building_description_rules():
    building = load_run_configuration(CONFIG).settings.building

    assert building.ventilation == Ventilation(
        air_change_per_hour=0.5, airtight_air_change_per_hour=0.25, airtight_from_year=1995,
        leaky_air_change_per_hour=1.0, leaky_before_year=1977, room_height_m=2.5)
    assert building.supply_temperature == SupplyTemperatureRule()
    np.testing.assert_array_equal(building.refurbishment.shares, BuildingSettings().refurbishment.shares)
    assert (building.indoor_temperature_c, building.thermal_mass_class) == (20.0, "medium")


def test_technology_targets_and_counts_are_read(tmp_path):
    content = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    content["objecttypegenerator"]["technology_targets"] = {"pv": {"total": 0.3, "alpha": 0.2}}
    content["objecttypegenerator"]["technology_counts"] = {"05374040": {"pv": 1200}}
    path = tmp_path / CONFIG.name
    path.write_text(yaml.safe_dump(content), encoding="utf-8")

    settings = load_run_configuration(path).settings

    assert settings.technology_targets == {"pv": TechnologyTarget(total=0.3, alpha=0.2)}
    assert settings.technology_counts == {"05374040": {"pv": 1200}}


def test_technology_counts_need_quoted_municipality_keys(tmp_path):
    text = CONFIG.read_text(encoding="utf-8").replace("technology_counts: {}", "technology_counts: {05374040: {pv: 1}}")
    path = tmp_path / CONFIG.name
    path.write_text(text, encoding="utf-8")

    with pytest.raises(ParameterFileError, match="quoted 8-digit"):
        load_run_configuration(path)


def test_tabula_table_without_a_column_is_refused(tmp_path):
    path = tmp_path / "tabula.csv"
    pd.read_csv(package_file("tabula/tabula_de.csv")).drop(columns="g_value").to_csv(path, index=False)

    with pytest.raises(ParameterFileError, match="g_value"):
        load_tabula(path)


def test_run_configuration_reads_the_database_connection():
    database = load_run_configuration(CONFIG).database

    assert isinstance(database, DatabaseSettings)
    assert (database.host, database.port, database.name) == ("localhost", 54330, "infdb")


def test_run_configuration_without_database_section_has_no_connection(tmp_path):
    content = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    del content["objecttypegenerator"]["database"]
    path = tmp_path / CONFIG.name
    path.write_text(yaml.safe_dump(content), encoding="utf-8")

    assert load_run_configuration(path).database is None


def test_design_temperatures_keep_the_leading_zeros_of_the_postcodes():
    temperatures = load_design_temperatures(load_run_configuration(CONFIG).reference.design_temperatures)

    assert temperatures.of_buildings(("01067", "52062"), np.full(2, np.nan), np.full(2, np.nan)).tolist() == [
        -12.3, -7.1]
