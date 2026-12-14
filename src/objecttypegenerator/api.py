"""Public interface of the object type generator for other programs (G4–G6): reference data, run settings and the
generation of object types and building description.

    configuration = load_run_configuration(Path("configs/config-objecttypegenerator.yml"))
    settings = configuration.settings
    reference = load_reference_data(configuration.reference, settings)
    result = generate(buildings, surfaces, reference,
                      with_derived_data(settings, configuration.derived_directory, ags))

``buildings`` and ``surfaces`` follow the schema in ``application.input_schema``. A caller holding the reference
tables in memory builds ``ReferenceInputs`` and calls ``prepare_reference_data`` instead of ``load_reference_data``.
"""

from pathlib import Path

import pandas as pd

from objecttypegenerator.adapters.parameter_files import (
    ReferencePaths,
    RunConfiguration,
    load_reference_inputs,
    load_run_configuration,
)
from objecttypegenerator.adapters.quantile_files import with_derived_data
from objecttypegenerator.application.pipeline import Diagnostics, GenerationResult, run_generation
from objecttypegenerator.application.reference_data import ReferenceData, ReferenceInputs, prepare_reference_data
from objecttypegenerator.application.settings import BuildingSettings, RunSettings
from objecttypegenerator.domain.errors import InputValidationError, ObjectTypeGeneratorError, ParameterError
from objecttypegenerator.domain.technologies import TechnologyTarget

__all__ = [
    "BuildingSettings",
    "Diagnostics",
    "GenerationResult",
    "InputValidationError",
    "ObjectTypeGeneratorError",
    "ParameterError",
    "ReferenceData",
    "ReferenceInputs",
    "ReferencePaths",
    "RunConfiguration",
    "RunSettings",
    "TechnologyTarget",
    "generate",
    "load_reference_data",
    "load_run_configuration",
    "load_run_settings",
    "prepare_reference_data",
    "with_derived_data",
]


def load_run_settings(path: Path) -> RunSettings:
    """The run settings of a configuration file (``configs/config-objecttypegenerator.yml``)."""
    return load_run_configuration(path).settings


def load_reference_data(paths: ReferencePaths, settings: RunSettings) -> ReferenceData:
    """Reads the reference tables and calibrates every technology with the targets of ``settings``."""
    return prepare_reference_data(load_reference_inputs(paths), settings=settings)


def generate(
    buildings: pd.DataFrame, surfaces: pd.DataFrame, reference: ReferenceData, settings: RunSettings
) -> GenerationResult:
    """Households, technologies with sizes and the building description of every Gemeinde in ``buildings``.

    Raises:
        InputValidationError: Listing every problem of ``buildings`` and ``surfaces``.
    """
    return run_generation(buildings, reference, settings, surfaces=surfaces)
