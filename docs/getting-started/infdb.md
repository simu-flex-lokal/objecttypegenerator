# InfDB adapter

The [InfDB](../data-sources.md#infdb) is a PostgreSQL/PostGIS database that holds buildings, their geometry and
derived attributes. The InfDB adapter reads the residential buildings of a municipality from its input schema. In
the simuflex pipeline the orchestrator reads the InfDB itself, the LOD2 surfaces included; the adapter serves
programs that use the generator on the InfDB directly.

## Reading

Prepare the InfDB first: import the buildings and run the basedata step, which estimates occupants, households,
building types and construction years.

```python
from pathlib import Path

from objecttypegenerator import api
from objecttypegenerator.adapters.file_io import CsvResultSink
from objecttypegenerator.adapters.infdb import InfdbBuildingSource, connect_to_infdb
from objecttypegenerator.application.input_schema import empty_surfaces

configuration = api.load_run_configuration(Path("configs/config-objecttypegenerator.yml"))
engine = connect_to_infdb(configuration.database)
reference = api.load_reference_data(configuration.reference, configuration.settings)

buildings = InfdbBuildingSource(engine, input_schema=configuration.input_schema).load("05374040")
result = api.generate(buildings, empty_surfaces(), reference, configuration.settings)
CsvResultSink(Path("results")).write(result, "05374040")
```

The InfDB source reads no LOD2 surfaces: in the simuflex pipeline the orchestrator reads them from the InfDB and
passes them in. Without surfaces the buildings have no [building envelope](../methodology/building-description.md):
heat pumps are distributed, but they and their thermal storage stay unsized, and rooftop PV is not placed on roof
surfaces. The diagnostics report the counts (`unsized_heat_pumps`, `unenclosed_buildings`).

The database connection is set in the `database` section of the [configuration](configuration.md).

## Plausibility check

```bash
uv run python scripts/plausibility_check.py --ags 05374040
```

reads one municipality from the InfDB, runs the generator without writing to the database and compares the input
with the Zensus, the generated household sizes and tenure with the Zensus and the technology shares with their
expected values and the KfW margins. The result tables go to `results/`.
