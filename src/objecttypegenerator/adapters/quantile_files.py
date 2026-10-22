"""Empirical size distributions stored as quantile files (written by ``derive-mastr``, read for every run)."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from objecttypegenerator.application.settings import SizingSettings
from objecttypegenerator.domain.arrays import FloatArray
from objecttypegenerator.domain.categories import HouseType
from objecttypegenerator.domain.sizing import EmpiricalQuantiles

PV_KWP_FILE = "mastr_pv_kwp.csv"
BATTERY_RATIO_FILE = "mastr_battery_kwh_per_kwp.csv"
BALCONY_PV_KWP_FILE = "mastr_balcony_pv_kwp.csv"
QUANTILE_LEVELS = 1001
VALUE_COLUMN = "value"


def write_quantiles(path: Path, samples: FloatArray) -> None:
    levels = np.linspace(0.0, 1.0, QUANTILE_LEVELS)
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"level": levels, VALUE_COLUMN: np.quantile(samples, levels)}).to_csv(path, index=False)


def read_quantiles(path: Path) -> EmpiricalQuantiles:
    return EmpiricalQuantiles(pd.read_csv(path)[VALUE_COLUMN].to_numpy(dtype=np.float64))


def with_derived_distributions(sizing: SizingSettings, directory: Path) -> SizingSettings:
    """Replaces the fallback distributions by MaStR quantiles where the files exist.

    MaStR has no house type, so the PV distribution applies to EFH/ZFH and MFH alike.
    """
    if (directory / PV_KWP_FILE).exists():
        pv = read_quantiles(directory / PV_KWP_FILE)
        sizing = replace(sizing, pv_kwp={house_type: pv for house_type in HouseType})
    if (directory / BATTERY_RATIO_FILE).exists():
        sizing = replace(sizing, battery_kwh_per_kwp=read_quantiles(directory / BATTERY_RATIO_FILE))
    if (directory / BALCONY_PV_KWP_FILE).exists():
        sizing = replace(sizing, balcony_pv_kwp=read_quantiles(directory / BALCONY_PV_KWP_FILE))
    return sizing
