"""Design heat load (Norm-Heizlast) of a building after DIN EN 12831-1, simplified procedure of section 8.

    Φ_HL,build = (H_T + H_V) · (θ_int,build − θ_e),   H_V = ρ·c_p · n_build · A_ref · h_room   (equations 54–56)

The transmission heat loss H_T comes from the building's envelope (``envelope``: TABULA U-values on its LOD2
surfaces). Nothing here depends on the house type (PLANNING.md, section 5).
"""

from dataclasses import dataclass

import numpy as np

from objecttypegenerator.domain.arrays import BoolArray, FloatArray, IntArray
from objecttypegenerator.domain.errors import InputValidationError

AIR_HEAT_CAPACITY_WH_PER_M3_K = 0.34  # ρ·c_p of air, fixed in DIN EN 12831-1, equation 56
WATTS_PER_KILOWATT = 1000.0
MAX_DISTANCE_TO_REFERENCE_DEGREES = 5.0


@dataclass(frozen=True)
class Ventilation:
    """Air change n_build in 1/h after DIN EN 12831-1, table B.12, which names indicators for the airtightness:
    n50 ≤ 3 1/h if built from 1995 on or with tight windows, n50 > 6 1/h if built before 1977, 3 < n50 ≤ 6 1/h
    otherwise. Windows of a refurbished TABULA variant count as tight. Room height as in TABULA."""

    air_change_per_hour: float = 0.5
    airtight_air_change_per_hour: float = 0.25
    airtight_from_year: int = 1995
    leaky_air_change_per_hour: float = 1.0
    leaky_before_year: int = 1977
    room_height_m: float = 2.5

    def air_changes_per_hour(self, construction_years: IntArray, has_tight_windows: BoolArray) -> FloatArray:
        """n_build in 1/h per building."""
        airtight = (construction_years >= self.airtight_from_year) | has_tight_windows
        leaky = construction_years < self.leaky_before_year
        return np.select([airtight, leaky], [self.airtight_air_change_per_hour, self.leaky_air_change_per_hour],
                         self.air_change_per_hour)

    def heat_loss_w_per_k(
        self, heated_area_m2: FloatArray, construction_years: IntArray, has_tight_windows: BoolArray
    ) -> FloatArray:
        """H_V in W/K per building."""
        volume_m3 = heated_area_m2 * self.room_height_m
        changes = self.air_changes_per_hour(construction_years, has_tight_windows)
        return AIR_HEAT_CAPACITY_WH_PER_M3_K * changes * volume_m3


@dataclass(frozen=True)
class DesignTemperatures:
    """DIN/TS 12831-1 design outdoor temperatures θ_e per postcode, with the postcode's location (WGS84; NaN where
    unknown)."""

    postcode: tuple[str, ...]
    latitude: FloatArray
    longitude: FloatArray
    temperature_c: FloatArray

    def of_buildings(self, postcodes: tuple[str, ...], latitude: FloatArray, longitude: FloatArray) -> FloatArray:
        """θ_e of each building's postcode; buildings whose postcode is empty or not listed get the θ_e of the
        nearest postcode location.

        Raises:
            InputValidationError: If such a building lies farther than 5° from every postcode location.
        """
        row_of = {postcode: row for row, postcode in enumerate(self.postcode)}
        rows = np.array([row_of.get(postcode, -1) for postcode in postcodes], dtype=np.int64)
        unlisted = rows < 0
        if unlisted.any():
            rows[unlisted] = self._nearest_rows(latitude[unlisted], longitude[unlisted])
        return self.temperature_c[rows]

    def _nearest_rows(self, latitude: FloatArray, longitude: FloatArray) -> IntArray:
        """Distances in degrees, as for the former reference locations from tsib."""
        distance = np.hypot(latitude[:, None] - self.latitude, longitude[:, None] - self.longitude)
        distance = np.nan_to_num(distance, nan=np.inf)
        nearest = distance.argmin(axis=1)
        too_far = distance[np.arange(len(nearest)), nearest] > MAX_DISTANCE_TO_REFERENCE_DEGREES
        if too_far.any():
            raise InputValidationError(f"{int(too_far.sum())} buildings without listed postcode lie farther than "
                                       f"{MAX_DISTANCE_TO_REFERENCE_DEGREES}° from every DIN/TS 12831-1 postcode")
        return nearest


def design_heat_load_kw(
    transmission_w_per_k: FloatArray, ventilation_w_per_k: FloatArray, temperature_difference_k: FloatArray
) -> FloatArray:
    """Φ_HL,build in kW."""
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
