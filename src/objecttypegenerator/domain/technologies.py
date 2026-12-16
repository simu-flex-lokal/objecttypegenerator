"""Technology specifications for the generic distribution method (PLANNING.md, section T).

A technology is either calibrated from KfW margins, or present with a fixed probability given its
prerequisites (E1 without KfW value, e.g. thermal storage given a heat pump, or HEMS given one of the flexible
technologies). A calibrated technology may depend on another one:

* ``Requires`` (E1 – Voraussetzung): drawn only where the prerequisite is present, with p_t / p_s.
* ``ExcludedBy`` (E3 – Ausschluss): drawn only where the excluding technology is absent, with p_t / (1 − p_s);
  used for balcony PV, which KfW counts only for households without rooftop PV.

Extra margins such as the Baualtersklasse (E2) need no field of their own: a technology's axes are the
union of its margin axes.
"""

from dataclasses import dataclass, field, replace
from enum import Enum
from graphlib import CycleError, TopologicalSorter
from typing import Mapping, Sequence

import numpy as np

from objecttypegenerator.domain.calibration import Margin
from objecttypegenerator.domain.categories import Axis, canonical_axes
from objecttypegenerator.domain.errors import ParameterError
from objecttypegenerator.domain.tensors import AxisTensor


class UnitLevel(Enum):
    """Whether a technology belongs to the whole building or to a single household."""

    BUILDING = "building"
    HOUSEHOLD = "household"


@dataclass(frozen=True)
class Independent:
    pass


@dataclass(frozen=True)
class Requires:
    prerequisite: str


@dataclass(frozen=True)
class ExcludedBy:
    excluder: str


Dependency = Independent | Requires | ExcludedBy


@dataclass(frozen=True)
class CalibratedTechnology:
    name: str
    unit: UnitLevel
    total: float
    margins: tuple[Margin, ...]
    dependency: Dependency = field(default_factory=Independent)

    def __post_init__(self) -> None:
        if not 0 < self.total < 1:
            raise ParameterError(f"{self.name}: the share of all households must lie in (0, 1)")
        if not self.margins:
            raise ParameterError(f"{self.name}: at least one margin is required")

    @property
    def axes(self) -> tuple[Axis, ...]:
        return canonical_axes([axis for margin in self.margins for axis in margin.axes])

    def with_target(self, target: "TechnologyTarget") -> "CalibratedTechnology":
        """The technology with the target's share of all households and its margins blended towards their mean."""
        margins = tuple(replace(margin, shares=(1 - target.alpha) * margin.shares + target.alpha * margin.shares.mean())
                        for margin in self.margins)
        return replace(self, total=self.total if target.total is None else target.total, margins=margins)


@dataclass(frozen=True)
class TechnologyTarget:
    """A Hochlauf target of a calibrated technology: its share of all households ``total`` (unchanged if ``None``)
    and the structure convergence ``alpha``, which blends every margin from the KfW shares (0) towards their mean
    (1), so that a high total does not saturate the early adopters (``hochlaufszenarien/coupling/structure.py``)."""

    total: float | None = None
    alpha: float = 0.0

    def __post_init__(self) -> None:
        if not 0 <= self.alpha <= 1:
            raise ParameterError("The structure convergence alpha must lie in [0, 1]")


@dataclass(frozen=True)
class FixedConditionalTechnology:
    """Present with ``probability`` wherever at least one of ``prerequisites`` is present.

    ``probability`` holds one value per category of its axes; without axes it holds one value for every unit. A
    building technology may require household technologies: a building has one where one of its households has it.
    The prerequisites must not depend on each other, since the unconditional probability treats them as independent.
    """

    name: str
    unit: UnitLevel
    prerequisites: tuple[str, ...]
    probability: AxisTensor

    def __post_init__(self) -> None:
        if not self.prerequisites:
            raise ParameterError(f"{self.name}: at least one prerequisite is required")
        if np.any(self.probability.values < 0) or np.any(self.probability.values > 1):
            raise ParameterError(f"{self.name}: the conditional probability must lie in [0, 1]")

    @property
    def axes(self) -> tuple[Axis, ...]:
        return self.probability.axes


TechnologySpec = CalibratedTechnology | FixedConditionalTechnology


def with_targets(
    specs: Sequence[TechnologySpec], targets: Mapping[str, TechnologyTarget]
) -> tuple[TechnologySpec, ...]:
    """The technologies with their targets applied.

    Raises:
        ParameterError: Listing every target of an unknown or not calibrated technology.
    """
    calibrated = {spec.name for spec in specs if isinstance(spec, CalibratedTechnology)}
    invalid = sorted(set(targets) - calibrated)
    if invalid:
        raise ParameterError(f"Targets need calibrated technologies; not calibrated or unknown: {invalid}")
    return tuple(_with_target(spec, targets) for spec in specs)


def _with_target(spec: TechnologySpec, targets: Mapping[str, TechnologyTarget]) -> TechnologySpec:
    if isinstance(spec, CalibratedTechnology) and spec.name in targets:
        return spec.with_target(targets[spec.name])
    return spec


def parent_of(spec: TechnologySpec) -> tuple[str, ...]:
    """The technologies this one depends on."""
    match spec:
        case FixedConditionalTechnology(prerequisites=prerequisites):
            return prerequisites
        case CalibratedTechnology(dependency=Requires(prerequisite=prerequisite)):
            return (prerequisite,)
        case CalibratedTechnology(dependency=ExcludedBy(excluder=excluder)):
            return (excluder,)
    return ()


def distribution_order(specs: Sequence[TechnologySpec]) -> tuple[TechnologySpec, ...]:
    """Orders technologies so that every one comes after the technology it depends on.

    Raises:
        ParameterError: A technology given twice, an unknown or cyclic dependency, a calibrated building technology
            depending on a household one, or prerequisites of one technology that depend on each other.
    """
    names = [spec.name for spec in specs]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise ParameterError(f"Technologies given more than once: {duplicates}")
    by_name = {spec.name: spec for spec in specs}
    for spec in specs:
        _require_valid_parent(spec, by_name)
    try:
        ordered = tuple(TopologicalSorter({spec.name: parent_of(spec) for spec in specs}).static_order())
    except CycleError as error:
        raise ParameterError(f"Cyclic technology dependencies: {error.args[1]}") from error
    for spec in specs:
        _require_independent_parents(spec, by_name)
    return tuple(by_name[name] for name in ordered)


def _require_valid_parent(spec: TechnologySpec, by_name: dict[str, TechnologySpec]) -> None:
    for parent in parent_of(spec):
        if parent not in by_name:
            raise ParameterError(f"{spec.name} depends on unknown technology {parent!r}")
        if (isinstance(spec, CalibratedTechnology) and spec.unit is UnitLevel.BUILDING
                and by_name[parent].unit is UnitLevel.HOUSEHOLD):
            raise ParameterError(f"Calibrated building technology {spec.name} cannot depend on household "
                                 f"technology {parent}")


def _require_independent_parents(spec: TechnologySpec, by_name: dict[str, TechnologySpec]) -> None:
    parents = parent_of(spec)
    for parent in parents:
        related = _ancestors(parent, by_name) & set(parents)
        if related:
            raise ParameterError(f"Prerequisites of {spec.name} depend on each other: {parent} on {sorted(related)}")


def _ancestors(name: str, by_name: dict[str, TechnologySpec]) -> set[str]:
    parents = parent_of(by_name[name])
    return set(parents).union(*(_ancestors(parent, by_name) for parent in parents))
