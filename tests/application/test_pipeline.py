from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from objecttypegenerator.adapters.parameter_files import package_file
from objecttypegenerator.application.input_schema import parse_buildings
from objecttypegenerator.application.pipeline import run_generation
from objecttypegenerator.application.settings import RunSettings
from objecttypegenerator.domain.errors import InputValidationError
from objecttypegenerator.domain.hot_water import hot_water_demand
from objecttypegenerator.domain.tabula import SUBSTITUTE_TYPES
from objecttypegenerator.domain.technologies import TechnologyTarget
from objecttypegenerator.domain.technology_parameters import PvPlane
from tests.application.synthetic import LARGE_CITY, RURAL, synthetic_buildings, synthetic_reference, synthetic_surfaces

SETTINGS = RunSettings()
HEIDE_DESIGN_TEMPERATURE_C = -8.8  # DIN/TS 12831-1 for postcode 25746 of the synthetic buildings


def generate(buildings, reference, settings=SETTINGS):
    return run_generation(buildings, reference, settings, surfaces=synthetic_surfaces(buildings))


@pytest.fixture(scope="module")
def reference():
    return synthetic_reference(SETTINGS)


@pytest.fixture(scope="module")
def buildings():
    return synthetic_buildings(1_000, (RURAL, LARGE_CITY))


@pytest.fixture(scope="module")
def result(reference, buildings):
    return generate(buildings, reference)


def test_every_residential_building_is_in_the_result(result):
    assert len(result.buildings) == 2_000


def test_persons_of_households_add_up_to_occupants(result):
    persons = result.households.groupby("building_objectid")["personen"].sum()

    pd.testing.assert_series_equal(persons, result.buildings.set_index("building_objectid")["personen"],
                                   check_names=False)


def test_households_are_numbered_within_their_building(result):
    first = result.households.groupby("building_objectid")["haushalt_nr"].min()

    assert (first == 1).all()


def test_battery_only_with_pv(result):
    assert not (result.buildings["batterie_vorhanden"] & ~result.buildings["pv_vorhanden"]).any()


def test_thermal_storage_exactly_with_heat_pump(result):
    pd.testing.assert_series_equal(result.buildings["waermespeicher_vorhanden"],
                                   result.buildings["waermepumpe_vorhanden"], check_names=False)


def test_balcony_pv_only_without_rooftop_pv(result):
    merged = result.households.merge(result.buildings[["building_objectid", "pv_vorhanden"]], on="building_objectid")

    assert not (merged["balkonkraftwerk_vorhanden"] & merged["pv_vorhanden"]).any()


def test_hems_exactly_in_buildings_with_a_battery_thermal_storage_or_electric_vehicle(result):
    buildings = result.buildings.set_index("building_objectid")
    has_electric_vehicle = result.households.groupby("building_objectid")["eauto_vorhanden"].any()
    flexible = (buildings["batterie_vorhanden"] | buildings["waermespeicher_vorhanden"]
                | has_electric_vehicle.reindex(buildings.index, fill_value=False))

    assert flexible.any() and (~flexible).any() and (flexible & buildings["haustyp"].eq("MFH")).any()
    pd.testing.assert_series_equal(buildings["hems_vorhanden"], flexible, check_names=False)


def test_object_type_names_hems(result):
    merged = result.households.merge(result.buildings[["building_objectid", "hems_vorhanden"]], on="building_objectid")

    assert merged["objekttyp"].str.contains(r"(?:^|\+)HEMS$").eq(merged["hems_vorhanden"]).all()


def test_sizes_exist_exactly_where_the_technology_is_present(result):
    present = result.buildings["pv_vorhanden"]

    assert result.buildings["pv_leistung_kwp"].notna().equals(present)


def test_battery_power_follows_its_capacity_at_the_c_rate(result):
    batteries = result.buildings

    np.testing.assert_allclose(batteries["batterie_leistung_kw"], 0.5 * batteries["batterie_kapazitaet_kwh"])
    assert batteries["batterie_leistung_kw"].notna().equals(batteries["batterie_vorhanden"])


