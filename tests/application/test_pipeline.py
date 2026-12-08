from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from objecttypegenerator.application.input_schema import parse_buildings
from objecttypegenerator.application.pipeline import run_generation
from objecttypegenerator.application.settings import RunSettings
from objecttypegenerator.domain.errors import InputValidationError
from objecttypegenerator.domain.hot_water import hot_water_demand
from tests.application.synthetic import LARGE_CITY, RURAL, synthetic_buildings, synthetic_reference

SETTINGS = RunSettings()


@pytest.fixture(scope="module")
def reference():
    return synthetic_reference(SETTINGS)


@pytest.fixture(scope="module")
def result(reference):
    buildings = synthetic_buildings(1_000, (RURAL, LARGE_CITY))
    return run_generation(buildings, reference, SETTINGS)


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


def test_sizes_exist_exactly_where_the_technology_is_present(result):
    present = result.buildings["pv_vorhanden"]

    assert result.buildings["pv_leistung_kwp"].notna().equals(present)


def test_heat_pumps_cover_the_design_heat_load_and_hot_water(result):
    """Per household H_T = 150 W/K and 90 m²; θ_e = −8.8 °C (25746 Heide): H_V = 0.34 · n · 225 m³, so the heat
    load is (150 + 76.5) W/K · 28.8 K = 6.52 kW before 1977 (n = 1), (150 + 38.25) W/K · 28.8 K = 5.42 kW until
    1994 (n = 0.5) and (150 + 19.125) W/K · 28.8 K = 4.87 kW after (n = 0.25). Without blocking hours the daily
    heat for hot water adds its mean over 24 h."""
    heat_pumps = result.buildings[result.buildings["waermepumpe_vorhanden"]]
    households = result.households[result.households["building_objectid"].isin(heat_pumps["building_objectid"])]
    building_index = pd.Index(heat_pumps["building_objectid"]).get_indexer(households["building_objectid"])

    hot_water = hot_water_demand(households["personen"].to_numpy(), building_index, len(heat_pumps))
    heat_load_per_household = np.select([heat_pumps["baujahr"] >= 1995, heat_pumps["baujahr"] >= 1977],
                                        [4.8708, 5.4216], 6.5232)
    expected = heat_load_per_household * heat_pumps["haushalte"] + hot_water.daily_kwh / 24
    np.testing.assert_allclose(heat_pumps["waermepumpe_leistung_kw"], expected)


def test_object_type_combines_building_and_household_technologies(result):
    merged = result.households.merge(result.buildings[["building_objectid", "pv_vorhanden"]], on="building_objectid")

    assert merged.loc[merged["pv_vorhanden"], "objekttyp"].str.startswith("PV").all()


def test_same_seed_gives_identical_results(reference, result):
    buildings = synthetic_buildings(1_000, (RURAL, LARGE_CITY))

    again = run_generation(buildings, reference, SETTINGS)

    pd.testing.assert_frame_equal(again.households, result.households)


def test_municipality_result_does_not_depend_on_other_municipalities(reference, result):
    alone = run_generation(synthetic_buildings(1_000, (RURAL,)), reference, SETTINGS)

    together = result.buildings[result.buildings["gemeindeschluessel"] == RURAL].reset_index(drop=True)
    pd.testing.assert_frame_equal(alone.buildings, together)


def test_heat_pumps_stay_unsized_without_transmission_heat_loss(reference):
    buildings = synthetic_buildings(300, (RURAL,)).drop(columns="transmission_heat_loss_w_per_k")

    unsized = run_generation(buildings, reference, SETTINGS)

    heat_pumps = int(unsized.buildings["waermepumpe_vorhanden"].sum())
    assert heat_pumps > 0
    assert unsized.buildings["waermepumpe_leistung_kw"].isna().all()
    assert unsized.diagnostics.unsized_heat_pumps == heat_pumps


def test_heat_pump_size_does_not_depend_on_the_house_type(reference):
    buildings = synthetic_buildings(300, (RURAL,))
    relabelled = buildings.assign(building_type=buildings["building_type"].replace({"SFH": "MFH", "MFH": "SFH"}))

    sizes = [run_generation(frame, reference, SETTINGS).buildings for frame in (buildings, relabelled)]

    both = sizes[0]["waermepumpe_vorhanden"] & sizes[1]["waermepumpe_vorhanden"]
    pd.testing.assert_series_equal(sizes[0].loc[both, "waermepumpe_leistung_kw"],
                                   sizes[1].loc[both, "waermepumpe_leistung_kw"])


