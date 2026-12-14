"""Empirical size distributions and technology counts stored as files (written by
``derive_mastr_distributions``, read for every run)."""

from dataclasses import replace
from pathlib import Path
from typing import Mapping

import numpy as np
import pandas as pd

from objecttypegenerator.application.settings import RunSettings, SizingSettings
from objecttypegenerator.domain.arrays import FloatArray
from objecttypegenerator.domain.categories import HouseType
from objecttypegenerator.domain.sizing import EmpiricalQuantiles

PV_KWP_FILE = "mastr_pv_kwp.csv"
BATTERY_RATIO_FILE = "mastr_battery_kwh_per_kwp.csv"
BALCONY_PV_KWP_FILE = "mastr_balcony_pv_kwp.csv"
COUNTS_FILE = "mastr_counts.csv"
QUANTILE_LEVELS = 1001
VALUE_COLUMN = "value"


def write_quantiles(path: Path, samples: FloatArray) -> None:
    levels = np.linspace(0.0, 1.0, QUANTILE_LEVELS)
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"level": levels, VALUE_COLUMN: np.quantile(samples, levels)}).to_csv(path, index=False)


def read_quantiles(path: Path) -> EmpiricalQuantiles:
    return EmpiricalQuantiles(pd.read_csv(path)[VALUE_COLUMN].to_numpy(dtype=np.float64))


def write_counts(path: Path, counts: Mapping[str, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"technology": list(counts), "count": list(counts.values())}).to_csv(path, index=False)


def read_counts(path: Path) -> dict[str, int]:
    table = pd.read_csv(path)
    return {str(technology): int(count) for technology, count in zip(table["technology"], table["count"], strict=True)}


def with_derived_data(settings: RunSettings, directory: Path, ags: str) -> RunSettings:
    """The settings of one Gemeinde: its size distributions and, where derived for it, its technology counts; counts
    set in ``settings`` for the Gemeinde take precedence."""
    counts_file = directory / ags / COUNTS_FILE
    counts = read_counts(counts_file) if counts_file.exists() else {}
    return replace(settings, sizing=with_derived_distributions(settings.sizing, directory, ags),
                   technology_counts={**settings.technology_counts,
                                      ags: {**counts, **settings.technology_counts.get(ags, {})}})


def with_derived_distributions(sizing: SizingSettings, directory: Path, ags: str | None = None) -> SizingSettings:
    """Replaces the fallback distributions by MaStR quantiles where the files exist: those of the Gemeinde ``ags``,
    else those of Germany.

    MaStR has no house type, so the PV distribution applies to EFH/ZFH and MFH alike.
    """
    def path(file_name: str) -> Path:
        of_municipality = directory / ags / file_name if ags else None
        return of_municipality if of_municipality and of_municipality.exists() else directory / file_name

    if path(PV_KWP_FILE).exists():
        pv = read_quantiles(path(PV_KWP_FILE))
        sizing = replace(sizing, pv_kwp={house_type: pv for house_type in HouseType})
    if path(BATTERY_RATIO_FILE).exists():
        sizing = replace(sizing, battery_kwh_per_kwp=read_quantiles(path(BATTERY_RATIO_FILE)))
    if path(BALCONY_PV_KWP_FILE).exists():
        sizing = replace(sizing, balcony_pv_kwp=read_quantiles(path(BALCONY_PV_KWP_FILE)))
    return sizing
