"""Design heat load (Norm-Heizlast) after DIN EN 12831, in the simplified form of tsib's ``calcDesignHeatLoad``.

    Φ = (H_T + H_V) · (θ_i − θ_e),   H_V = ρ·c_p · n · A_ref · h_room

The transmission heat loss H_T is an input per building (e.g. from the InfDB tool ro-heat: TABULA constructions
on the building's own envelope). Nothing here depends on the house type (PLANNING.md, section 5).
"""

from dataclasses import dataclass

import numpy as np

from objecttypegenerator.domain.arrays import FloatArray, IntArray
from objecttypegenerator.domain.errors import InputValidationError

AIR_HEAT_CAPACITY_J_PER_M3_K = 1.2 * 1006.0  # density × specific heat capacity of air
SECONDS_PER_HOUR = 3600.0
WATTS_PER_KILOWATT = 1000.0
MAX_DISTANCE_TO_REFERENCE_DEGREES = 5.0


@dataclass(frozen=True)
class Ventilation:
    """Air change n = n_use + n_infiltration in 1/h and room height; TABULA Germany: 0.4 + 0.2 1/h and 2.5 m."""

    air_change_per_hour: float = 0.6
    room_height_m: float = 2.5

    def heat_loss_w_per_k(self, heated_area_m2: FloatArray) -> FloatArray:
        air_flow_m3_per_s = self.air_change_per_hour * heated_area_m2 * self.room_height_m / SECONDS_PER_HOUR
        return AIR_HEAT_CAPACITY_J_PER_M3_K * air_flow_m3_per_s


@dataclass(frozen=True)
class DesignTemperatures:
    """DIN EN 12831 design outdoor temperatures θ_e of reference locations (WGS84)."""

    latitude: FloatArray
    longitude: FloatArray
    temperature_c: FloatArray

    def nearest(self, latitude: FloatArray, longitude: FloatArray) -> FloatArray:
        """θ_e of the reference location nearest to each point; distances in degrees, as in tsib.

        Raises:
            InputValidationError: If a point lies farther than 5° from every reference location (not in Germany).
        """
        distance = np.hypot(latitude[:, None] - self.latitude, longitude[:, None] - self.longitude)
        nearest = distance.argmin(axis=1)
        too_far = distance[np.arange(len(nearest)), nearest] > MAX_DISTANCE_TO_REFERENCE_DEGREES
        if too_far.any():
            raise InputValidationError(f"{int(too_far.sum())} buildings lie farther than "
                                       f"{MAX_DISTANCE_TO_REFERENCE_DEGREES}° from every DIN EN 12831 location")
        return self.temperature_c[nearest]


def design_heat_load_kw(
    transmission_w_per_k: FloatArray, ventilation_w_per_k: FloatArray, temperature_difference_k: FloatArray
) -> FloatArray:
    return (transmission_w_per_k + ventilation_w_per_k) * temperature_difference_k / WATTS_PER_KILOWATT


def heated_areas_m2(households: IntArray, cell_dwelling_area_m2: FloatArray) -> FloatArray:
    """A_ref = households × mean dwelling area of the building's 100 m Zensus cell.

    Buildings in cells without a value get the mean dwelling area of the other buildings (weighted by
    households); NaN if no building has a value.
    """
    known = ~np.isnan(cell_dwelling_area_m2)
    if not known.any():
        return np.full(len(households), np.nan)
    mean_area = np.average(cell_dwelling_area_m2[known], weights=households[known])
    return households.astype(np.float64) * np.where(known, cell_dwelling_area_m2, mean_area)
