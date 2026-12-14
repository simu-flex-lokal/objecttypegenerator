"""The thermal envelope of each building: its LOD2 surfaces with the U-values of the TABULA variants of their elements,
windows cut from the walls by the archetype's window share, and the transmission heat loss H_T = Σ U·A."""

from dataclasses import dataclass

import numpy as np

from objecttypegenerator.domain.arrays import BoolArray, FloatArray, IntArray
from objecttypegenerator.domain.tabula import Element, TabulaTable

ENCLOSING_ELEMENTS = (Element.WALL, Element.ROOF, Element.FLOOR)


@dataclass(frozen=True)
class Surfaces:
    """Envelope surfaces of a set of buildings, one entry per surface.

    ``building_index`` points into the buildings, ``element`` holds ``Element`` values. Tilt in degrees from the
    horizontal (0 = facing up, 90 = vertical), azimuth in degrees clockwise from north (180 = south); a roof's azimuth
    may be NaN where it is flat, a floor's tilt and azimuth are not used.
    """

    building_index: IntArray
    element: IntArray
    area_m2: FloatArray
    tilt_deg: FloatArray
    azimuth_deg: FloatArray

    def __len__(self) -> int:
        return len(self.building_index)

    def select(self, mask: BoolArray) -> "Surfaces":
        """The surfaces where ``mask`` is true, in their order."""
        return Surfaces(self.building_index[mask], self.element[mask], self.area_m2[mask], self.tilt_deg[mask],
                        self.azimuth_deg[mask])

    def area_by_building_m2(self, element: Element, buildings: int) -> FloatArray:
        """Total area of ``element`` per building; NaN where a building has no such surface."""
        of_element = self.element == element
        index = self.building_index[of_element]
        area = np.bincount(index, weights=self.area_m2[of_element], minlength=buildings)
        return np.where(np.bincount(index, minlength=buildings) > 0, area, np.nan)


@dataclass(frozen=True)
class Envelope:
    """Surfaces with windows, each with its U-value and the TABULA variant (``Variant`` value) it was taken from."""

    surfaces: Surfaces
    u_value_w_per_m2k: FloatArray
    variant: IntArray

    def transmission_w_per_k(self, is_enclosed: BoolArray) -> FloatArray:
        """H_T = Σ U·A per building; NaN where the building is not enclosed (see ``is_enclosed``)."""
        heat_loss = np.bincount(self.surfaces.building_index, weights=self.u_value_w_per_m2k * self.surfaces.area_m2,
                                minlength=len(is_enclosed))
        return np.where(is_enclosed, heat_loss, np.nan)


def is_enclosed(lod2: Surfaces, buildings: int) -> BoolArray:
    """Whether a building has wall, roof and floor surfaces with area, so that Σ U·A covers its whole envelope."""
    return np.all([lod2.area_by_building_m2(element, buildings) > 0 for element in ENCLOSING_ELEMENTS], axis=0)


def envelope(lod2: Surfaces, element_rows: IntArray, table: TabulaTable) -> Envelope:
    """The envelope of LOD2 surfaces (walls, roofs, floors) given the TABULA row of each building's elements.

    ``element_rows`` has one row per building and one column per ``Element``: the TABULA row (archetype and variant)
    whose U-value the element takes. Every wall gives a window of the archetype's window share of its area, with
    the wall's tilt and azimuth; the wall keeps the rest.
    """
    walls = lod2.element == Element.WALL
    share = table.window_share(element_rows[lod2.building_index, Element.WINDOW])
    opaque_area = np.where(walls, lod2.area_m2 * (1 - share), lod2.area_m2)
    windows = lod2.select(walls)
    surfaces = Surfaces(
        np.concatenate([lod2.building_index, windows.building_index]),
        np.concatenate([lod2.element, np.full(len(windows), Element.WINDOW, dtype=np.int64)]),
        np.concatenate([opaque_area, (lod2.area_m2 * share)[walls]]),
        np.concatenate([lod2.tilt_deg, windows.tilt_deg]),
        np.concatenate([lod2.azimuth_deg, windows.azimuth_deg]),
    )
    rows = element_rows[surfaces.building_index, surfaces.element]
    return Envelope(surfaces, table.u_value_w_per_m2k[rows, surfaces.element], table.variant[rows])
