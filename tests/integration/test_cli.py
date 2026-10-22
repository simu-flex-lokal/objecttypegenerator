"""End-to-end run of the command line without a database, on the real Zensus files."""

from pathlib import Path

import pandas as pd
import pytest

from objecttypegenerator.cli import main
from tests.application.synthetic import synthetic_buildings

pytestmark = [pytest.mark.realdata, pytest.mark.slow]
CONFIG = Path(__file__).parents[2] / "configs" / "config-objecttypegenerator.yml"
AACHEN, AVERLAK = "05334002", "01051003"


@pytest.fixture(scope="module")
def output(tmp_path_factory):
    directory = tmp_path_factory.mktemp("run")
    synthetic_buildings(300, (AACHEN, AVERLAK)).to_csv(directory / "buildings.csv", index=False)
    exit_code = main(["--config", str(CONFIG), "run", "--source", "csv", "--input", str(directory / "buildings.csv"),
                      "--sink", "csv", "--output", str(directory / "results")])
    return exit_code, directory / "results"


def test_run_succeeds(output):
    assert output[0] == 0


def test_results_are_written_per_municipality(output):
    assert sorted(path.name for path in output[1].iterdir()) == [
        f"{table}_{ags}.csv" for table in ("buildings", "households") for ags in (AVERLAK, AACHEN)]


def test_municipality_type_comes_from_the_census(output):
    buildings = pd.read_csv(output[1] / f"buildings_{AACHEN}.csv")

    assert set(buildings["gemeindetyp"]) == {"Großstadt"}


def test_unknown_municipality_fails_with_a_message(tmp_path):
    synthetic_buildings(5, ("09999999",)).to_csv(tmp_path / "buildings.csv", index=False)

    exit_code = main(["--config", str(CONFIG), "run", "--source", "csv", "--input", str(tmp_path / "buildings.csv"),
                      "--sink", "csv", "--output", str(tmp_path / "results")])

    assert exit_code == 1
