"""Arrays whose dimensions are named by category axes (weights, rates, margins)."""

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from objecttypegenerator.domain.arrays import FloatArray
from objecttypegenerator.domain.categories import Axis, canonical_axes


@dataclass(frozen=True)
class AxisTensor:
    """A float array with one dimension per axis; axes are kept in canonical order."""

    axes: tuple[Axis, ...]
    values: FloatArray

    def __post_init__(self) -> None:
        if self.axes != canonical_axes(self.axes):
            raise ValueError(f"Axes must be unique and in canonical order: {self.axes}")
        expected_shape = tuple(axis.size for axis in self.axes)
        if self.values.shape != expected_shape:
            raise ValueError(f"Shape {self.values.shape} does not match axes {self.axes} {expected_shape}")

    @classmethod
    def constant(cls, value: float) -> "AxisTensor":
        """One value for every category: a tensor without axes."""
        return cls((), np.array(float(value)))

    def summed_to(self, axes: Sequence[Axis]) -> "AxisTensor":
        """Sums over every axis not in ``axes``."""
        kept = canonical_axes(axes)
        summed = tuple(index for index, axis in enumerate(self.axes) if axis not in kept)
        return AxisTensor(kept, np.sum(self.values, axis=summed))

    def broadcast_to(self, axes: Sequence[Axis]) -> FloatArray:
        """Values reshaped so that they broadcast against a tensor with the (super-set) ``axes``."""
        shape = tuple(axis.size if axis in self.axes else 1 for axis in canonical_axes(axes))
        return self.values.reshape(shape)

    def times(self, other: "AxisTensor") -> "AxisTensor":
        axes = canonical_axes(self.axes + other.axes)
        return AxisTensor(axes, self.broadcast_to(axes) * other.broadcast_to(axes))
