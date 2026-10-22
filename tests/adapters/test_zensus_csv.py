from pathlib import Path

import numpy as np
import pytest

from objecttypegenerator.adapters.zensus_csv import CensusFormatError, ags_of, load_census_tables
from objecttypegenerator.domain.categories import DwellingClass
from objecttypegenerator.domain.census import BuildingForm, CensusFlag, OwnershipBuildingType

FIXTURES = Path(__file__).parents[1] / "fixtures"
REAL_DATA = Path(__file__).parents[2] / "additional-information"
FLENSBURG, AVERLAK, GROTHUSENKOOG, SUEDERHOEFT, AACHEN = "01001000", "01051003", "01054040", "01054130", "05334002"


@pytest.fixture(scope="module")
def tables():
    return load_census_tables(FIXTURES)


def test_ars_label_is_converted_to_ags():
    assert ags_of("053340002002 Aachen, Stadt") == AACHEN


def test_label_without_ars_is_rejected():
    with pytest.raises(CensusFormatError):
        ags_of("DG Deutschland")


def test_municipalities_are_indexed_by_ags(tables):
    assert tables.household_sizes.municipalities.ags == (FLENSBURG, AVERLAK, GROTHUSENKOOG, SUEDERHOEFT, AACHEN)


def test_household_counts_by_size_and_dwelling_class(tables):
    counts = tables.household_sizes.counts[tables.household_sizes.municipalities.positions([FLENSBURG])[0]]

    assert np.nansum(counts) == pytest.approx(51703, rel=0.01)


def test_unknown_household_count_is_nan(tables):
    counts = tables.household_sizes.counts[tables.household_sizes.municipalities.positions([SUEDERHOEFT])[0]]

    assert np.isnan(counts).any()


def test_national_household_counts(tables):
    assert tables.household_sizes.national[DwellingClass.ONE, 0] == 2683136


def test_ownership_quote_is_a_fraction(tables):
    position = tables.ownership.municipalities.positions([FLENSBURG])[0]

    assert tables.ownership.quotes[position, OwnershipBuildingType.EFH_DETACHED] == pytest.approx(0.896)


def test_unknown_ownership_value_is_flagged(tables):
    position = tables.ownership.municipalities.positions([GROTHUSENKOOG])[0]

    assert tables.ownership.flags[position, OwnershipBuildingType.EFH_DETACHED] == CensusFlag.UNKNOWN


def test_all_ownership_flags_are_recognised(tables):
    assert set(np.unique(tables.ownership.flags)) == set(CensusFlag)


def test_land_quotes_are_read_per_bundesland(tables):
    nrw = tables.ownership.land_codes.index("05")

    assert tables.ownership.land_quotes[nrw, OwnershipBuildingType.MFH_3_TO_6] == pytest.approx(0.188)


def test_building_form_counts(tables):
    position = tables.building_forms.municipalities.positions([FLENSBURG])[0]

    assert tables.building_forms.counts[position, BuildingForm.TERRACED] == 7188


@pytest.mark.realdata
def test_real_files_cover_every_municipality_and_household():
    sizes = load_census_tables(REAL_DATA).household_sizes

    assert (len(sizes.municipalities), sizes.national.sum()) == (10_786, 40_236_003)
