# Quickstart

The tool is a Python library without a command line and runs without a database: buildings and their LOD2
surfaces come as pandas DataFrames, results stay in memory until they are saved.

```python
from pathlib import Path

import pandas as pd

from objecttypegenerator import api

settings = api.load_run_settings(Path("configs/config-objecttypegenerator.yml"))
reference = api.load_reference_data(          # once per session; calibrates all probabilities
    api.ReferencePaths(zensus_directory=Path("additional-information")), settings)

buildings = pd.read_csv("buildings.csv")
surfaces = pd.read_csv("surfaces.csv")
result = api.generate(buildings, surfaces, reference, settings)

result.buildings          # one row per building
result.households         # one row per household, with its object type
result.building_physics   # building description: archetype, heat loss, design heat load …
result.building_surfaces  # envelope surfaces with U-values and PV per roof surface
result.diagnostics        # counts of skipped buildings, re-estimated households, unsized heat pumps …
```

The [input schema](input-output.md#input) describes both tables, the [output](input-output.md#output) the results.
Nothing is written unless the result is passed to a sink (`CsvResultSink`, `InfdbResultSink`) or saved explicitly:

```python
from objecttypegenerator.adapters.file_io import CsvResultSink

CsvResultSink(Path("results")).write(result, "05374040")   # buildings_05374040.csv, households_05374040.csv, …
```

## Reproducibility

Every run is reproducible from its seed (`run.seed` in the configuration, `RunSettings(seed=…)` in Python). Each
step and each municipality draws from its own random stream, derived from the seed, the name of the step and the
municipality key. Results of a municipality therefore do not depend on which other municipalities are processed in
the same run, and adding a technology does not change the draws of the others.

## Reading the results

Technology shares in the KfW-Energiewendebarometer refer to **households**. When you compare generated shares with
the KfW values, weight buildings by their number of households. The share of *buildings* with PV is much higher than
the share of *households* with PV, because single-family houses have PV far more often than apartment buildings.
