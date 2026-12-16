"""Draws of technologies per building or household (PLANNING.md, section T, steps 5–6): Bernoulli draws, or exactly
a given number of units where the count of a technology is known.

Every unit (building or household) carries, per axis, the probability of each category: one-hot where the
category is known, ``(q, 1 - q)`` for the tenure of a building with owner share q. The unit's probability
is the contraction of the calibrated rates with these vectors, i.e. the q-mixing of step 5.
"""

from dataclasses import dataclass
from string import ascii_lowercase
from typing import Callable, Mapping, Sequence

import numpy as np

from objecttypegenerator.domain.arrays import BoolArray, FloatArray, IntArray
from objecttypegenerator.domain.categories import Axis
from objecttypegenerator.domain.errors import CalibrationError
from objecttypegenerator.domain.technologies import (
    CalibratedTechnology,
    ExcludedBy,
    FixedConditionalTechnology,
    Independent,
    Requires,
    TechnologySpec,
    UnitLevel,
    parent_of,
)
from objecttypegenerator.domain.tensors import AxisTensor

_PROBABILITY_SLACK = 1e-9


@dataclass(frozen=True)
class UnitAttributes:
    """Category probabilities per unit, shape ``(n, axis.size)`` for every axis."""

    shares: Mapping[Axis, FloatArray]

    def __len__(self) -> int:
        return len(next(iter(self.shares.values())))


@dataclass(frozen=True)
class Units:
    """Buildings and their households; ``building_index`` maps every household to its building."""

    buildings: UnitAttributes
    households: UnitAttributes
    building_index: IntArray

    def at(self, level: UnitLevel) -> UnitAttributes:
        return self.buildings if level is UnitLevel.BUILDING else self.households


@dataclass(frozen=True)
class Draw:
    """Outcome per unit plus the unconditional probability p_t it was drawn with."""

    present: BoolArray
    probability: FloatArray
    level: UnitLevel

    def for_households(self, building_index: IntArray) -> "Draw":
        """A building draw repeated for each household of the building."""
        if self.level is UnitLevel.HOUSEHOLD:
            return self
        return Draw(self.present[building_index], self.probability[building_index], UnitLevel.HOUSEHOLD)

    def for_buildings(self, building_index: IntArray, buildings: int) -> "Draw":
        """A household draw seen from the buildings: present where one of the building's households has it, with the
        probability that at least one has it (the households drawn independently)."""
        if self.level is UnitLevel.BUILDING:
            return self
        present = np.bincount(building_index, weights=self.present, minlength=buildings) > 0
        none_has_it = np.ones(buildings)
        np.multiply.at(none_has_it, building_index, 1 - self.probability)
        return Draw(present, 1 - none_has_it, UnitLevel.BUILDING)


def one_hot(categories: IntArray, size: int) -> FloatArray:
    return np.eye(size)[categories]


def distribute_technologies(
    specs: Sequence[TechnologySpec],
    rates: Mapping[str, AxisTensor],
    units: Units,
    *,
    rng_for: Callable[[str], np.random.Generator],
    counts: Mapping[str, int] | None = None,
    allowed: Mapping[str, BoolArray] | None = None,
) -> dict[str, Draw]:
    """Draws every technology in the given (dependency) order, each at its own unit level.

    Args:
        specs: Technologies ordered so that parents come first (see ``distribution_order``).
        rates: Calibrated rates of every ``CalibratedTechnology``.
        units: Category probabilities of buildings and households.
        rng_for: Independent random generator per technology name.
        counts: Number of units per technology where it is known; the others are Bernoulli draws.
        allowed: Per technology name, the units (at the technology's unit level) that can have it at all, e.g.
            buildings with a suitable roof for rooftop PV. Missing names: every unit.
    """
    draws: dict[str, Draw] = {}
    for spec in specs:
        parents = {name: _at_level(draws[name], spec.unit, units) for name in parent_of(spec)}
        probability = technology_probability(spec, units.at(spec.unit), rates=rates, parents=parents)
        draws[spec.name] = draw_technology(spec, probability, parents, rng=rng_for(spec.name),
                                           count=(counts or {}).get(spec.name),
                                           allowed=(allowed or {}).get(spec.name))
    return draws