def test_thermal_storage_parameters_follow_its_volume(result):
    """1.163 Wh/(l·K) over 10 K; standby loss 12 + 5.93·V^0.4 W; efficiency 0.99 per direction."""
    storages = result.buildings[result.buildings["waermespeicher_volumen_l"].notna()]
    volume_l = storages["waermespeicher_volumen_l"]

    np.testing.assert_allclose(storages["waermespeicher_kapazitaet_kwh"], volume_l * 1.163e-2)
    np.testing.assert_allclose(storages["waermespeicher_bereitschaftsverlust_kw"],
                               (12.0 + 5.93 * volume_l ** 0.4) / 1000)
    assert storages["waermespeicher_wirkungsgrad"].eq(0.99).all()
    assert not storages.empty


def test_balcony_pv_hangs_vertical_facing_south(result):
    households = result.households
    balcony = households[households["balkonkraftwerk_vorhanden"]]

    assert balcony["balkonkraftwerk_neigung_grad"].eq(90.0).all()
    assert balcony["balkonkraftwerk_azimut_grad"].eq(180.0).all()
    assert households.loc[~households["balkonkraftwerk_vorhanden"], "balkonkraftwerk_neigung_grad"].isna().all()
    assert not balcony.empty


def test_the_balcony_pv_plane_is_a_setting(reference, buildings):
    plane = PvPlane(tilt_deg=60.0, azimuth_deg=135.0)
    settings = replace(SETTINGS, sizing=replace(SETTINGS.sizing, balcony_pv_plane=plane))

    balcony = generate(buildings, reference, settings).households.query("balkonkraftwerk_vorhanden")

    assert balcony[["balkonkraftwerk_neigung_grad", "balkonkraftwerk_azimut_grad"]].eq([60.0, 135.0]).all().all()


def test_every_building_has_the_archetype_of_its_type_and_construction_year(result, buildings):
    tabula = pd.read_csv(package_file("tabula/tabula_de.csv")).drop_duplicates("archetype").set_index("archetype")
    physics = result.building_physics.set_index("objectid")
    rows = tabula.loc[physics["tabula_archetype"]]
    building_type = buildings.set_index("objectid").loc[physics.index, "building_type"]
    year = result.buildings.set_index("building_objectid").loc[physics.index, "baujahr"]

    assert ((rows["building_type"].to_numpy() == building_type.to_numpy())
            | (rows["building_type"].to_numpy() == building_type.map(SUBSTITUTE_TYPES).to_numpy())).all()
    assert (rows["first_year"].to_numpy() <= year.to_numpy()).all()
    assert (year.to_numpy() <= rows["last_year"].to_numpy()).all()


def test_transmission_heat_loss_is_the_sum_of_u_times_area_over_the_surfaces(result):
    surfaces = result.building_surfaces
    heat_loss = (surfaces["u_value_w_per_m2k"] * surfaces["area_m2"]).groupby(surfaces["objectid"]).sum()

    physics = result.building_physics.set_index("objectid")["transmission_w_per_k"]
    np.testing.assert_allclose(physics.loc[heat_loss.index], heat_loss)


def test_windows_are_cut_from_the_walls_in_their_orientations(result):
    surfaces = result.building_surfaces
    walls, windows = (surfaces[surfaces["element"] == element].set_index(["objectid", "azimuth_deg"])["area_m2"]
                      for element in ("wall", "window"))
    gross = walls + windows
    share = (windows / gross).groupby(level="objectid")

    gross_by_building = gross.groupby(level="objectid").sum()
    households = result.buildings.set_index("building_objectid").loc[gross_by_building.index, "haushalte"]

    assert windows.index.equals(walls.index)
    np.testing.assert_allclose(share.max(), share.min())
    np.testing.assert_allclose(gross_by_building, 4 * 30.0 * households)


