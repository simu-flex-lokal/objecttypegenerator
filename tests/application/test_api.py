"""The public facade: configuration, reference data from the package files and generation."""

from pathlib import Path

import pandas as pd
import pytest

from objecttypegenerator import api
from tests.application.synthetic import RURAL, synthetic_buildings, synthetic_reference, synthetic_surfaces

CONFIG = Path(__file__).parents[2] / "configs" / "config-objecttypegenerator.yml"


def test_settings_come_from_the_configuration_file():
    settings = api.load_run_settings(CONFIG)

    assert settings.building.thermal_mass_class == "medium"


def test_the_configuration_names_reference_files_and_mastr_directory_relative_to_itself():
    configuration = api.load_run_configuration(CONFIG)

    assert configuration.reference.zensus_directory == CONFIG.parents[1] / "additional-information"
    assert configuration.derived_directory == CONFIG.parents[1] / "data" / "derived"
    assert configuration.settings.seed == api.load_run_settings(CONFIG).seed


def test_generate_describes_and_equips_every_building():
    settings = api.RunSettings()
    buildings = synthetic_buildings(50, (RURAL,))

    result = api.generate(buildings, synthetic_surfaces(buildings), synthetic_reference(settings), settings)

    assert len(result.buildings) == len(result.building_physics) == 50
    assert result.building_physics["transmission_w_per_k"].gt(0).all()
    assert set(result.building_surfaces["element"]) == {"wall", "roof", "floor", "window"}


def test_generate_does_not_change_its_inputs():
    settings = api.RunSettings()
    buildings = synthetic_buildings(20, (RURAL,))
    surfaces = synthetic_surfaces(buildings)
    copies = buildings.copy(), surfaces.copy()

    api.generate(buildings, surfaces, synthetic_reference(settings), settings)

    pd.testing.assert_frame_equal(buildings, copies[0])
    pd.testing.assert_frame_equal(surfaces, copies[1])


@pytest.mark.realdata
def test_reference_data_load_from_the_package_files():
    paths = api.ReferencePaths(zensus_directory=CONFIG.parents[1] / "additional-information")

    reference = api.load_reference_data(paths, api.RunSettings())

    assert len(reference.tabula.archetype) == 120
