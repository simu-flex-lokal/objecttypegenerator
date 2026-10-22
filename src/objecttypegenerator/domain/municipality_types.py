"""Stadt- und Gemeindetyp per Gemeinde (PLANNING.md, T5).

Assumption (documented in PLANNING.md): the KfW footnote only names population thresholds – Landgemeinde
< 5 000, Kleinstadt 5 000 to < 20 000, Mittelstadt 20 000 to < 100 000, Großstadt ≥ 100 000 inhabitants.
The official BBSR typology additionally uses Gemeindeverbände and zentralörtliche Funktion; it is not used.
Population is estimated from Zensus 5000H-2002 as Σ household size × households (6+ counted as 6.5),
i.e. persons in private households. A BBSR file can replace this classifier by producing the same
``MunicipalityTable`` of types.
"""

import numpy as np

from objecttypegenerator.domain.arrays import FloatArray, IntArray
from objecttypegenerator.domain.census import HouseholdSizeCounts
from objecttypegenerator.domain.municipality_tables import MunicipalityTable

POPULATION_THRESHOLDS = np.array([5_000, 20_000, 100_000])

# Persons per household size class 1 … 6+; 6.5 is the assumed mean of the open class "6 und mehr".
PERSONS_PER_SIZE_CLASS_FOR_POPULATION = np.array([1, 2, 3, 4, 5, 6.5])


def classify_municipalities(counts: HouseholdSizeCounts) -> MunicipalityTable:
    population = estimate_population(counts)
    return MunicipalityTable(counts.municipalities, classify_by_population(population))


def estimate_population(counts: HouseholdSizeCounts) -> FloatArray:
    """Persons in private households per Gemeinde."""
    return np.nansum(counts.counts * PERSONS_PER_SIZE_CLASS_FOR_POPULATION, axis=(1, 2))


def classify_by_population(population: FloatArray) -> IntArray:
    return np.searchsorted(POPULATION_THRESHOLDS, population, side="right").astype(np.int64)
