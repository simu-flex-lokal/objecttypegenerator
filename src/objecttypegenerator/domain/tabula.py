"""TABULA archetypes of the German residential stock: per building type, construction-year class and refurbishment
variant the U-value and reference area of each envelope element and the g-value of the windows (IWU,
``data/tabula/source.txt``)."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum

import numpy as np

from objecttypegenerator.domain.arrays import FloatArray, IntArray
from objecttypegenerator.domain.errors import InputValidationError, ParameterError


class Element(IntEnum):
    """Envelope element class; walls include doors, roofs the upper ceiling."""

    WALL = 0
    ROOF = 1
    FLOOR = 2
    WINDOW = 3


class Variant(IntEnum):
    """TABULA refurbishment variant .001–.003 of a building."""

    EXISTING = 1
    USUAL_REFURBISHMENT = 2
    ADVANCED_REFURBISHMENT = 3


# TABULA has no national generic building of these types for every construction-year class: terraced houses
# before 1860, apartment blocks before 1860 and from 1979 take the class of the closest type.
SUBSTITUTE_TYPES = {"TH": "SFH", "AB": "MFH"}


@dataclass(frozen=True)
class TabulaTable:
    """One row per archetype and variant, sorted by archetype with the variants 1, 2, 3 in consecutive rows.

    ``u_value_w_per_m2k`` and ``area_m2`` have one column per ``Element``; the areas are those of the archetype's
    reference building and equal in all its variants.
    """

    archetype: tuple[str, ...]
    building_type: tuple[str, ...]
    first_year: IntArray
    last_year: IntArray
    variant: IntArray
    u_value_w_per_m2k: FloatArray
    area_m2: FloatArray
    g_value: FloatArray

    def __post_init__(self) -> None:
        if not _has_consecutive_variants(self.archetype, self.variant):
            raise ParameterError("The TABULA table needs the variants 1, 2, 3 of every archetype in consecutive rows")

    def archetype_rows(self, building_types: Sequence[str], years: IntArray) -> IntArray:
        """Row of variant 1 of each building's archetype: the TABULA building of its type whose construction-year
        class contains the year, else of the substitute type (``SUBSTITUTE_TYPES``).

        Raises:
            InputValidationError: If a building fits no class.
        """
        types = np.asarray(building_types, dtype=str)
        rows = self._class_rows(types, years)
        missing = rows < 0
        substitutes = np.array([SUBSTITUTE_TYPES.get(str(kind), str(kind)) for kind in types[missing]], dtype=str)
        rows[missing] = self._class_rows(substitutes, years[missing])
        if (rows < 0).any():
            examples = sorted({f"{kind} {year}" for kind, year in zip(types[rows < 0], years[rows < 0], strict=True)})
            raise InputValidationError(f"No TABULA archetype for building type and year: {examples[:5]}")
        return rows

    def rows_of(self, archetype_rows: IntArray, variants: IntArray) -> IntArray:
        """Rows of the given variants (values of ``Variant``) of the archetypes at ``archetype_rows``."""
        return archetype_rows + variants - Variant.EXISTING

    def window_share(self, rows: IntArray) -> FloatArray:
        """Window area per gross wall area (walls with windows and doors) of the reference building."""
        windows = self.area_m2[rows, Element.WINDOW]
        return windows / (self.area_m2[rows, Element.WALL] + windows)

    def _class_rows(self, types: np.ndarray, years: IntArray) -> IntArray:
        existing = self.variant == Variant.EXISTING
        matches = (
            existing
            & (np.asarray(self.building_type, dtype=str) == types[:, None])
            & (self.first_year <= years[:, None])
            & (years[:, None] <= self.last_year)
        )
        return np.where(matches.any(axis=1), matches.argmax(axis=1), -1).astype(np.int64)


def _has_consecutive_variants(archetypes: tuple[str, ...], variants: IntArray) -> bool:
    size = len(Variant)
    if len(variants) % size:
        return False
    blocks = np.asarray(archetypes, dtype=str).reshape(-1, size)
    expected = np.tile([variant.value for variant in Variant], (len(blocks), 1))
    return bool(np.array_equal(variants.reshape(-1, size), expected) and (blocks == blocks[:, :1]).all()
                and len(set(blocks[:, 0])) == len(blocks))
