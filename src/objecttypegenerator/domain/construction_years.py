"""Concrete construction years drawn within the InfDB construction-year classes.

InfDB stores Zensus classes such as ``"1991-2000"`` whose bounds do not match the KfW Baualtersklassen
(1994/1995, 2001/2002). Drawing one year uniformly within the class splits overlapping classes onto the
KfW classes proportionally to their years.
"""

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from objecttypegenerator.domain.arrays import IntArray
from objecttypegenerator.domain.errors import InputValidationError

INFDB_YEAR_CLASSES = (
    "-1919",
    "1919-1948",
    "1949-1978",
    "1979-1990",
    "1991-2000",
    "2001-2010",
    "2011-2019",
    "2020-",
)


@dataclass(frozen=True)
class YearBounds:
    """Years used for the open-ended classes ``"-1919"`` and ``"2020-"``."""

    earliest: int
    latest: int


def sample_construction_years(classes: Sequence[str], *, bounds: YearBounds, rng: np.random.Generator) -> IntArray:
    """Draws one year per building, uniformly within its InfDB class."""
    ranges = np.array([year_range_of(year_class, bounds) for year_class in classes], dtype=np.int64).reshape(-1, 2)
    return rng.integers(ranges[:, 0], ranges[:, 1], endpoint=True).astype(np.int64)


def year_range_of(year_class: str, bounds: YearBounds) -> tuple[int, int]:
    """First and last year of an InfDB class; ``"-1919"`` ends in 1918."""
    if year_class not in INFDB_YEAR_CLASSES:
        raise InputValidationError(f"Unknown construction year class: {year_class!r}")
    first, last = year_class.split("-")
    if not first:
        return bounds.earliest, int(last) - 1
    if not last:
        return int(first), bounds.latest
    return int(first), int(last)