def test_design_heat_load_follows_din_en_12831_from_the_description(result):
    """H_V = 0.34 Wh/(m³K) · n · 2.5 m · 90 m² per household, n = 0.25 1/h from 1995 on or with refurbished windows,
    1.0 before 1977, 0.5 otherwise; Φ = (H_T + H_V) · (20 °C − θ_e)."""
    physics = result.building_physics.set_index("objectid")
    buildings = result.buildings.set_index("building_objectid").loc[physics.index]
    surfaces = result.building_surfaces
    window_variant = surfaces[surfaces["element"] == "window"].groupby("objectid")["tabula_variant"].first()
    tight = (buildings["baujahr"] >= 1995) | (window_variant.loc[physics.index] >= 2)
    changes = np.select([tight, buildings["baujahr"] < 1977], [0.25, 1.0], 0.5)
    ventilation = 0.34 * changes * 2.5 * 90.0 * buildings["haushalte"]

    heat_loss_w_per_k = physics["transmission_w_per_k"] + ventilation
    temperature_difference_k = 20 - HEIDE_DESIGN_TEMPERATURE_C
    np.testing.assert_allclose(physics["ventilation_w_per_k"], ventilation)
    np.testing.assert_allclose(physics["design_heat_load_kw"], heat_loss_w_per_k * temperature_difference_k / 1000)


def test_heat_pumps_cover_the_design_heat_load_and_hot_water(result):
    """Without blocking hours the daily heat for hot water adds its mean over 24 h (VDI 4645, equation 5)."""
    heat_pumps = result.buildings[result.buildings["waermepumpe_vorhanden"]]
    households = result.households[result.households["building_objectid"].isin(heat_pumps["building_objectid"])]
    building_index = pd.Index(heat_pumps["building_objectid"]).get_indexer(households["building_objectid"])
    hot_water = hot_water_demand(households["personen"].to_numpy(), building_index, len(heat_pumps))
    heat_load = result.building_physics.set_index("objectid").loc[heat_pumps["building_objectid"],
                                                                  "design_heat_load_kw"]

    np.testing.assert_allclose(heat_pumps["waermepumpe_leistung_kw"], heat_load.to_numpy() + hot_water.daily_kwh / 24)


def test_rooftop_pv_is_placed_on_the_roofs_south_first(result):
    """A roof holds 40 m² · 0.4 · 0.205 kWp/m² = 3.28 kWp per household; the north roof takes only the rest."""
    roofs = result.building_surfaces[result.building_surfaces["element"] == "roof"]
    per_building = roofs.pivot_table(index="objectid", columns="azimuth_deg", values="pv_kwp", aggfunc="sum")
    pv = result.buildings.set_index("building_objectid")
    households = pv.loc[per_building.index, "haushalte"]

    systems = pv.loc[pv["pv_vorhanden"], "pv_leistung_kwp"]
    np.testing.assert_allclose(per_building.sum(axis=1).loc[systems.index], systems)
    north_used = per_building[0.0] > 0
    np.testing.assert_allclose(per_building.loc[north_used, 180.0], 3.28 * households[north_used])
    assert result.building_surfaces.loc[result.building_surfaces["element"] != "roof", "pv_kwp"].eq(0).all()
    assert result.diagnostics.unplaced_pv_systems == 0


def test_object_type_combines_building_and_household_technologies(result):
    merged = result.households.merge(result.buildings[["building_objectid", "pv_vorhanden"]], on="building_objectid")

    assert merged.loc[merged["pv_vorhanden"], "objekttyp"].str.startswith("PV").all()


def test_same_seed_gives_identical_results(reference, buildings, result):
    again = generate(buildings, reference)

    pd.testing.assert_frame_equal(again.households, result.households)
    pd.testing.assert_frame_equal(again.building_surfaces, result.building_surfaces)


def test_municipality_result_does_not_depend_on_other_municipalities(reference, result):
    alone = generate(synthetic_buildings(1_000, (RURAL,)), reference)

    together = result.buildings[result.buildings["gemeindeschluessel"] == RURAL].reset_index(drop=True)
    pd.testing.assert_frame_equal(alone.buildings, together)


def test_every_heat_pump_has_a_backup_heater_of_the_design_heat_load(result):
    heat_pumps = result.buildings[result.buildings["waermepumpe_vorhanden"]]
    heat_load = result.building_physics.set_index("objectid").loc[heat_pumps["building_objectid"],
                                                                  "design_heat_load_kw"]

    np.testing.assert_allclose(heat_pumps["heizstab_leistung_kw"], heat_load.to_numpy())
    assert result.buildings["heizstab_leistung_kw"].notna().equals(result.buildings["waermepumpe_vorhanden"])
    assert not heat_pumps.empty


