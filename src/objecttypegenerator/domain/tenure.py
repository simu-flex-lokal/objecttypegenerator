"""Owner or tenant per household (PLANNING.md, section 2 – interim solution).

Each household is owner-occupied with the Zensus 4000W-0016 Eigentumsquote of its Gemeinde and building
class. The building class follows from the number of households (= occupied dwellings): 1 → EFH, 2 → ZFH,
3–6 / 7–12 / 13+ → MFH. 4000W splits EFH and ZFH by Bauweise; their quotes are averaged with the
Gemeinde's building counts per Bauweise (3000G-1009). Those counts include MFH, so the weights are
approximate.

Fallbacks per value: ``-`` (no such dwellings in the Gemeinde) gets weight 0 in the Bauweise average;
``()`` and ``.`` use the Bundesland value; a class without any usable Gemeinde value uses the Bundesland.
"""

import numpy as np

from objecttypegenerator.domain.arrays import BoolArray, FloatArray, IntArray
from objecttypegenerator.domain.census import BuildingFormCounts, CensusFlag, OwnershipBuildingType, OwnershipQuotes
from objecttypegenerator.domain.errors import ParameterError
from objecttypegenerator.domain.municipality_tables import MunicipalityTable

_EFH_COLUMNS = [OwnershipBuildingType.EFH_DETACHED, OwnershipBuildingType.EFH_SEMI_DETACHED,
                OwnershipBuildingType.EFH_TERRACED]
_ZFH_COLUMNS = [OwnershipBuildingType.ZFH_DETACHED, OwnershipBuildingType.ZFH_SEMI_DETACHED,
                OwnershipBuildingType.ZFH_TERRACED]
_MFH_COLUMNS = [OwnershipBuildingType.MFH_3_TO_6, OwnershipBuildingType.MFH_7_TO_12,
                OwnershipBuildingType.MFH_13_OR_MORE]


def resolve_owner_quotes(quotes: OwnershipQuotes, forms: BuildingFormCounts) -> MunicipalityTable:
    """Owner quote per Gemeinde and dwelling class (ONE … THIRTEEN_OR_MORE), shape ``(m, 5)``."""
    land_quotes = _land_quotes_per_municipality(quotes)
    usable = np.where(quotes.flags == CensusFlag.EXACT, quotes.quotes, land_quotes)
    without_dwellings = quotes.flags == CensusFlag.NO_VALUE
    form_weights = _form_weights(quotes, forms)
    national_forms = forms.national / forms.national.sum()
    resolved = np.column_stack([
        _bauweise_average(usable[:, _EFH_COLUMNS], form_weights * ~without_dwellings[:, _EFH_COLUMNS],
                          fallback=land_quotes[:, _EFH_COLUMNS] @ national_forms),
        _bauweise_average(usable[:, _ZFH_COLUMNS], form_weights * ~without_dwellings[:, _ZFH_COLUMNS],
                          fallback=land_quotes[:, _ZFH_COLUMNS] @ national_forms),
        usable[:, _MFH_COLUMNS],
    ])
    return MunicipalityTable(quotes.municipalities, resolved)


def draw_tenure(owner_quotes: FloatArray, *, rng: np.random.Generator) -> BoolArray:
    """``True`` for owner-occupied households."""
    return rng.random(len(owner_quotes)) < owner_quotes


def owner_share(is_owner: BoolArray, building_index: IntArray, n_buildings: int) -> FloatArray:
    """Share q of owner households per building (EFH {0, 1}, ZFH {0, ½, 1})."""
    owners = np.bincount(building_index, weights=is_owner.astype(np.float64), minlength=n_buildings)
    return owners / np.bincount(building_index, minlength=n_buildings)


def _land_quotes_per_municipality(quotes: OwnershipQuotes) -> FloatArray:
    positions = {code: position for position, code in enumerate(quotes.land_codes)}
    missing = sorted(set(quotes.municipalities.land_codes()) - positions.keys())
    if missing:
        raise ParameterError(f"Bundesland quotes missing for {missing}")
    return quotes.land_quotes[[positions[code] for code in quotes.municipalities.land_codes()]]


def _form_weights(quotes: OwnershipQuotes, forms: BuildingFormCounts) -> FloatArray:
    """Building counts per Bauweise for every Gemeinde of the quote table; unknown Gemeinden get 0."""
    positions = {key: row for row, key in enumerate(forms.municipalities.ags)}
    weights = np.zeros((len(quotes.municipalities), len(forms.national)))
    for row, key in enumerate(quotes.municipalities.ags):
        if key in positions:
            weights[row] = np.nan_to_num(forms.counts[positions[key]])
    return weights


def _bauweise_average(component_quotes: FloatArray, weights: FloatArray, *, fallback: FloatArray) -> FloatArray:
    """Weighted quote over the Bauweisen; ``fallback`` where no Bauweise has weight."""
    totals = weights.sum(axis=1)
    weighted = np.sum(component_quotes * weights, axis=1) / np.where(totals > 0, totals, 1.0)
    return np.where(totals > 0, weighted, fallback)
