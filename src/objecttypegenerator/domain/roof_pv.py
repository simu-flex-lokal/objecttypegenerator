"""Placement of each building's rooftop PV system onto its roof surfaces, best orientation first."""

import numpy as np

from objecttypegenerator.domain.arrays import BoolArray, FloatArray
from objecttypegenerator.domain.envelope import Surfaces

SOUTH_DEG = 180.0
FULL_CIRCLE_DEG = 360.0
FLAT_ROOF_MAX_TILT_DEG = 10.0  # assumption: modules on a flat roof are mounted facing south
MAX_PV_TILT_DEG = 90.0  # a roof surface tilted further faces downward (an overhang in LOD2) and carries no modules


def faces_upward(tilt_deg: FloatArray) -> BoolArray:
    """Whether a roof surface can carry PV: its tilt is at most MAX_PV_TILT_DEG."""
    return tilt_deg <= MAX_PV_TILT_DEG


def south_deviation_deg(tilt_deg: FloatArray, azimuth_deg: FloatArray) -> FloatArray:
    """Angle between a roof's azimuth and south in [0, 180]; 0 for flat roofs and roofs without azimuth."""
    deviation = np.abs((azimuth_deg - SOUTH_DEG) % FULL_CIRCLE_DEG)
    deviation = np.minimum(deviation, FULL_CIRCLE_DEG - deviation)
    return np.where((tilt_deg <= FLAT_ROOF_MAX_TILT_DEG) | np.isnan(azimuth_deg), 0.0, deviation)


def place_pv(pv_kwp: FloatArray, roofs: Surfaces, capacity_kwp: FloatArray) -> FloatArray:
    """PV in kWp per roof surface: each building's system fills its roofs up to their capacity, the roof closest to
    south first and the larger of equal ones first; what exceeds the capacity of all its roofs (a given roof
    potential may be larger) is spread over them in proportion to their capacity.

    ``pv_kwp`` holds one value per building (NaN or 0 without PV), ``capacity_kwp`` one per roof surface. A building
    without roof capacity gets nothing placed.
    """
    pv = np.nan_to_num(pv_kwp)
    order = np.lexsort((-capacity_kwp, south_deviation_deg(roofs.tilt_deg, roofs.azimuth_deg), roofs.building_index))
    building, capacity = roofs.building_index[order], capacity_kwp[order]
    filled_before = _cumulative_within_buildings(building, capacity) - capacity
    placed = np.clip(pv[building] - filled_before, 0.0, capacity)
    total_capacity = np.bincount(building, weights=capacity, minlength=len(pv))
    excess = np.maximum(pv - total_capacity, 0.0)
    share = np.divide(capacity, total_capacity[building], out=np.zeros_like(capacity),
                      where=total_capacity[building] > 0)
    result = np.empty_like(capacity)
    result[order] = placed + excess[building] * share
    return result


def _cumulative_within_buildings(building: np.ndarray, values: FloatArray) -> FloatArray:
    """Cumulative sum of ``values`` restarting at every new building; ``building`` must be sorted."""
    cumulative = np.cumsum(values)
    is_first = np.r_[True, building[1:] != building[:-1]] if len(building) else np.zeros(0, dtype=bool)
    starts = np.flatnonzero(is_first)
    group = np.cumsum(is_first) - 1
    return cumulative - (cumulative - values)[starts][group]
