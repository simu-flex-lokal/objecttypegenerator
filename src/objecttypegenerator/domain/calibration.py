"""Cross matrices by iterative proportional fitting (PLANNING.md, section T, step 4 and extension E2).

KfW publishes the share of households owning a technology only per single grouping (house type × tenure,
Gemeindetyp, Baualtersklasse), never crossed. We look for rates ``p`` over all axes whose household-weighted
means reproduce every published margin. This is ordinary IPF on the count table ``N · p``; its solution is
the main-effects model ``p = α_g · β_r (· γ_a)``, independent of the start value and of the margin order.

KfW values are rounded, so the weighted totals of the margins differ slightly. Every margin is therefore
scaled beforehand to the published share of all households ("Alle").
"""

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from objecttypegenerator.domain.arrays import FloatArray
from objecttypegenerator.domain.categories import Axis
from objecttypegenerator.domain.errors import CalibrationError, ParameterError
from objecttypegenerator.domain.tensors import AxisTensor

_PROBABILITY_SLACK = 1e-12


@dataclass(frozen=True)
class Margin:
    """Published shares of households with the technology, per category of ``axes``."""

    axes: tuple[Axis, ...]
    shares: FloatArray
    source: str = ""

    def __post_init__(self) -> None:
        AxisTensor(self.axes, self.shares)
        if np.any(self.shares < 0) or np.any(self.shares > 1):
            raise ParameterError(f"Margin shares must lie in [0, 1]: {self.source or self.axes}")

    @property
    def tensor(self) -> AxisTensor:
        return AxisTensor(self.axes, self.shares)


@dataclass(frozen=True)
class CalibrationSettings:
    tolerance: float = 1e-10
    max_iterations: int = 1000


@dataclass(frozen=True)
class CalibrationResult:
    """Calibrated rates plus the factor each margin was scaled with to match the total."""

    rates: AxisTensor
    scale_factors: tuple[float, ...]
    iterations: int


def calibrate(
    weights: AxisTensor,
    margins: Sequence[Margin],
    *,
    target_total: float,
    settings: CalibrationSettings,
) -> CalibrationResult:
    """Finds rates over the union of the margin axes that reproduce every (scaled) margin.

    Args:
        weights: Household counts over at least the axes of all margins.
        margins: Published shares; each is scaled so that its weighted mean equals ``target_total``.
        target_total: Share of all households with the technology ("Alle").
        settings: Convergence tolerance on the largest margin residual and iteration limit.

    Raises:
        CalibrationError: A margin category has no weight, IPF does not converge, or a rate exceeds 1.
    """
    weights = weights.summed_to([axis for margin in margins for axis in margin.axes])
    _require_weight_in_every_margin_category(weights, margins)
    scale_factors = tuple(target_total / _weighted_mean(weights, margin.tensor) for margin in margins)
    targets = [_scaled(margin, factor) for margin, factor in zip(margins, scale_factors, strict=True)]
    rates = AxisTensor(weights.axes, np.full(weights.values.shape, target_total))
    for iteration in range(1, settings.max_iterations + 1):
        rates = _fitted_to_all(weights, rates, targets)
        if _largest_residual(weights, rates, targets) <= settings.tolerance:
            return CalibrationResult(_probabilities(rates), scale_factors, iteration)
    raise CalibrationError(f"IPF did not converge within {settings.max_iterations} iterations")


def _require_weight_in_every_margin_category(weights: AxisTensor, margins: Sequence[Margin]) -> None:
    for margin in margins:
        if np.any(weights.summed_to(margin.axes).values <= 0):
            raise CalibrationError(f"A category of margin {margin.source or margin.axes} has no household weight")


def _weighted_mean(weights: AxisTensor, shares: AxisTensor) -> float:
    return float(np.sum(weights.summed_to(shares.axes).values * shares.values) / np.sum(weights.values))


def _scaled(margin: Margin, factor: float) -> AxisTensor:
    return AxisTensor(margin.axes, margin.shares * factor)


def _fitted_to_all(weights: AxisTensor, rates: AxisTensor, targets: Sequence[AxisTensor]) -> AxisTensor:
    for target in targets:
        correction = target.values / _margin_of(weights, rates, target.axes)
        rates = rates.times(AxisTensor(target.axes, correction))
    return rates


def _largest_residual(weights: AxisTensor, rates: AxisTensor, targets: Sequence[AxisTensor]) -> float:
    return max(float(np.max(np.abs(_margin_of(weights, rates, t.axes) - t.values))) for t in targets)


def _margin_of(weights: AxisTensor, rates: AxisTensor, axes: tuple[Axis, ...]) -> FloatArray:
    """Household-weighted mean of the rates per category of ``axes``."""
    return weights.times(rates).summed_to(axes).values / weights.summed_to(axes).values


def _probabilities(rates: AxisTensor) -> AxisTensor:
    largest = float(np.max(rates.values))
    if largest > 1 + _PROBABILITY_SLACK:
        raise CalibrationError(f"Calibrated rate {largest:.3f} exceeds 1; the margins are incompatible")
    return AxisTensor(rates.axes, np.minimum(rates.values, 1.0))
