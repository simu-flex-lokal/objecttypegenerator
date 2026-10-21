"""Command line interface and composition root: the only place that wires adapters to the pipeline.

    objekttypegenerator run --config configs/config-objekttypegenerator.yml                 # InfDB → InfDB
    objekttypegenerator run --source csv --input buildings.csv --sink csv --output results/  # no database
    objekttypegenerator download-mastr                                                      # open-mastr bulk
    objekttypegenerator derive-mastr                                                        # quantile files
"""

import argparse
import logging
import os
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Sequence

import numpy as np

from objekttypegenerator.adapters.file_io import CsvBuildingSource, CsvResultSink
from objekttypegenerator.adapters.parameter_files import (
    DatabaseSettings,
    RunConfiguration,
    load_construction_period_shares,
    load_design_temperatures,
    load_run_configuration,
    load_technologies,
)
from objekttypegenerator.adapters.quantile_files import with_derived_distributions
from objekttypegenerator.adapters.zensus_csv import load_census_tables
from objekttypegenerator.application.pipeline import Diagnostics, run_generation
from objekttypegenerator.application.ports import BuildingSource, ResultSink
from objekttypegenerator.application.reference_data import ReferenceData, prepare_reference_data
from objekttypegenerator.application.settings import RunSettings
from objekttypegenerator.domain.errors import ObjektTypeGeneratorError

if TYPE_CHECKING:
    import sqlalchemy

DEFAULT_CONFIG = "configs/config-objekttypegenerator.yml"
LOG = logging.getLogger("objekttypegenerator")


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    # Libraries log at INFO for every query or file; only this tool's own progress is shown at that level.
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s | %(levelname)s: %(message)s")
    LOG.setLevel(logging.INFO)
    try:
        arguments.command(arguments)
    except ObjektTypeGeneratorError as error:
        LOG.error("%s", error)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="objekttypegenerator", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="run configuration (YAML)")
    commands = parser.add_subparsers(required=True)
    run = commands.add_parser("run", help="distribute households and technologies")
    run.add_argument("--source", choices=["infdb", "csv"], default="infdb")
    run.add_argument("--input", type=Path, help="buildings CSV for --source csv")
    run.add_argument("--sink", choices=["infdb", "csv"], default="infdb")
    run.add_argument("--output", type=Path, default=Path("results"), help="directory for --sink csv")
    run.add_argument("--ags", nargs="*", help="Gemeindeschlüssel to process (default: $AGS, else all)")
    run.set_defaults(command=run_command)
    commands.add_parser("download-mastr", help="download MaStR solar and storage units with open-mastr") \
        .set_defaults(command=download_mastr_command)
    derive = commands.add_parser("derive-mastr", help="derive size quantiles from the open-mastr database")
    derive.add_argument("--database", type=Path, help="open-mastr SQLite file (default: open-mastr location)")
    derive.set_defaults(command=derive_mastr_command)
    return parser


def run_command(arguments: argparse.Namespace) -> None:
    configuration = load_run_configuration(Path(arguments.config))
    settings = replace(configuration.settings, sizing=with_derived_distributions(configuration.settings.sizing,
                                                                                 configuration.derived_directory))
    reference = _reference_data(configuration, settings)
    source, sink = _source_and_sink(arguments, configuration)
    for ags in _municipalities(arguments, source):
        result = run_generation(source.load(ags), reference, settings)
        _log_diagnostics(ags, result.diagnostics)
        sink.write(result, ags)


def download_mastr_command(arguments: argparse.Namespace) -> None:
    from open_mastr import Mastr

    Mastr().download(data=["solar", "storage"])


def derive_mastr_command(arguments: argparse.Namespace) -> None:
    from objekttypegenerator.adapters.mastr_derive import DEFAULT_DATABASE, derive_mastr_distributions

    configuration = load_run_configuration(Path(arguments.config))
    counts = derive_mastr_distributions(arguments.database or DEFAULT_DATABASE, configuration.derived_directory)
    for file_name, units in counts.items():
        LOG.info("%s: quantiles of %d MaStR units", file_name, units)


def _reference_data(configuration: RunConfiguration, settings: RunSettings) -> ReferenceData:
    LOG.info("Calibrating cross matrices from %s", configuration.technologies_path)
    reference = prepare_reference_data(
        load_census_tables(configuration.zensus_directory),
        load_technologies(configuration.technologies_path),
        load_construction_period_shares(configuration.construction_period_shares_path),
        load_design_temperatures(configuration.design_temperatures_path),
        settings=settings,
    )
    for name, result in reference.calibration.items():
        LOG.info("%s: scale factors %s, largest rate %.3f, %d IPF iterations", name,
                 np.round(result.scale_factors, 3).tolist(), result.rates.values.max(), result.iterations)
    return reference


def _source_and_sink(
    arguments: argparse.Namespace, configuration: RunConfiguration
) -> tuple[BuildingSource, ResultSink]:
    return _source(arguments, configuration), _sink(arguments, configuration)


def _source(arguments: argparse.Namespace, configuration: RunConfiguration) -> BuildingSource:
    if arguments.source == "csv":
        if arguments.input is None:
            raise ObjektTypeGeneratorError("--source csv needs --input <buildings.csv>")
        return CsvBuildingSource(arguments.input)
    from objekttypegenerator.adapters.infdb import InfdbBuildingSource

    return InfdbBuildingSource(_infdb_engine(configuration.database), input_schema=configuration.input_schema,
                               heat_loss_schema=configuration.heat_loss_schema)


def _sink(arguments: argparse.Namespace, configuration: RunConfiguration) -> ResultSink:
    if arguments.sink == "csv":
        return CsvResultSink(arguments.output)
    from objekttypegenerator.adapters.infdb import InfdbResultSink

    return InfdbResultSink(_infdb_engine(configuration.database), output_schema=configuration.output_schema,
                           input_schema=configuration.input_schema)


@cache
def _infdb_engine(database: DatabaseSettings | None) -> "sqlalchemy.Engine":
    """One connection for source and sink."""
    from objekttypegenerator.adapters.infdb import connect_to_infdb

    return connect_to_infdb(database)


def _municipalities(arguments: argparse.Namespace, source: BuildingSource) -> list[str]:
    """``--ags``, else the ``AGS`` environment variable (InfDB tool convention), else every Gemeinde."""
    if arguments.ags:
        return list(arguments.ags)
    if os.environ.get("AGS"):
        return [os.environ["AGS"]]
    return source.municipalities()


def _log_diagnostics(ags: str, diagnostics: Diagnostics) -> None:
    LOG.info("%s: %d buildings, %d households, skipped %d non-residential and %d uninhabited, "
             "%d household counts re-estimated, %d house-type conflicts", ags, diagnostics.buildings,
             diagnostics.households, diagnostics.skipped_non_residential, diagnostics.skipped_uninhabited,
             diagnostics.reestimated_households, diagnostics.house_type_conflicts)
    if diagnostics.unsized_heat_pumps:
        LOG.warning("%s: %d heat pumps stay unsized: their buildings have no transmission heat loss "
                    "(run the InfDB tool ro-heat first)", ags, diagnostics.unsized_heat_pumps)
