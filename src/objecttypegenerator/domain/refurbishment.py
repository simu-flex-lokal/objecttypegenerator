"""The refurbishment state of the stock: per building and envelope element one TABULA variant, drawn with shares per
construction period."""

from dataclasses import dataclass

import numpy as np

from objecttypegenerator.domain.arrays import FloatArray, IntArray
from objecttypegenerator.domain.categories import ConstructionPeriod
from objecttypegenerator.domain.errors import ParameterError
from objecttypegenerator.domain.tabula import Element, Variant

SHARE_TOLERANCE = 1e-9


@dataclass(frozen=True)
class RefurbishmentShares:
    """Shares of the variants per construction period, element and variant: shape (``ConstructionPeriod``,
    ``Element``, ``Variant``), each row summing to 1."""

    shares: FloatArray

    def __post_init__(self) -> None:
        shape = (len(ConstructionPeriod), len(Element), len(Variant))
        if self.shares.shape != shape:
            raise ParameterError(f"Refurbishment shares need the shape {shape}, got {self.shares.shape}")
        if (self.shares < 0).any() or not np.allclose(self.shares.sum(axis=-1), 1.0, atol=SHARE_TOLERANCE):
            raise ParameterError("Refurbishment shares must be non-negative and sum to 1 per period and element")


def draw_variants(periods: IntArray, shares: RefurbishmentShares, *, rng: np.random.Generator) -> IntArray:
    """One variant (``Variant`` value) per building and element, shape (buildings, ``Element``)."""
    cumulative = shares.shares[periods].cumsum(axis=-1)
    draws = rng.random((len(periods), len(Element), 1))
    chosen = np.minimum((draws >= cumulative).sum(axis=-1), len(Variant) - 1)
    return (chosen + Variant.EXISTING).astype(np.int64)
