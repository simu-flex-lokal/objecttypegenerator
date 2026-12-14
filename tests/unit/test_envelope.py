"""The envelope of a hand-built building against values computed by hand."""

import numpy as np
import pytest

from objecttypegenerator.domain.envelope import Surfaces, envelope, is_enclosed
from objecttypegenerator.domain.tabula import Element, TabulaTable

# One archetype; U-values per variant 1, 2, 3 of wall, roof, floor, window. Reference areas: 75 m² wall, 25 m² window,
# so a quarter of every gross wall is window.
TABLE = TabulaTable(
    archetype=("X",) * 3,
    building_type=("SFH",) * 3,
    first_year=np.zeros(3, dtype=np.int64),
    last_year=np.full(3, 9999),
    variant=np.array([1, 2, 3]),
    u_value_w_per_m2k=np.array([[1.0, 0.8, 0.6, 3.0], [0.5, 0.4, 0.3, 1.5], [0.2, 0.15, 0.25, 0.9]]),
    area_m2=np.tile([75.0, 50.0, 50.0, 25.0], (3, 1)),
    g_value=np.array([0.75, 0.6, 0.5]),
)
# Building 0: south wall 40 m², east wall 20 m², roof 60 m², floor 50 m². Building 1: a wall and a roof only.
LOD2 = Surfaces(
    building_index=np.array([0, 0, 0, 0, 1, 1]),
    element=np.array([Element.WALL, Element.WALL, Element.ROOF, Element.FLOOR, Element.WALL, Element.ROOF]),
    area_m2=np.array([40.0, 20.0, 60.0, 50.0, 30.0, 30.0]),
    tilt_deg=np.array([90.0, 90.0, 30.0, 180.0, 90.0, 45.0]),
    azimuth_deg=np.array([180.0, 90.0, 180.0, np.nan, 270.0, 270.0]),
)
# Rows of the table per building and element: wall variant 2, roof and floor variant 1, window variant 3.
ELEMENT_ROWS = np.array([[1, 0, 0, 2], [1, 0, 0, 2]])


def test_windows_take_the_window_share_of_each_wall_in_its_orientation():
    building = envelope(LOD2, ELEMENT_ROWS, TABLE)
    surfaces = building.surfaces
    windows = surfaces.element == Element.WINDOW
    walls = surfaces.element == Element.WALL

    np.testing.assert_allclose(surfaces.area_m2[windows], [10.0, 5.0, 7.5])
    np.testing.assert_allclose(surfaces.area_m2[walls], [30.0, 15.0, 22.5])
    np.testing.assert_array_equal(surfaces.azimuth_deg[windows], [180.0, 90.0, 270.0])
    np.testing.assert_array_equal(surfaces.tilt_deg[windows], [90.0, 90.0, 90.0])


def test_every_surface_takes_the_u_value_and_variant_of_its_element():
    building = envelope(LOD2, ELEMENT_ROWS, TABLE)
    of_building_0 = building.surfaces.building_index == 0

    np.testing.assert_allclose(building.u_value_w_per_m2k[of_building_0], [0.5, 0.5, 0.8, 0.6, 0.9, 0.9])
    np.testing.assert_array_equal(building.variant[of_building_0], [2, 2, 1, 1, 3, 3])


def test_transmission_heat_loss_by_hand():
    """0.5 · 45 m² + 0.8 · 60 m² + 0.6 · 50 m² + 0.9 · 15 m² = 114 W/K; building 1 lacks a floor."""
    building = envelope(LOD2, ELEMENT_ROWS, TABLE)

    heat_loss = building.transmission_w_per_k(is_enclosed(LOD2, 2))

    assert heat_loss[0] == pytest.approx(114.0)
    assert np.isnan(heat_loss[1])


def test_area_by_building_is_nan_without_such_a_surface():
    np.testing.assert_array_equal(LOD2.area_by_building_m2(Element.FLOOR, 3), [50.0, np.nan, np.nan])