def technology_probability(
    spec: TechnologySpec,
    units: UnitAttributes,
    *,
    rates: Mapping[str, AxisTensor],
    parents: Mapping[str, Draw],
) -> FloatArray:
    """Unconditional probability p_t of every unit."""
    match spec:
        case CalibratedTechnology():
            return unit_probability(rates[spec.name], units)
        case FixedConditionalTechnology():
            return _any_probability(parents, spec.prerequisites) * unit_probability(spec.probability, units)


def unit_probability(rates: AxisTensor, units: UnitAttributes) -> FloatArray:
    """The rate of every unit: the rates contracted with the unit's category probabilities."""
    if not rates.axes:
        return np.full(len(units), float(rates.values))
    letters = ascii_lowercase[: len(rates.axes)]
    subscripts = f"{letters}," + ",".join(f"n{letter}" for letter in letters) + "->n"
    return np.einsum(subscripts, rates.values, *(units.shares[axis] for axis in rates.axes))


def draw_technology(
    spec: TechnologySpec,
    probability: FloatArray,
    parents: Mapping[str, Draw],
    *,
    rng: np.random.Generator,
    count: int | None = None,
    allowed: BoolArray | None = None,
) -> Draw:
    """Draw with the conditional probability implied by the technology's dependency: Bernoulli, or exactly ``count``
    units weighted by that probability (fewer if not enough units are eligible).

    Units outside ``allowed`` never get the technology. The conditional probabilities of the allowed units are
    scaled up so that the expected number of units with the technology stays the calibrated one.
    """
    eligible, conditional = _conditional_on_parent(spec, probability, parents)
    if allowed is not None:
        conditional = _scaled_to_keep_expectation(conditional, eligible, allowed)
        eligible = eligible & allowed
    if np.any(conditional > 1 + _PROBABILITY_SLACK):
        raise CalibrationError(f"{spec.name}: conditional probability {conditional.max():.3f} exceeds 1")
    if count is None:
        return Draw(eligible & (rng.random(len(probability)) < conditional), probability, spec.unit)
    return Draw(_exactly(count, np.where(eligible, conditional, 0.0), rng), probability, spec.unit)


def _exactly(count: int, weights: FloatArray, rng: np.random.Generator) -> BoolArray:
    present = np.zeros(len(weights), dtype=bool)
    candidates = np.flatnonzero(weights > 0)
    if len(candidates):
        present[rng.choice(candidates, size=min(count, len(candidates)), replace=False,
                           p=weights[candidates] / weights[candidates].sum())] = True
    return present


def _conditional_on_parent(
    spec: TechnologySpec, probability: FloatArray, parents: Mapping[str, Draw]
) -> tuple[BoolArray, FloatArray]:
    match spec:
        case FixedConditionalTechnology(prerequisites=prerequisites):
            present = np.logical_or.reduce([parents[name].present for name in prerequisites])
            return present, _ratio(probability, _any_probability(parents, prerequisites))
        case CalibratedTechnology(dependency=Requires(prerequisite=prerequisite)):
            parent = parents[prerequisite]
            return parent.present, _ratio(probability, parent.probability)
        case CalibratedTechnology(dependency=ExcludedBy(excluder=excluder)):
            parent = parents[excluder]
            return ~parent.present, _ratio(probability, 1 - parent.probability)
        case CalibratedTechnology(dependency=Independent()):
            return np.ones(len(probability), dtype=bool), probability
    raise TypeError(f"Unsupported technology specification: {spec!r}")


def _scaled_to_keep_expectation(conditional: FloatArray, eligible: BoolArray, allowed: BoolArray) -> FloatArray:
    expected = conditional[eligible].sum()
    kept = conditional[eligible & allowed].sum()
    return conditional * (expected / kept) if kept > 0 else conditional


def _ratio(numerator: FloatArray, denominator: FloatArray) -> FloatArray:
    """numerator / denominator, with 0 / 0 = 0 and x / 0 = inf for x > 0 (which then fails the ≤ 1 check)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(numerator > 0, numerator / denominator, 0.0)


def _any_probability(parents: Mapping[str, Draw], names: Sequence[str]) -> FloatArray:
    """Probability that at least one of the named parents is present, the parents drawn independently."""
    return 1 - np.prod([1 - parents[name].probability for name in names], axis=0)


def _at_level(draw: Draw, level: UnitLevel, units: Units) -> Draw:
    """A parent seen from the child's unit level: building parents repeated for each household, household parents
    per building."""
    if level is UnitLevel.HOUSEHOLD:
        return draw.for_households(units.building_index)
    return draw.for_buildings(units.building_index, len(units.buildings))
