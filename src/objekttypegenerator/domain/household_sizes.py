"""Persons per household (PLANNING.md, section 1).

For a building with H households and P persons, the Zensus 5000H-2002 shares p_k of household sizes
k = 1 … 6+ (for its Gemeinde and dwelling class) define the probability q_s of every size. The building's
sizes are drawn as H independent sizes from q, conditioned on summing to exactly P. Over many buildings this
reproduces the Zensus distribution as far as the persons per building allow; always taking the single most
likely composition would pile all buildings with the same (P, H) onto one composition.

The draw is exact: a partition function Z[h, p] (sum of the probabilities of all ways to place p persons in
h households) gives the conditional probability of the first size, then of the next, and so on.

The open class "6 und mehr" is spread geometrically over 6, 7, 8, … with mean 6.5 (the same assumption as
for the population estimate). Without this tail every larger size would be as likely as the whole class.
"""

from dataclasses import dataclass
from functools import lru_cache
from itertools import chain

import numpy as np

from objekttypegenerator.domain.arrays import BoolArray, FloatArray, IntArray
from objekttypegenerator.domain.census import HouseholdSizeCounts
from objekttypegenerator.domain.municipality_tables import MunicipalityTable, summed_per_land
from objekttypegenerator.domain.municipality_types import PERSONS_PER_SIZE_CLASS_FOR_POPULATION

LARGEST_SIZE_CLASS = 6
SIX_PLUS_MEAN = float(PERSONS_PER_SIZE_CLASS_FOR_POPULATION[-1])
# Ratio q_{s+1} / q_s within the class 6+, chosen so that the class mean is SIX_PLUS_MEAN (geometric tail).
SIX_PLUS_DECAY = (SIX_PLUS_MEAN - LARGEST_SIZE_CLASS) / (SIX_PLUS_MEAN - LARGEST_SIZE_CLASS + 1)
# Sizes without any Zensus household stay possible, but only as a last resort.
MINIMUM_SIZE_PROBABILITY = 1e-12


@dataclass(frozen=True)
class RawOccupancy:
    """Occupancy as modelled by InfDB; ``households`` is NaN where InfDB has no value."""

    occupants: IntArray
    households: FloatArray
    cell_mean_household_size: FloatArray


@dataclass(frozen=True)
class Occupancy:
    occupants: IntArray
    households: IntArray
    reestimated: BoolArray


@dataclass(frozen=True)
class Households:
    """One entry per household; ``building_index`` points into the building arrays."""

    building_index: IntArray
    persons: IntArray


def resolve_size_shares(counts: HouseholdSizeCounts, *, min_households: int) -> MunicipalityTable:
    """Household-size shares per Gemeinde and dwelling class, shape ``(m, 5, 6)``.

    Uses the Gemeinde if its six counts are known and sum to at least ``min_households``; otherwise the
    Bundesland (summed over its Gemeinden); otherwise Germany.
    """
    local, land = counts.counts, summed_per_land(counts.municipalities, counts.counts)
    use_local = ~np.isnan(local).any(axis=-1) & (np.nansum(local, axis=-1) >= min_households)
    use_land = land.sum(axis=-1) >= min_households
    chosen = np.where(use_local[..., None], local, np.where(use_land[..., None], land, counts.national))
    return MunicipalityTable(counts.municipalities, chosen / chosen.sum(axis=-1, keepdims=True))


def mean_household_sizes(counts: HouseholdSizeCounts) -> MunicipalityTable:
    """Mean persons per household per Gemeinde; Germany where the Gemeinde has no known households."""
    households = np.nansum(counts.counts, axis=(1, 2))
    persons = np.nansum(counts.counts * PERSONS_PER_SIZE_CLASS_FOR_POPULATION, axis=(1, 2))
    national = np.sum(counts.national * PERSONS_PER_SIZE_CLASS_FOR_POPULATION) / np.sum(counts.national)
    return MunicipalityTable(counts.municipalities, np.where(households > 0, persons / np.maximum(households, 1),
                                                             national))


