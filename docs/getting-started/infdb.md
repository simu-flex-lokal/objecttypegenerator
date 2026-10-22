# Running on the InfDB

The ObjectTypeGenerator is designed to run on the [InfDB](../data-sources.md#infdb), a PostgreSQL/PostGIS
database that holds buildings, their geometry and derived attributes. It reads the residential buildings of a
municipality from the input schema and writes its results into an output schema of the same database.

## Workflow

1. **Prepare the InfDB.** Import the buildings and run the basedata step, which estimates occupants, households,
   building types and construction years and computes the envelope surfaces of each building.
2. **Run ro-heat** for the municipality. The InfDB tool ro-heat assigns TABULA constructions to the building
   envelope and stores the transmission heat loss and the refurbishment state of each building. Heat pumps need it
   for their [sizing](../technologies/heat-pump.md#sizing):

    ```bash
    bash tools/tools.sh -t ro-heat <AGS>       # in the InfDB tool repository
    ```

3. **Run the ObjectTypeGenerator:**

    ```bash
    uv sync --extra infdb
    uv run objecttypegenerator run --ags 05374040      # one or more municipality keys (AGS)
    ```

    Without `--ags` the municipalities are taken from the environment variable `AGS`, else all municipalities
    with residential buildings are processed.

If step 2 is missing, heat pumps are still distributed, but they and their thermal storage stay unsized. The run
logs a warning and reports the count in the diagnostics (`unsized_heat_pumps`).

The database connection is set in the `database` section of the [configuration](configuration.md).

## Result tables

`--sink infdb` (the default) writes into the output schema (`data.output.schema`, default `objecttypegenerator`):

| Object | Content | Key / geometry |
| --- | --- | --- |
| `buildings` | [building columns](input-output.md#buildings) + `changelog_id` | primary key `building_objectid` |
| `households` | [household columns](input-output.md#households) + `changelog_id` | primary key `building_objectid, haushalt_nr` |
| `buildings_map` (view) | `buildings` plus the object types of its households, e.g. `PV+BAT ×3, keine ×1` | building footprint (MultiPolygon, EPSG:25832) |
| `households_map` (view) | `households` | building centroid (Point, EPSG:25832) |

Each run replaces the rows of the processed municipalities in one transaction and adds an entry to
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
