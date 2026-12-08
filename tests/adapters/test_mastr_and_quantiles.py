import sqlite3

import numpy as np
import pandas as pd
import pytest

from objecttypegenerator.adapters.mastr_derive import (
    MastrTables,
    balcony_pv_kwp,
    battery_kwh_per_kwp,
    derive_mastr_distributions,
    read_mastr_tables,
    rooftop_pv_kwp,
    without_extreme_ratios,
)
from objecttypegenerator.adapters.mastr_download import (
    MULTI_VALUE_FIELD,
    comma_separated_multi_values,
    require_rows,
)
from objecttypegenerator.adapters.quantile_files import (
    BATTERY_RATIO_FILE,
    COUNTS_FILE,
    PV_KWP_FILE,
    read_counts,
    read_quantiles,
    with_derived_data,
    with_derived_distributions,
    write_counts,
    write_quantiles,
)
from objecttypegenerator.application.settings import RunSettings, SizingSettings
from objecttypegenerator.domain.categories import HouseType
from objecttypegenerator.domain.errors import ObjectTypeGeneratorError
from objecttypegenerator.domain.sizing import EmpiricalQuantiles

ROOFTOP = "Bauliche Anlagen (Hausdach, Gebäude und Fassade)"
PLUG_IN = "Steckerfertige Erzeugungsanlage (sog. Plug-In- oder Balkonkraftwerk)"


def solar_units() -> pd.DataFrame:
    return pd.DataFrame({
        "EinheitMastrNummer": ["SEE1", "SEE2", "SEE3", "SEE4", "SEE5", "SEE6"],
        "ArtDerSolaranlage": [ROOFTOP, ROOFTOP, ROOFTOP, "Freifläche", PLUG_IN, ROOFTOP],
        "Nutzungsbereich": ["Haushalt", "Haushalt", "Gewerbe, Handel und Dienstleistungen", "Haushalt", "Haushalt",
                            "Haushalt"],
        "Bruttoleistung": [8.0, 45.0, 10.0, 5.0, 0.8, 6.0],
        "EinheitBetriebsstatus": ["In Betrieb"] * 5 + ["In Planung"],
        "Inbetriebnahmedatum": ["2021-05-01", "2020-01-01", "2022-01-01", "2019-01-01", "2024-06-01", "2025-01-01"],
    })


def test_rooftop_pv_keeps_household_units_up_to_30_kw_in_operation():
    assert rooftop_pv_kwp(solar_units()).tolist() == [8.0]


def test_balcony_pv_keeps_plug_in_units():
    assert balcony_pv_kwp(solar_units()).tolist() == [0.8]


def test_battery_ratio_relates_capacity_to_the_linked_pv_unit():
    storage = pd.DataFrame({
        "SpeMastrNummer": ["SPE1", "SPE2"],
        "GemeinsamRegistrierteSolareinheitMastrNummer": ["SEE1", "SEE3"],
        "EinheitBetriebsstatus": ["In Betrieb", "In Betrieb"],
        "Inbetriebnahmedatum": ["2021-05-01", "2022-01-01"],
    })
    storage_units = pd.DataFrame({"MastrNummer": ["SPE1", "SPE2"], "NutzbareSpeicherkapazitaet": [10.0, 5.0]})

    ratios = battery_kwh_per_kwp(MastrTables(solar_units(), storage, storage_units))

    assert ratios.tolist() == [1.25]


def test_quantile_file_round_trip(tmp_path):
    path = tmp_path / "q.csv"
    write_quantiles(path, np.array([1.0, 2.0, 3.0, 4.0]))

    quantiles = read_quantiles(path)

    assert (quantiles.values[0], quantiles.values[-1]) == (1.0, 4.0)


def test_derived_pv_distribution_replaces_both_fallbacks(tmp_path):
    write_quantiles(tmp_path / PV_KWP_FILE, np.array([5.0, 7.0, 9.0]))

    sizing = with_derived_distributions(SizingSettings(), tmp_path)

    assert all(isinstance(sizing.pv_kwp[house], EmpiricalQuantiles) for house in HouseType)


def test_derived_distribution_of_the_gemeinde_precedes_the_one_of_germany(tmp_path):
    write_quantiles(tmp_path / PV_KWP_FILE, np.array([5.0, 7.0, 9.0]))
    write_quantiles(tmp_path / "05374040" / PV_KWP_FILE, np.array([1.0, 2.0, 3.0]))

    assert with_derived_distributions(SizingSettings(), tmp_path, "05374040").pv_kwp[HouseType.MFH].values[0] == 1.0
    assert with_derived_distributions(SizingSettings(), tmp_path, "09185149").pv_kwp[HouseType.MFH].values[0] == 5.0


def mastr_database(path, link: str | None = "SEE2") -> None:
    """Two Gemeinden with one rooftop unit each; only the second has a battery."""
    frames = {
        "solar_extended": pd.DataFrame({
            "Gemeindeschluessel": ["05374040", "09185149"], "EinheitMastrNummer": ["SEE1", "SEE2"],
            "Bruttoleistung": [5.0, 8.0], "EinheitBetriebsstatus": ["In Betrieb", "In Betrieb"],
            "Inbetriebnahmedatum": ["2020-01-01", "2020-01-01"], "ArtDerSolaranlage": [ROOFTOP, ROOFTOP],
            "Nutzungsbereich": ["Haushalt", "Haushalt"], "Strasse": ["unused", "unused"]}),
        "storage_extended": pd.DataFrame({
            "Gemeindeschluessel": ["09185149"], "SpeMastrNummer": ["SSE2"],
            "GemeinsamRegistrierteSolareinheitMastrNummer": [link], "EinheitBetriebsstatus": ["In Betrieb"],
            "Inbetriebnahmedatum": ["2020-01-01"]}),
        "storage_units": pd.DataFrame({"MastrNummer": ["SSE2"], "NutzbareSpeicherkapazitaet": [8.0]}),
    }
    with sqlite3.connect(path) as connection:
        for name, frame in frames.items():
            frame.to_sql(name, connection, index=False)


