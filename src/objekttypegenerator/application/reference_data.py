"""Reference data shared by all Gemeinden: Zensus lookups, calibrated cross matrices and DIN EN 12831 design
temperatures (computed once)."""

from dataclasses import dataclass
from typing import Mapping, Sequence

import numpy as np

from objekttypegenerator.application.settings import RunSettings
from objekttypegenerator.domain.calibration import CalibrationResult, CalibrationSettings, calibrate
from objekttypegenerator.domain.categories import Axis, ConstructionPeriod
from objekttypegenerator.domain.census import CensusTables
from objekttypegenerator.domain.errors import CalibrationError
from objekttypegenerator.domain.heat_load import DesignTemperatures
from objekttypegenerator.domain.household_sizes import mean_household_sizes, resolve_size_shares
from objekttypegenerator.domain.municipality_tables import MunicipalityTable
from objekttypegenerator.domain.municipality_types import classify_municipalities
from objekttypegenerator.domain.technologies import CalibratedTechnology, TechnologySpec, distribution_order
from objekttypegenerator.domain.tensors import AxisTensor
from objekttypegenerator.domain.tenure import resolve_owner_quotes
from objekttypegenerator.domain.weights import household_weights, with_independent_axis


@dataclass(frozen=True)
class ReferenceData:
    size_shares: MunicipalityTable
    mean_household_sizes: MunicipalityTable
    owner_quotes: MunicipalityTable
    municipality_types: MunicipalityTable
    technologies: tuple[TechnologySpec, ...]
    calibration: Mapping[str, CalibrationResult]
    design_temperatures: DesignTemperatures

    @property
    def rates(self) -> dict[str, AxisTensor]:
        return {name: result.rates for name, result in self.calibration.items()}


def prepare_reference_data(
    census: CensusTables,
    technologies: Sequence[TechnologySpec],
    construction_period_shares: Mapping[ConstructionPeriod, float],
    design_temperatures: DesignTemperatures,
    *,
    settings: RunSettings,
) -> ReferenceData:
    """Resolves the Zensus fallbacks and calibrates every technology against the national household weights."""
    owner_quotes = resolve_owner_quotes(census.ownership, census.building_forms)
    municipality_types = classify_municipalities(census.household_sizes)
    weights = _national_weights(census, owner_quotes, municipality_types, shares=construction_period_shares)
    ordered = distribution_order(technologies)
    return ReferenceData(
        size_shares=resolve_size_shares(census.household_sizes,
                                        min_households=settings.households.min_households_for_municipality),
        mean_household_sizes=mean_household_sizes(census.household_sizes),
        owner_quotes=owner_quotes,
        municipality_types=municipality_types,
        technologies=ordered,
        calibration={spec.name: _calibrated(spec, weights, settings.calibration)
                     for spec in ordered if isinstance(spec, CalibratedTechnology)},
        design_temperatures=design_temperatures,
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
