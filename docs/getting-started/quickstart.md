# Quickstart

The tool runs without a database: buildings come from a CSV file or a pandas DataFrame, results go to CSV files or
stay in memory.

## Command line, CSV in and out

Prepare a CSV file with one row per building in the [input schema](input-output.md#input), then run

```bash
uv run objecttypegenerator run --source csv --input buildings.csv --sink csv --output results/
```

The command processes every municipality (column `gemeindeschluessel`) in the file and writes a building table and a
household table per municipality to `results/` (`buildings_<AGS>.csv`,
`households_<AGS>.csv`). The [output](input-output.md#output) explains the columns.

## Python, as a library

```python
from pathlib import Path

import pandas as pd

from objecttypegenerator.adapters.parameter_files import (
    load_construction_period_shares, load_design_temperatures, load_technologies, resolve_path)
from objecttypegenerator.adapters.zensus_csv import load_census_tables
from objecttypegenerator.application.pipeline import run_generation
from objecttypegenerator.application.reference_data import prepare_reference_data
from objecttypegenerator.application.settings import RunSettings

settings = RunSettings(seed=42)
reference = prepare_reference_data(          # once per session; calibrates all probabilities
    load_census_tables(Path("additional-information")),
    load_technologies(resolve_path("package:kfw/kfw_2025.yaml", Path.cwd())),
    load_construction_period_shares(resolve_path("package:kfw/construction_period_shares.yaml", Path.cwd())),
    load_design_temperatures(resolve_path("package:din_en_12831/design_temperatures.csv", Path.cwd())),
    settings=settings,
)

buildings = pd.read_csv("buildings.csv")
result = run_generation(buildings, reference, settings)

result.buildings      # one row per building
result.households     # one row per household, with its object type
result.diagnostics    # counts of skipped buildings, re-estimated households, unsized heat pumps …
```

Nothing is written unless the result is passed to a sink (`CsvResultSink`, `InfdbResultSink`) or saved explicitly.

## Reproducibility

Every run is reproducible from its seed (`run.seed` in the configuration, `RunSettings(seed=…)` in Python). Each
step and each municipality draws from its own random stream, derived from the seed, the name of the step and the
municipality key. Results of a municipality therefore do not depend on which other municipalities are processed in
the same run, and adding a technology does not change the draws of the others.

## Reading the results

Technology shares in the KfW-Energiewendebarometer refer to **households**. When you compare generated shares with
the KfW values, weight buildings by their number of households. The share of *buildings* with PV is much higher than
the share of *households* with PV, because single-family houses have PV far more often than apartment buildings.
