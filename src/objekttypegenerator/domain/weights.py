"""Household weights N for the IPF (PLANNING.md T6 and extension E2).

``N[house type, tenure, Gemeindetyp]`` counts the households of all German Gemeinden: households per
dwelling class (Zensus 5000H-2002) times the owner quote of that class (4000W-0016), summed per Gemeindetyp.
"""

import numpy as np

from objekttypegenerator.domain.arrays import FloatArray, IntArray
from objekttypegenerator.domain.categories import Axis, DwellingClass, HouseType, MunicipalityType, Tenure
from objekttypegenerator.domain.tensors import AxisTensor

# House type of the dwelling classes ONE, TWO, THREE_TO_SIX, SEVEN_TO_TWELVE, THIRTEEN_OR_MORE.
DWELLING_CLASS_HOUSE_TYPES = np.array(
    [HouseType.EFH_ZFH, HouseType.EFH_ZFH, HouseType.MFH, HouseType.MFH, HouseType.MFH], dtype=np.int64
)


def household_weights(
    households: FloatArray,
    owner_quotes: FloatArray,
    municipality_types: IntArray,
) -> AxisTensor:
    """Sums households per house type × tenure × Gemeindetyp.

    Args:
        households: Households per Gemeinde and dwelling class, shape ``(m, 5)``.
        owner_quotes: Owner-occupied share per Gemeinde and dwelling class, shape ``(m, 5)``.
        municipality_types: Gemeindetyp per Gemeinde, shape ``(m,)``.
    """
    by_tenure = np.stack([households * owner_quotes, households * (1 - owner_quotes)], axis=-1)
    values = np.zeros((len(HouseType), len(Tenure), len(MunicipalityType)))
    for dwelling_class in DwellingClass:
        house_type = DWELLING_CLASS_HOUSE_TYPES[dwelling_class]
        for municipality_type in MunicipalityType:
            in_type = municipality_types == municipality_type
            values[house_type, :, municipality_type] += np.nansum(by_tenure[in_type, dwelling_class], axis=0)
    return AxisTensor((Axis.HOUSE_TYPE, Axis.TENURE, Axis.MUNICIPALITY_TYPE), values)


def with_independent_axis(weights: AxisTensor, axis: Axis, shares: FloatArray) -> AxisTensor:
    """Adds ``axis`` assuming it is independent of the existing ones: ``N[..., a] = N[...] · π_a``.

    Interim for E2 until Zensus weights crossed by Baualtersklasse (T7) are available.

    Args:
        shares: π per category of ``axis``, in category order; normalised to sum to 1.
    """
    return weights.times(AxisTensor((axis,), shares / shares.sum()))
