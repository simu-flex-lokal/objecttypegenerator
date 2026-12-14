"""The TABULA table against the published H_T of its reference buildings, and the archetype assignment."""

import importlib.util
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from objecttypegenerator.adapters.parameter_files import load_tabula, package_file
from objecttypegenerator.domain.envelope import Surfaces, envelope
from objecttypegenerator.domain.errors import InputValidationError, ParameterError
from objecttypegenerator.domain.tabula import Element, TabulaTable

TABLE_PATH = package_file("tabula/tabula_de.csv")
TABLE = load_tabula(TABLE_PATH)
PUBLISHED = pd.read_csv(TABLE_PATH)


def _code(row: int) -> str:
    return f"{PUBLISHED.loc[row, 'archetype']}.{PUBLISHED.loc[row, 'variant']:03d}"


@pytest.mark.parametrize("row", range(len(PUBLISHED)), ids=_code)
def test_reference_building_on_its_own_areas_reproduces_the_published_transmission_heat_loss(row):
    """Every element in the row's variant; walls and windows as one gross wall, from which the window share is cut."""
    reference = PUBLISHED.loc[row]
    lod2 = Surfaces(
        building_index=np.zeros(3, dtype=np.int64),
        element=np.array([Element.WALL, Element.ROOF, Element.FLOOR]),
        area_m2=np.array([reference["area_wall_m2"] + reference["area_window_m2"], reference["area_roof_m2"],
                          reference["area_floor_m2"]]),
        tilt_deg=np.array([90.0, 35.0, 180.0]),
        azimuth_deg=np.array([180.0, 180.0, np.nan]),
    )

    building = envelope(lod2, np.full((1, len(Element)), row), TABLE)

    assert building.transmission_w_per_k(np.array([True]))[0] == pytest.approx(reference["transmission_w_per_k"],
                                                                               rel=1e-9)


def test_the_table_holds_three_variants_of_the_national_generic_buildings():
    assert len(PUBLISHED) == 120
    assert PUBLISHED.groupby("building_type")["archetype"].nunique().to_dict() == {"AB": 5, "MFH": 12, "SFH": 12,
                                                                                  "TH": 11}


@pytest.mark.parametrize(("building_type", "year", "archetype"), [
    ("SFH", 1965, "DE.N.SFH.05.Gen"),
    ("SFH", 1918, "DE.N.SFH.02.Gen"),
    ("SFH", 1919, "DE.N.SFH.03.Gen"),
    ("TH", 1900, "DE.N.TH.02.Gen"),
    ("TH", 1850, "DE.N.SFH.01.Gen"),
    ("MFH", 2020, "DE.N.MFH.12.Gen"),
    ("AB", 1970, "DE.N.AB.06.Gen"),
    ("AB", 1990, "DE.N.MFH.08.Gen"),
])
def test_archetype_is_the_class_of_type_and_year_or_of_the_substitute_type(building_type, year, archetype):
    row = TABLE.archetype_rows((building_type,), np.array([year]))[0]

    assert TABLE.archetype[row] == archetype
    assert TABLE.variant[row] == 1


def test_unknown_building_type_has_no_archetype():
    with pytest.raises(InputValidationError, match="XY 1950"):
        TABLE.archetype_rows(("SFH", "XY"), np.array([1950, 1950]))


def test_a_table_missing_a_variant_is_refused():
    with pytest.raises(ParameterError, match="variants 1, 2, 3"):
        TabulaTable(TABLE.archetype[1:], TABLE.building_type[1:], TABLE.first_year[1:], TABLE.last_year[1:],
                    TABLE.variant[1:], TABLE.u_value_w_per_m2k[1:], TABLE.area_m2[1:], TABLE.g_value[1:])


@pytest.mark.realdata
@pytest.mark.skipif("TABULA_WORKBOOK" not in os.environ,
                    reason="needs tabula-calculator.xlsx (path in TABULA_WORKBOOK) and openpyxl")
def test_the_table_equals_the_extract_of_the_workbook():
    script = Path(TABLE_PATH).with_name("extract_tabula.py")
    spec = importlib.util.spec_from_file_location("extract_tabula", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sheet = pd.read_excel(os.environ["TABULA_WORKBOOK"], sheet_name=module.SHEET, header=0)

    extracted = module.tabula_table(sheet)

    pd.testing.assert_frame_equal(extracted, PUBLISHED, check_dtype=False, rtol=1e-9)