def test_tables_are_read_for_one_gemeinde_with_the_columns_in_use_only(tmp_path):
    mastr_database(tmp_path / "mastr.db")

    tables = read_mastr_tables(tmp_path / "mastr.db", "09185149")

    assert tables.solar["EinheitMastrNummer"].tolist() == ["SEE2"]
    assert tables.storage_units["MastrNummer"].tolist() == ["SSE2"]
    assert "Strasse" not in tables.solar
    assert read_mastr_tables(tmp_path / "mastr.db", "05374040").storage_units.empty


def test_tables_are_read_for_germany_without_a_gemeinde(tmp_path):
    mastr_database(tmp_path / "mastr.db")

    assert len(read_mastr_tables(tmp_path / "mastr.db").solar) == 2


def test_gemeinde_gets_its_own_directory_and_no_file_without_units(tmp_path):
    mastr_database(tmp_path / "mastr.db")

    counts = derive_mastr_distributions(tmp_path / "mastr.db", tmp_path / "derived", "05374040")

    assert counts[PV_KWP_FILE] == 1 and counts[BATTERY_RATIO_FILE] == 0
    assert (tmp_path / "derived" / "05374040" / PV_KWP_FILE).exists()
    assert not (tmp_path / "derived" / "05374040" / BATTERY_RATIO_FILE).exists()
    assert not (tmp_path / "derived" / PV_KWP_FILE).exists()


def test_gemeinde_gets_the_counts_of_its_units(tmp_path):
    mastr_database(tmp_path / "mastr.db")

    derive_mastr_distributions(tmp_path / "mastr.db", tmp_path, "09185149")

    assert read_counts(tmp_path / "09185149" / COUNTS_FILE) == {"pv": 1, "battery": 1}


def test_germany_gets_no_counts(tmp_path):
    mastr_database(tmp_path / "mastr.db")

    derive_mastr_distributions(tmp_path / "mastr.db", tmp_path)

    assert not (tmp_path / COUNTS_FILE).exists()


def test_batteries_are_counted_without_a_link_to_a_pv_unit(tmp_path):
    mastr_database(tmp_path / "mastr.db", link=None)

    counts = derive_mastr_distributions(tmp_path / "mastr.db", tmp_path, "09185149")

    assert counts[BATTERY_RATIO_FILE] == 0
    assert read_counts(tmp_path / "09185149" / COUNTS_FILE)["battery"] == 1


def test_cutoff_date_limits_the_stock(tmp_path):
    mastr_database(tmp_path / "mastr.db")

    derive_mastr_distributions(tmp_path / "mastr.db", tmp_path, "09185149", cutoff=pd.Timestamp("2019-12-31"))

    assert read_counts(tmp_path / "09185149" / COUNTS_FILE) == {"pv": 0, "battery": 0}


def test_counts_only_apply_to_their_gemeinde(tmp_path):
    write_counts(tmp_path / "05374040" / COUNTS_FILE, {"pv": 954, "battery": 577})

    settings = with_derived_data(RunSettings(), tmp_path, "05374040")

    assert settings.technology_counts == {"05374040": {"pv": 954, "battery": 577}}
    assert with_derived_data(RunSettings(), tmp_path, "09185149").technology_counts == {"09185149": {}}


def test_extreme_ratios_are_dropped():
    ratios = np.append(np.linspace(0.5, 1.5, 9_999), 18_000.0)

    kept = without_extreme_ratios(ratios)

    assert kept.max() <= 1.5 and len(kept) == 9_990


def test_no_ratios_stay_no_ratios():
    assert len(without_extreme_ratios(np.array([]))) == 0


def test_multi_value_field_gets_the_separator_of_open_mastr():
    units = pd.DataFrame({MULTI_VALUE_FIELD: ["710 711  3183", "711", None], "Hausnummer": ["112 1", "2", "3"]})

    result = comma_separated_multi_values(units)

    assert result[MULTI_VALUE_FIELD].tolist()[:2] == ["710,711,3183", "711"]
    assert result["Hausnummer"].tolist() == ["112 1", "2", "3"]


def test_units_without_the_multi_value_field_stay_as_they_are():
    units = pd.DataFrame({"Hausnummer": ["112 1"]})

    assert comma_separated_multi_values(units) is units


def test_download_with_an_empty_table_is_an_error(tmp_path):
    mastr_database(tmp_path / "mastr.db")
    require_rows(tmp_path / "mastr.db")

    with sqlite3.connect(tmp_path / "mastr.db") as connection:
        connection.execute("DELETE FROM solar_extended")

    with pytest.raises(ObjectTypeGeneratorError, match="solar_extended"):
        require_rows(tmp_path / "mastr.db")


def test_fallbacks_stay_without_derived_files(tmp_path):
    assert with_derived_distributions(SizingSettings(), tmp_path) == SizingSettings()


@pytest.mark.parametrize("values", [np.array([3.0]), np.array([2.0, 1.0])])
def test_invalid_quantiles_are_rejected(values):
    with pytest.raises(ValueError):
        EmpiricalQuantiles(values)
