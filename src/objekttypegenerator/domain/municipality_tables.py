"""Values per Gemeinde, looked up by Gemeindeschlüssel (8-digit AGS)."""

from dataclasses import dataclass
from functools import cached_property
from typing import Sequence

import numpy as np

from objekttypegenerator.domain.arrays import FloatArray, IntArray
from objekttypegenerator.domain.errors import UnknownMunicipalityError


@dataclass(frozen=True)
class MunicipalityIndex:
    """Row positions of Gemeinden in the census arrays."""

    ags: tuple[str, ...]

    @cached_property
    def _positions(self) -> dict[str, int]:
        return {key: position for position, key in enumerate(self.ags)}

    def __len__(self) -> int:
        return len(self.ags)

    def positions(self, ags: Sequence[str]) -> IntArray:
        unknown = sorted(set(ags) - self._positions.keys())
        if unknown:
            raise UnknownMunicipalityError(f"Gemeindeschlüssel not in the census data: {unknown[:10]}")
        return np.array([self._positions[key] for key in ags], dtype=np.int64)

    def land_codes(self) -> tuple[str, ...]:
        """Bundesland of every Gemeinde: the first two digits of the AGS."""
        return tuple(key[:2] for key in self.ags)


@dataclass(frozen=True)
class MunicipalityTable:
    """An array whose first dimension is the Gemeinde."""

    index: MunicipalityIndex
    values: np.ndarray

    def __post_init__(self) -> None:
        if self.values.shape[0] != len(self.index):
            raise ValueError("One row per Gemeinde is required")

    def lookup(self, ags: Sequence[str]) -> np.ndarray:
        return self.values[self.index.positions(ags)]


def summed_per_land(index: MunicipalityIndex, values: FloatArray) -> FloatArray:
    """Sum over all Gemeinden of the same Bundesland, returned per Gemeinde; unknown (NaN) values are skipped."""
    lands, land_of_row = np.unique(index.land_codes(), return_inverse=True)
    sums = np.zeros((len(lands),) + values.shape[1:])
    np.add.at(sums, land_of_row, np.nan_to_num(values))
    return sums[land_of_row]