def test_buildings_without_surfaces_have_no_heat_loss_and_unsized_heat_pumps(reference):
    unsized = run_generation(synthetic_buildings(300, (RURAL,)), reference, SETTINGS)

    heat_pumps = int(unsized.buildings["waermepumpe_vorhanden"].sum())
    assert heat_pumps > 0
    assert unsized.buildings["waermepumpe_leistung_kw"].isna().all()
    assert unsized.building_physics["transmission_w_per_k"].isna().all()
    assert unsized.building_surfaces.empty
    assert pd.api.types.is_string_dtype(unsized.building_surfaces["element"])
    assert (unsized.diagnostics.unsized_heat_pumps, unsized.diagnostics.unenclosed_buildings) == (heat_pumps, 300)


def test_a_building_without_floor_surfaces_is_not_enclosed(reference):
    buildings = synthetic_buildings(20, (RURAL,))
    surfaces = synthetic_surfaces(buildings)
    surfaces = surfaces[~((surfaces["objectid"] == buildings.loc[0, "objectid"]) & (surfaces["element"] == "floor"))]

    out = run_generation(buildings, reference, SETTINGS, surfaces=surfaces)

    physics = out.building_physics.set_index("objectid")["transmission_w_per_k"]
    assert np.isnan(physics.loc[buildings.loc[0, "objectid"]])
    assert physics.drop(buildings.loc[0, "objectid"]).notna().all()
    assert out.diagnostics.unenclosed_buildings == 1


def test_technology_counts_fix_the_units_of_their_gemeinde_only(reference, buildings, result):
    settings = replace(SETTINGS, technology_counts={RURAL: {"pv": 120, "battery": 50}})

    counted = generate(buildings, reference, settings)

    in_rural = counted.buildings["gemeindeschluessel"] == RURAL
    assert counted.buildings.loc[in_rural, "pv_vorhanden"].sum() == 120
    assert counted.buildings.loc[in_rural, "batterie_vorhanden"].sum() == 50
    assert counted.diagnostics.unplaced_units == 0
    pd.testing.assert_frame_equal(counted.buildings[~in_rural].reset_index(drop=True),
                                  result.buildings[result.buildings["gemeindeschluessel"] != RURAL]
                                  .reset_index(drop=True))


def test_units_without_an_eligible_building_are_reported(reference):
    settings = replace(SETTINGS, technology_counts={RURAL: {"pv": 10, "battery": 30}})

    counted = generate(synthetic_buildings(1_000, (RURAL,)), reference, settings)

    assert counted.buildings["batterie_vorhanden"].sum() == 10
    assert counted.diagnostics.unplaced_units == 20


def test_postcodes_get_their_leading_zero_back():
    buildings = synthetic_buildings(3, (RURAL,)).assign(postcode=[1067, None, "01069"])

    assert parse_buildings(buildings).by_municipality[RURAL].postcode == ("01067", "", "01069")


