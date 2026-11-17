"""Boundary tests against a running InfDB (``uv sync --extra infdb``; run with ``pytest -m infdb``).

Needs the ``database`` section of ``configs/config-objecttypegenerator.yml`` and the environment variable ``AGS``
of a processed Gemeinde. Results are written to the throw-away schema ``objecttypegenerator_test``.
"""

import os
from pathlib import Path

import pytest

pytest.importorskip("psycopg2")

import sqlalchemy  # noqa: E402
from sqlalchemy import text  # noqa: E402

from objecttypegenerator.adapters.infdb import InfdbBuildingSource, InfdbResultSink, connect_to_infdb  # noqa: E402
from objecttypegenerator.adapters.parameter_files import load_run_configuration  # noqa: E402
from objecttypegenerator.application.input_schema import REQUIRED_COLUMNS  # noqa: E402
from objecttypegenerator.application.pipeline import run_generation  # noqa: E402
from objecttypegenerator.application.settings import RunSettings  # noqa: E402

pytestmark = pytest.mark.infdb
CONFIG = Path(__file__).parents[2] / "configs" / "config-objecttypegenerator.yml"
TEST_SCHEMA = "objecttypegenerator_test"


@pytest.fixture(scope="module")
def engine():
    if not os.environ.get("AGS"):
        pytest.skip("Set AGS to a Gemeinde present in the InfDB")
    try:
        engine = connect_to_infdb(load_run_configuration(CONFIG).database)
        with engine.connect():
            pass
    except Exception as error:  # any connection problem means: no InfDB available
        pytest.skip(f"InfDB not reachable: {error}")
    yield engine
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE"))


def test_buildings_are_loaded_in_the_input_schema(engine):
    buildings = InfdbBuildingSource(engine, input_schema="basedata").load(os.environ["AGS"])

    assert set(REQUIRED_COLUMNS) <= set(buildings.columns)


def test_transmission_heat_losses_come_from_ro_heat(engine):
    if not sqlalchemy.inspect(engine).has_table("buildings_rc", schema="ro_heat"):
        pytest.skip("Run the InfDB tool ro-heat for AGS first")

    buildings = InfdbBuildingSource(engine, input_schema="basedata").load(os.environ["AGS"])

    assert buildings["transmission_heat_loss_w_per_k"].gt(0).any()


def test_roof_pv_potential_comes_from_the_solarkataster(engine):
    if not sqlalchemy.inspect(engine).has_table("solarkataster_pv_import", schema="opendata"):
        pytest.skip("Load the Solarkataster NRW for AGS first (hochlaufszenarien/db/import_solarkataster.py)")

    buildings = InfdbBuildingSource(engine, input_schema="basedata").load(os.environ["AGS"])

    assert buildings["roof_pv_potential_kwp"].gt(0).any()


def test_writing_twice_replaces_the_municipality(engine):
    from tests.application.synthetic import synthetic_reference

    settings = RunSettings()
    ags = os.environ["AGS"]
    buildings = InfdbBuildingSource(engine, input_schema="basedata").load(ags).head(50)
    result = run_generation(buildings.assign(gemeindeschluessel="01001000"), synthetic_reference(settings),
                                settings)
    sink = InfdbResultSink(engine, output_schema=TEST_SCHEMA, input_schema="basedata")

    sink.write(result, "01001000")
    sink.write(result, "01001000")

    with engine.connect() as connection:
        rows = connection.execute(text(f"SELECT count(*) FROM {TEST_SCHEMA}.buildings")).scalar_one()
    assert rows == len(result.buildings)
