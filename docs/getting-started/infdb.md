# InfDB adapters

The [InfDB](../data-sources.md#infdb) is a PostgreSQL/PostGIS database that holds buildings, their geometry and
derived attributes. The InfDB adapters read the residential buildings of a municipality from its input schema and
write results into an output schema of the same database. In the simuflex pipeline the orchestrator reads the InfDB
itself; the adapters serve programs that use the generator on the InfDB directly.

## Reading and writing

Prepare the InfDB first: import the buildings and run the basedata step, which estimates occupants, households,
building types and construction years.

```python
from pathlib import Path

from objecttypegenerator import api
from objecttypegenerator.adapters.infdb import InfdbBuildingSource, InfdbResultSink, connect_to_infdb
from objecttypegenerator.adapters.parameter_files import load_run_configuration
from objecttypegenerator.application.input_schema import empty_surfaces

configuration = load_run_configuration(Path("configs/config-objecttypegenerator.yml"))
engine = connect_to_infdb(configuration.database)
reference = api.load_reference_data(configuration.reference, configuration.settings)

buildings = InfdbBuildingSource(engine, input_schema=configuration.input_schema).load("05374040")
result = api.generate(buildings, empty_surfaces(), reference, configuration.settings)
InfdbResultSink(engine, output_schema=configuration.output_schema,
                input_schema=configuration.input_schema).write(result, "05374040")
```

The InfDB source reads no LOD2 surfaces: in the simuflex pipeline the orchestrator reads them from the InfDB and
passes them in. Without surfaces the buildings have no [building envelope](../methodology/building-description.md):
heat pumps are distributed, but they and their thermal storage stay unsized, and rooftop PV is not placed on roof
surfaces. The diagnostics report the counts (`unsized_heat_pumps`, `unenclosed_buildings`).

The database connection is set in the `database` section of the [configuration](configuration.md).

## Result tables

`InfdbResultSink` writes into the output schema (`data.output.schema`, default `objecttypegenerator`):

| Object | Content | Key / geometry |
| --- | --- | --- |
| `buildings` | [building columns](input-output.md#buildings) + `changelog_id` | primary key `building_objectid` |
| `households` | [household columns](input-output.md#households) + `changelog_id` | primary key `building_objectid, haushalt_nr` |
| `buildings_map` (view) | `buildings` plus the object types of its households, e.g. `PV+BAT ×3, keine ×1` | building footprint (MultiPolygon, EPSG:25832) |
| `households_map` (view) | `households` | building centroid (Point, EPSG:25832) |

Each write replaces the rows of its municipality in one transaction and adds an entry to
`public.changelog`. The two views are recreated after every write.

## Viewing the results in QGIS

Add `buildings_map` or `households_map` through the PostGIS connection of the InfDB and choose
`building_objectid` (resp. `building_objectid, haushalt_nr`) as feature id. Style the layer by `objekttyp`,
`pv_vorhanden` or any size column.

## Plausibility check

```bash
uv run python scripts/plausibility_check.py --ags 05374040
```

reads one municipality from the InfDB, runs the generator without writing to the database and compares the input
with the Zensus, the generated household sizes and tenure with the Zensus and the technology shares with their
expected values and the KfW margins. The result tables go to `results/`.
