import numpy as np
import pandas as pd
import pytest

from objekttypegenerator.adapters.mastr_derive import (
    MastrTables,
    balcony_pv_kwp,
    battery_kwh_per_kwp,
    rooftop_pv_kwp,
)
from objekttypegenerator.adapters.quantile_files import (
    PV_KWP_FILE,
    read_quantiles,
    with_derived_distributions,
    write_quantiles,
)
from objekttypegenerator.application.settings import SizingSettings
from objekttypegenerator.domain.categories import HouseType
from objekttypegenerator.domain.sizing import EmpiricalQuantiles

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


def test_fallbacks_stay_without_derived_files(tmp_path):
    assert with_derived_distributions(SizingSettings(), tmp_path) == SizingSettings()


@pytest.mark.parametrize("values", [np.array([3.0]), np.array([2.0, 1.0])])
def test_invalid_quantiles_are_rejected(values):
    with pytest.raises(ValueError):
        EmpiricalQuantiles(values)