def test_technology_counts_fix_the_units_of_their_gemeinde_only(reference, result):
    settings = replace(SETTINGS, technology_counts={RURAL: {"pv": 120, "battery": 50}})

    counted = run_generation(synthetic_buildings(1_000, (RURAL, LARGE_CITY)), reference, settings)

    in_rural = counted.buildings["gemeindeschluessel"] == RURAL
    assert counted.buildings.loc[in_rural, "pv_vorhanden"].sum() == 120
    assert counted.buildings.loc[in_rural, "batterie_vorhanden"].sum() == 50
    assert counted.diagnostics.unplaced_units == 0
    pd.testing.assert_frame_equal(counted.buildings[~in_rural].reset_index(drop=True),
                                  result.buildings[result.buildings["gemeindeschluessel"] != RURAL]
                                  .reset_index(drop=True))


def test_units_without_an_eligible_building_are_reported(reference):
    settings = replace(SETTINGS, technology_counts={RURAL: {"pv": 10, "battery": 30}})

    counted = run_generation(synthetic_buildings(1_000, (RURAL,)), reference, settings)

    assert counted.buildings["batterie_vorhanden"].sum() == 10
    assert counted.diagnostics.unplaced_units == 20


def test_postcodes_get_their_leading_zero_back():
    buildings = synthetic_buildings(3, (RURAL,)).assign(postcode=[1067, None, "01069"])

    assert parse_buildings(buildings).by_municipality[RURAL].postcode == ("01067", "", "01069")


def test_non_residential_buildings_are_skipped(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings.loc[0, "building_type"] = None

    assert run_generation(buildings, reference, SETTINGS).diagnostics.skipped_non_residential == 1


def test_residential_buildings_without_occupants_are_skipped(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings.loc[0, "occupants"] = None
    buildings.loc[1, "occupants"] = 0

    assert run_generation(buildings, reference, SETTINGS).diagnostics.skipped_uninhabited == 2


def test_invalid_input_lists_every_problem(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings.loc[0, "construction_year"] = "1990-1999"
    buildings.loc[1, "occupants"] = -3

    with pytest.raises(InputValidationError, match="(?s)occupants.*construction_year"):
        run_generation(buildings, reference, SETTINGS)


def test_buildings_without_suitable_roof_get_no_rooftop_pv(reference):
    buildings = synthetic_buildings(1_000, (RURAL,))
    buildings["roof_pv_potential_kwp"] = np.where(np.arange(len(buildings)) % 3 == 0, 0.0, 12.0)

    out = run_generation(buildings, reference, SETTINGS).buildings

    no_roof = out["building_objectid"].isin(buildings.loc[buildings["roof_pv_potential_kwp"] == 0, "objectid"])
    assert out.loc[~no_roof, "pv_vorhanden"].any()
    assert not out.loc[no_roof, "pv_vorhanden"].any()
    assert out.loc[out["pv_vorhanden"], "pv_leistung_kwp"].le(12.0).all()


def test_given_roof_pv_potential_wins_over_the_roof_area(reference):
    buildings = synthetic_buildings(1_000, (RURAL,))
    buildings["roof_area_m2"] = 50.0  # 50 m² · 0.4 · 0.205 kWp/m² = 4.1 kWp
    buildings["roof_pv_potential_kwp"] = np.where(np.arange(len(buildings)) % 2 == 0, 6.0, np.nan)

    out = run_generation(buildings, reference, SETTINGS).buildings.set_index("building_objectid")

    potential = buildings.set_index("objectid")["roof_pv_potential_kwp"].reindex(out.index)
    pv = out["pv_vorhanden"]
    assert out.loc[pv & potential.eq(6.0), "pv_leistung_kwp"].le(6.0).all()
    assert out.loc[pv & potential.eq(6.0), "pv_leistung_kwp"].gt(4.1 + 1e-9).any()
    assert out.loc[pv & potential.isna(), "pv_leistung_kwp"].le(4.1 + 1e-9).all()


def test_negative_roof_pv_potential_is_rejected(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings["roof_pv_potential_kwp"] = -1.0

    with pytest.raises(InputValidationError, match="roof_pv_potential_kwp negative"):
        run_generation(buildings, reference, SETTINGS)


def test_implausible_household_counts_are_reestimated(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings.loc[0, ["occupants", "households"]] = [30, 1]

    assert run_generation(buildings, reference, SETTINGS).diagnostics.reestimated_households == 1
