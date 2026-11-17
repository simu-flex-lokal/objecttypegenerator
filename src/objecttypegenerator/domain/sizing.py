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


PV_SIZE_CLASS_EDGES_KWP = (0.0, 1.0, 2.0, 5.0, 10.0, 15.0, 20.0, 30.0)
_POOL_SIZE = 50_000  # draws that represent the size distribution when fitting systems to roofs
_MAX_TILT_PER_KWP = 2.0  # upper bound of the shift towards larger classes; far beyond what is ever needed


def size_pv(
    present: BoolArray,
    house_types: IntArray,
    distributions: Mapping[HouseType, Distribution],
    *,
    rng: np.random.Generator,
    max_kwp: FloatArray | None = None,
    class_edges_kwp: tuple[float, ...] = PV_SIZE_CLASS_EDGES_KWP,
) -> FloatArray:
    """PV peak power in kWp, drawn per house type.

    Without ``max_kwp`` (roof potential per building) the size is drawn from the distribution. With it, the systems
    are fitted to the roofs (``fit_to_roofs``): no system exceeds its roof, and the PV power of the house type stays
    what the distribution gives. Buildings whose roof potential is missing (NaN) or not positive are unrestricted.
    """
    sizes = np.full(len(present), np.nan)
    for house_type, distribution in distributions.items():
        selected = present & (house_types == house_type)
        if max_kwp is None:
            sizes[selected] = distribution.sample(int(selected.sum()), rng)
        else:
            sizes[selected] = fit_to_roofs(distribution, max_kwp[selected], class_edges_kwp, rng=rng)
    return sizes


def fit_to_roofs(
    distribution: Distribution, roof_kwp: FloatArray, class_edges_kwp: tuple[float, ...], *, rng: np.random.Generator
) -> FloatArray:
    """Sizes of PV systems on the given roofs, drawn by size class.

    1. The distribution is split into size classes (``class_edges_kwp``, e.g. 0–1–2–5–10–15–20–30 kWp) with their
       shares q_k.
    2. A building may take every class that does not start above its roof potential. Within the class the size is
       drawn from the distribution and limited to the roof potential (the roof is then fully used).
    3. Small roofs cannot take the large classes. So that their power is not lost, the class choice is shifted
       towards larger classes, P(k | building) ∝ q_k · exp(θ · c_k) with c_k the class midpoint in kWp. θ ≥ 0 is the
       smallest value at which the expected total equals n · mean of the distribution, so big roofs take what small
       roofs cannot. If even that falls short, θ stays at its upper bound: every building takes its largest possible
       class and the roofs are used as far as possible.
    """
    n = len(roof_kwp)
    if n == 0:
        return np.empty(0)
    pool = np.sort(distribution.sample(_POOL_SIZE, rng))
    edges = np.asarray(class_edges_kwp, dtype=np.float64)
    if pool[0] <= edges[0]:
        edges = np.concatenate([[pool[0] - 1e-9], edges])
    if pool[-1] > edges[-1]:
        edges = np.concatenate([edges, [pool[-1]]])
    lower, upper = edges[:-1], edges[1:]
    start, stop = np.searchsorted(pool, lower, side="right"), np.searchsorted(pool, upper, side="right")
    share = (stop - start) / len(pool)  # pool[start_k:stop_k] are the sizes of class k
    roof = np.where(np.isfinite(roof_kwp) & (roof_kwp > 0), roof_kwp, np.inf)

    allowed = (lower[None, :] <= roof[:, None]) & (share[None, :] > 0)
    no_class = ~allowed.any(axis=1)  # roof below every size of the distribution: the roof is filled
    expected = _mean_size_on_roof(pool, start, stop, roof)
    log_share = np.log(np.where(share > 0, share, 1.0))
    midpoint = (lower + upper) / 2

    def class_probabilities(tilt: float) -> FloatArray:
        log_weight = np.where(allowed, log_share + tilt * midpoint, -np.inf)
        log_weight[no_class] = 0.0
        weight = np.exp(log_weight - log_weight.max(axis=1, keepdims=True))
        return weight / weight.sum(axis=1, keepdims=True)

    def expected_total(tilt: float) -> float:
        on_class = (class_probabilities(tilt) * np.where(allowed, expected, 0.0)).sum(axis=1)
        return float(np.where(no_class, roof, on_class).sum())

    target = n * float(pool.mean()) * (1 - 1e-9)  # tolerance: unrestricted roofs reach the mean exactly
    low, high = 0.0, _MAX_TILT_PER_KWP
    if expected_total(low) >= target:
        tilt = low
    elif expected_total(high) <= target:
        tilt = high
    else:
        for _ in range(40):
            middle = (low + high) / 2
            low, high = (middle, high) if expected_total(middle) < target else (low, middle)
        tilt = high

    chosen = (class_probabilities(tilt).cumsum(axis=1) < rng.random(n)[:, None]).sum(axis=1)
    chosen = np.minimum(chosen, len(share) - 1)
    index = start[chosen] + np.floor(rng.random(n) * (stop - start)[chosen]).astype(int)
    sizes = np.minimum(pool[np.clip(index, 0, len(pool) - 1)], roof)
    return np.where(no_class, roof, sizes)


def _mean_size_on_roof(pool: FloatArray, start: IntArray, stop: IntArray, roof: FloatArray) -> FloatArray:
    """E[min(size, roof) | size in class k] per building and class, from the sorted pool."""
    cumulative = np.concatenate([[0.0], np.cumsum(pool)])
    cut = np.clip(np.searchsorted(pool, roof, side="right")[:, None], start[None, :], stop[None, :])
    above = stop[None, :] - cut  # sizes above the roof; they become the roof potential (finite where above > 0)
    total = cumulative[cut] - cumulative[start][None, :] + np.minimum(roof, pool[-1])[:, None] * above
    return total / np.maximum(stop - start, 1)[None, :]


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
