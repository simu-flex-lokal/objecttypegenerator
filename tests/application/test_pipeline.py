import pandas as pd
import pytest

from objecttypegenerator.application.pipeline import run_generation
from objecttypegenerator.application.settings import RunSettings
from objecttypegenerator.domain.errors import InputValidationError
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


def test_heat_pumps_are_sized_by_the_design_heat_load(result):
    """Per household H_T = 150 W/K and 90 m²; θ_e = −10 °C (Heide): (150 + 45.3) W/K · 30 K = 5.86 kW."""
    heat_pumps = result.buildings[result.buildings["waermepumpe_vorhanden"]]

    per_household = heat_pumps["waermepumpe_leistung_kw"] / heat_pumps["haushalte"]
    assert per_household.round(2).eq(5.86).all()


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


def test_implausible_household_counts_are_reestimated(reference):
    buildings = synthetic_buildings(10, (RURAL,))
    buildings.loc[0, ["occupants", "households"]] = [30, 1]

    assert run_generation(buildings, reference, SETTINGS).diagnostics.reestimated_households == 1
