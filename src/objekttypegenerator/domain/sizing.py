"""Sizes of the distributed technologies (PLANNING.md, sections 3, 4, 6 and 8; heat pumps: ``heat_load``).

Sizes are NaN where the technology is absent. Placeholders without an agreed source (thermal storage,
fallback ratios) are parameters, not constants, so they stay visible in the run configuration.
"""

from dataclasses import dataclass
from typing import Mapping, Protocol

import numpy as np

from objekttypegenerator.domain.arrays import BoolArray, FloatArray, IntArray
from objekttypegenerator.domain.categories import HouseType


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


@dataclass(frozen=True)
class ThermalStorageRule:
    """Placeholder: heating buffer per kW heat pump plus domestic hot water per person."""

    litres_per_kw: float
    litres_per_person: float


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
) -> FloatArray:
    """PV peak power in kWp, drawn per house type."""
    sizes = np.full(len(present), np.nan)
    for house_type, distribution in distributions.items():
        selected = present & (house_types == house_type)
        sizes[selected] = distribution.sample(int(selected.sum()), rng)
    return sizes


def size_battery(
    present: BoolArray, pv_kwp: FloatArray, ratio: Distribution, *, rng: np.random.Generator
) -> FloatArray:
    """Usable capacity C = P_PV · r in kWh, with r in kWh per kWp."""
    return pv_kwp * sized(present, ratio, rng=rng)


def size_thermal_storage(
    present: BoolArray, heat_pump_kw: FloatArray, persons: FloatArray, *, rule: ThermalStorageRule
) -> FloatArray:
    """Storage volume in litres (placeholder rule, see ``ThermalStorageRule``)."""
    litres = rule.litres_per_kw * heat_pump_kw + rule.litres_per_person * persons
    return np.where(present, litres, np.nan)