def test_non_residential_buildings_are_skipped(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings.loc[0, "building_type"] = None

    assert generate(buildings, reference).diagnostics.skipped_non_residential == 1


def test_residential_buildings_without_occupants_are_skipped(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings.loc[0, "occupants"] = None
    buildings.loc[1, "occupants"] = 0

    assert generate(buildings, reference).diagnostics.skipped_uninhabited == 2


def test_invalid_input_lists_every_problem(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings.loc[0, "construction_year"] = "1990-1999"
    buildings.loc[1, "occupants"] = -3
    surfaces = synthetic_surfaces(buildings)
    surfaces.loc[0, "element"] = "door"
    surfaces.loc[1, "azimuth_deg"] = np.nan

    with pytest.raises(InputValidationError, match="(?s)occupants.*construction_year.*element.*wall azimuth"):
        run_generation(buildings, reference, SETTINGS, surfaces=surfaces)


def test_obsolete_columns_are_refused_with_their_replacement(reference):
    buildings = synthetic_buildings(10, (RURAL,)).assign(transmission_heat_loss_w_per_k=150.0, roof_area_m2=80.0)

    with pytest.raises(InputValidationError, match="(?s)transmission_heat_loss_w_per_k.*TABULA.*roof_area_m2"):
        generate(buildings, reference)


def test_surfaces_of_other_buildings_are_ignored(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    surfaces = synthetic_surfaces(buildings)
    foreign = surfaces.assign(objectid="DEOTHER" + surfaces["objectid"])

    out = run_generation(buildings, reference, SETTINGS, surfaces=pd.concat([surfaces, foreign]))

    pd.testing.assert_frame_equal(out.building_surfaces, generate(buildings, reference).building_surfaces)


def test_buildings_without_suitable_roof_get_no_rooftop_pv(reference):
    buildings = synthetic_buildings(1_000, (RURAL,))
    buildings["roof_pv_potential_kwp"] = np.where(np.arange(len(buildings)) % 3 == 0, 0.0, 12.0)

    out = generate(buildings, reference).buildings

    no_roof = out["building_objectid"].isin(buildings.loc[buildings["roof_pv_potential_kwp"] == 0, "objectid"])
    assert out.loc[~no_roof, "pv_vorhanden"].any()
    assert not out.loc[no_roof, "pv_vorhanden"].any()
    assert out.loc[out["pv_vorhanden"], "pv_leistung_kwp"].le(12.0).all()


def test_roofs_facing_downward_carry_no_pv_and_add_no_potential(reference):
    buildings = synthetic_buildings(1_000, (RURAL,))
    upward = pd.DataFrame({"objectid": buildings["objectid"], "element": "roof", "area_m2": 30.0, "tilt_deg": 30.0,
                           "azimuth_deg": 180.0})  # 30 m² · 0.4 · 0.205 kWp/m² = 2.46 kWp
    downward = upward.assign(area_m2=100.0, tilt_deg=120.0, azimuth_deg=0.0)

    out = run_generation(buildings, reference, SETTINGS, surfaces=pd.concat([upward, downward]))

    roofs = out.building_surfaces
    assert roofs.loc[roofs["tilt_deg"] > 90, "pv_kwp"].eq(0).all()
    assert roofs.loc[roofs["tilt_deg"] <= 90, "pv_kwp"].gt(0).any()
    assert out.buildings.loc[out.buildings["pv_vorhanden"], "pv_leistung_kwp"].le(2.46 + 1e-9).all()
    assert out.diagnostics.unplaced_pv_systems == 0


def test_given_roof_pv_potential_wins_over_the_roof_surfaces(reference):
    buildings = synthetic_buildings(1_000, (RURAL,))
    buildings["roof_pv_potential_kwp"] = np.where(np.arange(len(buildings)) % 2 == 0, 6.0, np.nan)
    surfaces = pd.DataFrame({"objectid": buildings["objectid"], "element": "roof", "area_m2": 50.0, "tilt_deg": 30.0,
                             "azimuth_deg": 180.0})  # 50 m² · 0.4 · 0.205 kWp/m² = 4.1 kWp

    out = run_generation(buildings, reference, SETTINGS, surfaces=surfaces).buildings.set_index("building_objectid")

    potential = buildings.set_index("objectid")["roof_pv_potential_kwp"].reindex(out.index)
    pv = out["pv_vorhanden"]
    assert out.loc[pv & potential.eq(6.0), "pv_leistung_kwp"].le(6.0).all()
    assert out.loc[pv & potential.eq(6.0), "pv_leistung_kwp"].gt(4.1 + 1e-9).any()
    assert out.loc[pv & potential.isna(), "pv_leistung_kwp"].le(4.1 + 1e-9).all()


def test_negative_roof_pv_potential_is_rejected(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings["roof_pv_potential_kwp"] = -1.0

    with pytest.raises(InputValidationError, match="roof_pv_potential_kwp negative"):
        generate(buildings, reference)


def test_implausible_household_counts_are_reestimated(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings.loc[0, ["occupants", "households"]] = [30, 1]

    assert generate(buildings, reference).diagnostics.reestimated_households == 1


def test_technology_targets_enter_the_calibration():
    settings = replace(SETTINGS, technology_targets={"pv": TechnologyTarget(total=0.3, alpha=0.5)})

    pv = next(spec for spec in synthetic_reference(settings).technologies if spec.name == "pv")

    assert pv.total == 0.3
