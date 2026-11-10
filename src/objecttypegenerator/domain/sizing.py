"""Sizes of the distributed technologies (PLANNING.md, sections 3–6 and 8; heat load: ``heat_load``, hot water:
``hot_water``).

Sizes are NaN where the technology is absent. Placeholders without an agreed source (fallback ratios) and planning
choices of the guidelines are parameters, not constants, so they stay visible in the run configuration.
"""

from dataclasses import dataclass
from typing import Mapping, Protocol

import numpy as np

from objecttypegenerator.domain.arrays import BoolArray, FloatArray, IntArray
from objecttypegenerator.domain.categories import HouseType


class Distribution(Protocol):
    def sample(self, size: int, rng: np.random.Generator) -> FloatArray: ...


@dataclass(frozen=True)
class EmpiricalQuantiles:
    """Empirical distribution given by its quantiles at equally spaced probabilities 0 … 1 (e.g. from MaStR)."""

    values: FloatArray

    def __post_init__(self) -> None:
        if len(self.values) < 2 or np.any(np.diff(self.values) < 0):
            raise ValueError("Quantiles must be at least two non-decreasing values")

    def sample(self, size: int, rng: np.random.Generator) -> FloatArray:
        levels = np.linspace(0.0, 1.0, len(self.values))
        return np.interp(rng.random(size), levels, self.values)


@dataclass(frozen=True)
class Uniform:
    low: float
    high: float

    def sample(self, size: int, rng: np.random.Generator) -> FloatArray:
        return rng.uniform(self.low, self.high, size)


@dataclass(frozen=True)
class Fixed:
    value: float

    def sample(self, size: int, rng: np.random.Generator) -> FloatArray:
        return np.full(size, self.value)


HOURS_PER_DAY = 24.0


@dataclass(frozen=True)
class BufferStorageRule:
    """Heating buffer after VDI 4645:2023-04, 8.8.4 (monovalent, up to 50 kW): 20 l per kW for run time, switching
    and defrosting, plus 30 to 40 l per kW and hour of blocking time."""

    litres_per_kw: float = 20.0
    litres_per_kw_and_blocking_hour: float = 35.0


def sized(present: BoolArray, distribution: Distribution, *, rng: np.random.Generator) -> FloatArray:
    sizes = np.full(len(present), np.nan)
    sizes[present] = distribution.sample(int(present.sum()), rng)
    return sizes


def size_pv(
    present: BoolArray,
    house_types: IntArray,
    distributions: Mapping[HouseType, Distribution],
    *,
    rng: np.random.Generator,
    max_kwp: FloatArray | None = None,
) -> FloatArray:
    """PV peak power in kWp, drawn per house type.

    ``max_kwp`` caps the size at each building's roof potential; buildings whose cap is missing (NaN) or not
    positive keep the drawn size, so a run without roof areas is unchanged.
    """
    sizes = np.full(len(present), np.nan)
    for house_type, distribution in distributions.items():
        selected = present & (house_types == house_type)
        sizes[selected] = distribution.sample(int(selected.sum()), rng)
    if max_kwp is not None:
        capped = present & np.isfinite(max_kwp) & (max_kwp > 0)
        sizes[capped] = np.minimum(sizes[capped], max_kwp[capped])
    return sizes


def size_battery(
    present: BoolArray, pv_kwp: FloatArray, ratio: Distribution, *, rng: np.random.Generator
) -> FloatArray:
    """Usable capacity C = P_PV · r in kWh, with r in kWh per kWp."""
    return pv_kwp * sized(present, ratio, rng=rng)


def size_heat_pump(
    heat_load_kw: FloatArray, hot_water_kwh_per_day: FloatArray, *, blocking_hours_per_day: float
) -> FloatArray:
    """VDI 4645:2023-04, equation 5: the heat of a design day for space heating and hot water, delivered outside the
    blocking times of the utility."""
    daily_kwh = HOURS_PER_DAY * heat_load_kw + hot_water_kwh_per_day
    return daily_kwh / (HOURS_PER_DAY - blocking_hours_per_day)


def size_thermal_storage(
    present: BoolArray, heat_pump_kw: FloatArray, hot_water_litres: FloatArray, *, rule: BufferStorageRule,
    blocking_hours_per_day: float,
) -> FloatArray:
    """Volume in litres of the heating buffer (``BufferStorageRule``) plus the hot water storage."""
    litres_per_kw = rule.litres_per_kw + rule.litres_per_kw_and_blocking_hour * blocking_hours_per_day
    return np.where(present, litres_per_kw * heat_pump_kw + hot_water_litres, np.nan)
