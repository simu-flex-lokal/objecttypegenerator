"""Command line interface and composition root: the only place that wires adapters to the pipeline.

    objecttypegenerator run --config configs/config-objecttypegenerator.yml                 # InfDB → InfDB
    objecttypegenerator run --source csv --input buildings.csv --sink csv --output results/  # no database
    objecttypegenerator download-mastr                                                      # open-mastr bulk
    objecttypegenerator derive-mastr [--ags 05374040]                                       # quantile files
"""

import argparse
import logging
import os
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Sequence

import numpy as np

from objecttypegenerator.adapters.file_io import CsvBuildingSource, CsvResultSink
from objecttypegenerator.adapters.parameter_files import (
    DatabaseSettings,
    RunConfiguration,
    load_construction_period_shares,
    load_design_temperatures,
    load_run_configuration,
    load_technologies,
)
from objecttypegenerator.adapters.quantile_files import COUNTS_FILE, read_counts, with_derived_data
from objecttypegenerator.adapters.zensus_csv import load_census_tables
from objecttypegenerator.application.pipeline import Diagnostics, run_generation
from objecttypegenerator.application.ports import BuildingSource, ResultSink
from objecttypegenerator.application.reference_data import ReferenceData, prepare_reference_data
from objecttypegenerator.application.settings import RunSettings
from objecttypegenerator.domain.errors import ObjectTypeGeneratorError

if TYPE_CHECKING:
    import sqlalchemy

DEFAULT_CONFIG = "configs/config-objecttypegenerator.yml"
LOG = logging.getLogger("objecttypegenerator")


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    # Libraries log at INFO for every query or file; only this tool's own progress is shown at that level.
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s | %(levelname)s: %(message)s")
    LOG.setLevel(logging.INFO)
    try:
        arguments.command(arguments)
    except ObjectTypeGeneratorError as error:
        LOG.error("%s", error)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="objecttypegenerator", description=__doc__,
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
    derive.add_argument("--ags", nargs="*", help="Gemeindeschlüssel to derive for (default: all of Germany)")
    derive.set_defaults(command=derive_mastr_command)
    return parser


def run_command(arguments: argparse.Namespace) -> None:
    configuration = load_run_configuration(Path(arguments.config))
    reference = _reference_data(configuration, configuration.settings)
    source, sink = _source_and_sink(arguments, configuration)
    for ags in _municipalities(arguments, source):
        settings = with_derived_data(configuration.settings, configuration.derived_directory, ags)
        result = run_generation(source.load(ags), reference, settings)
        _log_diagnostics(ags, result.diagnostics)
        sink.write(result, ags)


def download_mastr_command(arguments: argparse.Namespace) -> None:
    from objecttypegenerator.adapters.mastr_download import download_mastr

    download_mastr()


def derive_mastr_command(arguments: argparse.Namespace) -> None:
    from objecttypegenerator.adapters.mastr_derive import DEFAULT_DATABASE, derive_mastr_distributions

    configuration = load_run_configuration(Path(arguments.config))
    for ags in arguments.ags or [None]:
        counts = derive_mastr_distributions(arguments.database or DEFAULT_DATABASE, configuration.derived_directory,
                                            ags, cutoff=configuration.mastr_cutoff)
        for file_name, units in counts.items():
            LOG.info("%s %s: quantiles of %d MaStR units", ags or "Germany", file_name, units)
        if ags:
            LOG.info("%s: fixed counts %s", ags, read_counts(configuration.derived_directory / ags / COUNTS_FILE))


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
            raise ObjectTypeGeneratorError("--source csv needs --input <buildings.csv>")
        return CsvBuildingSource(arguments.input)
    from objecttypegenerator.adapters.infdb import InfdbBuildingSource

    return InfdbBuildingSource(_infdb_engine(configuration.database), input_schema=configuration.input_schema,
                               heat_loss_schema=configuration.heat_loss_schema)


def _sink(arguments: argparse.Namespace, configuration: RunConfiguration) -> ResultSink:
    if arguments.sink == "csv":
        return CsvResultSink(arguments.output)
    from objecttypegenerator.adapters.infdb import InfdbResultSink

    return InfdbResultSink(_infdb_engine(configuration.database), output_schema=configuration.output_schema,
                           input_schema=configuration.input_schema)


@cache
def _infdb_engine(database: DatabaseSettings | None) -> "sqlalchemy.Engine":
    """One connection for source and sink."""
    from objecttypegenerator.adapters.infdb import connect_to_infdb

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
    if diagnostics.unplaced_units:
        LOG.warning("%s: %d units of fixed technology counts found no eligible building", ags,
                    diagnostics.unplaced_units)
    if diagnostics.unsized_heat_pumps:
        LOG.warning("%s: %d heat pumps stay unsized: their buildings have no transmission heat loss "
                    "(run the InfDB tool ro-heat first)", ags, diagnostics.unsized_heat_pumps)
