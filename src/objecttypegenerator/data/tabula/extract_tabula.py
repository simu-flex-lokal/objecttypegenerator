"""Extracts ``tabula_de.csv`` from the IWU workbook ``tabula-calculator.xlsx`` (see ``source.txt``).

    uv run --with openpyxl python src/objecttypegenerator/data/tabula/extract_tabula.py tabula-calculator.xlsx

One row per national generic German residential building ``DE.N.<SFH|TH|MFH|AB>.<class>.Gen`` and refurbishment
variant .001–.003. Per element class the U-value is the area-weighted b·U of the reference building's elements plus
its thermal bridging surcharge ΔU_TB, so that Σ U·A over the reference building's areas equals TABULA's H_tr
(TABULA Common Calculation Method: H_tr = Σ b·U·A + ΔU_TB·ΣA).
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SHEET = "Calc.Set.Building"
NATIONAL_GENERIC = r"^DE\.N\.(SFH|TH|MFH|AB)\.\d{2}\.Gen\.ReEx\.001\.00[123]$"
ELEMENT_CLASSES = {
    "wall": ("Wall_1", "Wall_2", "Wall_3", "Door_1"),
    "roof": ("Roof_1", "Roof_2"),
    "floor": ("Floor_1", "Floor_2"),
    "window": ("Window_1", "Window_2"),
}
RELATIVE_TOLERANCE = 1e-9
FLOAT_FORMAT = "%.10g"
OUTPUT = Path(__file__).with_name("tabula_de.csv")


def main() -> None:
    """Reads the workbook named on the command line and writes ``tabula_de.csv`` next to this script."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("workbook", type=Path)
    workbook = parser.parse_args().workbook
    table = tabula_table(pd.read_excel(workbook, sheet_name=SHEET, header=0))
    table.to_csv(OUTPUT, index=False, float_format=FLOAT_FORMAT)


def tabula_table(sheet: pd.DataFrame) -> pd.DataFrame:
    """The table of the national generic German buildings from the sheet ``Calc.Set.Building``."""
    rows = sheet[sheet["Code_BuildingVariant"].astype(str).str.fullmatch(NATIONAL_GENERIC)]
    table = pd.DataFrame({
        "archetype": rows["Code_BuildingType"].astype(str),
        "building_type": rows["Code_BuildingSizeClass"].astype(str),
        "first_year": _numbers(rows, "Year1_Building").astype(np.int64),
        "last_year": _numbers(rows, "Year2_Building").astype(np.int64),
        "variant": rows["Code_BuildingVariant"].astype(str).str[-3:].astype(np.int64),
    })
    for element, parts in ELEMENT_CLASSES.items():
        area_m2 = sum(_numbers(rows, f"A_Calc_{part}") for part in parts)
        heat_loss_w_per_k = sum(_numbers(rows, f"H_Transmission_{part}") for part in parts)
        table[f"u_{element}_w_per_m2k"] = heat_loss_w_per_k / area_m2 + _numbers(rows, "delta_U_ThermalBridging")
        table[f"area_{element}_m2"] = area_m2
    table["g_value"] = _numbers(rows, "g_gl_n")
    table["reference_floor_area_m2"] = _numbers(rows, "A_C_Ref")
    table["transmission_w_per_k"] = _numbers(rows, "h_Transmission") * table["reference_floor_area_m2"]
    table["heat_need_kwh_per_m2a"] = _numbers(rows, "q_h_nd")
    _check(table)
    return table.sort_values(["archetype", "variant"], ignore_index=True)


def _numbers(rows: pd.DataFrame, column: str) -> pd.Series:
    return pd.to_numeric(rows[column], errors="coerce").fillna(0.0)


def _check(table: pd.DataFrame) -> None:
    rebuilt = sum(table[f"u_{element}_w_per_m2k"] * table[f"area_{element}_m2"] for element in ELEMENT_CLASSES)
    deviation = (rebuilt / table["transmission_w_per_k"] - 1).abs().max()
    if deviation > RELATIVE_TOLERANCE:
        raise ValueError(f"Σ U·A deviates from TABULA's H_tr by up to {deviation:.2e}")
    if not (table.groupby("archetype")["variant"].apply(sorted).map(tuple) == (1, 2, 3)).all():
        raise ValueError("every archetype needs the variants 1, 2 and 3")


if __name__ == "__main__":
    main()
