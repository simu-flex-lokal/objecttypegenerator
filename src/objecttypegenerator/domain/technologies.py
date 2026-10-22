"""Technology specifications for the generic distribution method (PLANNING.md, section T).

A technology is either calibrated from KfW margins, or present with a fixed probability given its
prerequisite (E1 without KfW value, e.g. thermal storage given a heat pump). A calibrated technology may
depend on another one:

* ``Requires`` (E1 – Voraussetzung): drawn only where the prerequisite is present, with p_t / p_s.
* ``ExcludedBy`` (E3 – Ausschluss): drawn only where the excluding technology is absent, with p_t / (1 − p_s);
  used for balcony PV, which KfW counts only for households without rooftop PV.

Extra margins such as the Baualtersklasse (E2) need no field of their own: a technology's axes are the
union of its margin axes.
"""

from dataclasses import dataclass, field
from enum import Enum
from graphlib import CycleError, TopologicalSorter
from typing import Sequence

from objecttypegenerator.domain.calibration import Margin
from objecttypegenerator.domain.categories import Axis, canonical_axes
from objecttypegenerator.domain.errors import ParameterError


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


@dataclass(frozen=True)
class FixedConditionalTechnology:
    """Present with ``probability`` wherever ``prerequisite`` is present."""

    name: str
    unit: UnitLevel
    prerequisite: str
    probability: float

    def __post_init__(self) -> None:
        if not 0 <= self.probability <= 1:
            raise ParameterError(f"{self.name}: the conditional probability must lie in [0, 1]")


TechnologySpec = CalibratedTechnology | FixedConditionalTechnology


def parent_of(spec: TechnologySpec) -> tuple[str, ...]:
    """The technology this one depends on, as an empty or one-element tuple."""
    match spec:
        case FixedConditionalTechnology(prerequisite=prerequisite) | CalibratedTechnology(
            dependency=Requires(prerequisite=prerequisite)
        ):
            return (prerequisite,)
        case CalibratedTechnology(dependency=ExcludedBy(excluder=excluder)):
            return (excluder,)
    return ()


def distribution_order(specs: Sequence[TechnologySpec]) -> tuple[TechnologySpec, ...]:
    """Orders technologies so that every one comes after the technology it depends on.

    Raises:
        ParameterError: Unknown or cyclic dependency, or a building technology depending on a household one.
    """
    by_name = {spec.name: spec for spec in specs}
    for spec in specs:
        _require_valid_parent(spec, by_name)
    try:
        ordered = TopologicalSorter({spec.name: parent_of(spec) for spec in specs}).static_order()
        return tuple(by_name[name] for name in ordered)
    except CycleError as error:
        raise ParameterError(f"Cyclic technology dependencies: {error.args[1]}") from error


def _require_valid_parent(spec: TechnologySpec, by_name: dict[str, TechnologySpec]) -> None:
    for parent in parent_of(spec):
        if parent not in by_name:
            raise ParameterError(f"{spec.name} depends on unknown technology {parent!r}")
        if spec.unit is UnitLevel.BUILDING and by_name[parent].unit is UnitLevel.HOUSEHOLD:
            raise ParameterError(f"Building technology {spec.name} cannot depend on household technology {parent}")