def normalize_occupancy(raw: RawOccupancy, municipality_mean_size: FloatArray, *, max_mean_size: float) -> Occupancy:
    """Re-estimates missing or implausible household counts and enforces ``1 ≤ H ≤ P``.

    InfDB computes ``GREATEST(ROUND(occupants / cell mean), 1)``, which yields 1 when the cell mean is
    missing. Counts with more than ``max_mean_size`` persons per household are therefore re-estimated from
    the cell mean, or the Gemeinde mean where the cell has none.
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        implausible = np.isnan(raw.households) | (raw.occupants / raw.households > max_mean_size)
    mean_size = np.where(np.isnan(raw.cell_mean_household_size), municipality_mean_size, raw.cell_mean_household_size)
    estimate = np.maximum(1, np.round(raw.occupants / mean_size))
    households = np.where(implausible, estimate, raw.households)
    return Occupancy(raw.occupants, np.minimum(households, raw.occupants).astype(np.int64), implausible)


def assign_household_sizes(occupancy: Occupancy, size_shares: FloatArray, *, rng: np.random.Generator) -> Households:
    """Splits every building's occupants into its households; ``size_shares`` has shape ``(n, 6)``."""
    sizes = [
        sample_household_sizes(int(persons), int(households), tuple(shares), rng=rng)
        for persons, households, shares in zip(occupancy.occupants, occupancy.households, size_shares, strict=True)
    ]
    building_index = np.repeat(np.arange(len(sizes)), occupancy.households)
    persons = np.fromiter(chain.from_iterable(sizes), dtype=np.int64, count=len(building_index))
    return Households(building_index, persons)


def sample_household_sizes(
    persons: int, households: int, shares: tuple[float, ...], *, rng: np.random.Generator
) -> tuple[int, ...]:
    """Household sizes of one building (ascending), drawn given that they sum to ``persons``."""
    if not 1 <= households <= persons:
        raise ValueError(f"Expected 1 ≤ households ≤ persons, got {households} households, {persons} persons")
    if households == 1:
        return (persons,)
    probabilities, partition = _partition_table(persons, households, shares)
    return _drawn_sizes(probabilities, partition, persons, rng=rng)


def size_probabilities(shares: tuple[float, ...], *, largest_size: int) -> FloatArray:
    """q_s for s = 1 … ``largest_size``; the share of 6+ decays geometrically over 6, 7, …"""
    sizes = np.arange(1, largest_size + 1)
    share_of_class = np.asarray(shares)[np.minimum(sizes, LARGEST_SIZE_CLASS) - 1]
    within_six_plus = np.where(sizes >= LARGEST_SIZE_CLASS,
                               (1 - SIX_PLUS_DECAY) * SIX_PLUS_DECAY ** np.maximum(sizes - LARGEST_SIZE_CLASS, 0), 1.0)
    return np.maximum(share_of_class * within_six_plus, MINIMUM_SIZE_PROBABILITY)


@lru_cache(maxsize=65_536)
def _partition_table(persons: int, households: int, shares: tuple[float, ...]) -> tuple[FloatArray, FloatArray]:
    """``partition[h, p]`` ∝ probability that h households hold exactly p persons (each row rescaled, which leaves
    the conditional draws unchanged and avoids underflow for large buildings)."""
    probabilities = size_probabilities(shares, largest_size=persons)
    by_size = np.concatenate([[0.0], probabilities])
    partition = np.zeros((households + 1, persons + 1))
    partition[0, 0] = 1.0
    for row in range(1, households + 1):
        convolved = np.convolve(partition[row - 1], by_size)[: persons + 1]
        partition[row] = convolved / convolved.max()
    probabilities.setflags(write=False)
    partition.setflags(write=False)
    return probabilities, partition


def _drawn_sizes(
    probabilities: FloatArray, partition: FloatArray, persons: int, *, rng: np.random.Generator
) -> tuple[int, ...]:
    """Draws one size after the other from its conditional distribution given the persons still to place."""
    sizes = []
    for remaining_households in range(partition.shape[0] - 1, 0, -1):
        candidates = np.arange(1, persons - remaining_households + 2)
        weights = probabilities[candidates - 1] * partition[remaining_households - 1, persons - candidates]
        size = int(candidates[np.searchsorted(np.cumsum(weights), rng.random() * weights.sum(), side="right")])
        sizes.append(size)
        persons -= size
    return tuple(sorted(sizes))
