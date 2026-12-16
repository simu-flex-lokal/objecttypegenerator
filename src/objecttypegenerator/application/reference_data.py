"""Reference data shared by all Gemeinden: Zensus lookups, calibrated cross matrices, DIN/TS 12831-1 design
temperatures and the TABULA archetypes (computed once)."""

from dataclasses import dataclass
from typing import Mapping, Sequence

import numpy as np

from objecttypegenerator.application.settings import RunSettings
from objecttypegenerator.domain.calibration import CalibrationResult, CalibrationSettings, calibrate
from objecttypegenerator.domain.categories import Axis, ConstructionPeriod
from objecttypegenerator.domain.census import CensusTables
from objecttypegenerator.domain.errors import CalibrationError
from objecttypegenerator.domain.heat_load import DesignTemperatures
from objecttypegenerator.domain.household_sizes import mean_household_sizes, resolve_size_shares
from objecttypegenerator.domain.municipality_tables import MunicipalityTable
from objecttypegenerator.domain.municipality_types import classify_municipalities
from objecttypegenerator.domain.tabula import TabulaTable
from objecttypegenerator.domain.technologies import (
    CalibratedTechnology,
    TechnologySpec,
    distribution_order,
    with_targets,
)
from objecttypegenerator.domain.tensors import AxisTensor
from objecttypegenerator.domain.tenure import resolve_owner_quotes
from objecttypegenerator.domain.weights import household_weights, with_independent_axis


@dataclass(frozen=True)
class ReferenceInputs:
    """The tables a run reads besides the buildings: Zensus, the KfW technologies and construction period shares,
    the DIN/TS 12831-1 design temperatures and the TABULA archetypes."""

    census: CensusTables
    technologies: Sequence[TechnologySpec]
    construction_period_shares: Mapping[ConstructionPeriod, float]
    design_temperatures: DesignTemperatures
    tabula: TabulaTable


@dataclass(frozen=True)
class ReferenceData:
    """Reference data prepared for every Gemeinde of a run."""

    size_shares: MunicipalityTable
    mean_household_sizes: MunicipalityTable
    owner_quotes: MunicipalityTable
    municipality_types: MunicipalityTable
    technologies: tuple[TechnologySpec, ...]
    calibration: Mapping[str, CalibrationResult]
    design_temperatures: DesignTemperatures
    tabula: TabulaTable

    @property
    def rates(self) -> dict[str, AxisTensor]:
        """Calibrated rates per technology."""
        return {name: result.rates for name, result in self.calibration.items()}


def prepare_reference_data(inputs: ReferenceInputs, *, settings: RunSettings) -> ReferenceData:
    """Resolves the Zensus fallbacks and calibrates every technology, with the targets of ``settings`` applied,
    against the national household weights."""
    census = inputs.census
    owner_quotes = resolve_owner_quotes(census.ownership, census.building_forms)
    municipality_types = classify_municipalities(census.household_sizes)
    weights = _national_weights(census, owner_quotes, municipality_types, shares=inputs.construction_period_shares)
    technologies = (*inputs.technologies, *settings.conditional_technologies)
    ordered = distribution_order(with_targets(technologies, settings.technology_targets))
    return ReferenceData(
        size_shares=resolve_size_shares(census.household_sizes,
                                        min_households=settings.households.min_households_for_municipality),
        mean_household_sizes=mean_household_sizes(census.household_sizes),
        owner_quotes=owner_quotes,
        municipality_types=municipality_types,
        technologies=ordered,
        calibration={spec.name: _calibrated(spec, weights, settings.calibration)
                     for spec in ordered if isinstance(spec, CalibratedTechnology)},
        design_temperatures=inputs.design_temperatures,
        tabula=inputs.tabula,
    )


def _national_weights(
    census: CensusTables,
    owner_quotes: MunicipalityTable,
    municipality_types: MunicipalityTable,
    *,
    shares: Mapping[ConstructionPeriod, float],
) -> AxisTensor:
    """N[house type, tenure, Gemeindetyp, construction period] over all Gemeinden of 5000H-2002."""
    municipalities = census.household_sizes.municipalities
    households = np.nansum(census.household_sizes.counts, axis=-1)
    weights = household_weights(households, owner_quotes.lookup(municipalities.ags),
                                municipality_types.lookup(municipalities.ags))
    period_shares = np.array([shares[period] for period in ConstructionPeriod])
    return with_independent_axis(weights, Axis.CONSTRUCTION_PERIOD, period_shares)


def _calibrated(spec: CalibratedTechnology, weights: AxisTensor, settings: CalibrationSettings) -> CalibrationResult:
    try:
        return calibrate(weights, spec.margins, target_total=spec.total, settings=settings)
    except CalibrationError as error:
        raise CalibrationError(f"{spec.name}: {error}") from error
