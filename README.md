# ObjectTypeGenerator

Distributes households and energy technologies onto residential InfDB buildings. Each building and household
gets an *Objekttyp*, i.e. a combination of PV, battery storage, heat pump, thermal storage, EV and balcony PV,
plus sizes. The probabilities are KfW-Energiewendebarometer shares conditioned on house type × tenure,
Gemeindetyp and Baualtersklasse. They are calibrated by IPF against Zensus 2022 household weights.

**Documentation:** <https://simu-flex-lokal.github.io/objecttypegenerator/> (usage, methodology, one page per
technology, data sources and references). The sources are in `docs/`; preview them locally with
`uv run --group docs zensical serve`. The working notes behind the methodology are in [PLANNING.md](PLANNING.md) and
[DATENQUELLEN.md](DATENQUELLEN.md) (German).

## Installation

```bash
uv sync                                # core: numpy, pandas, pyyaml
uv sync --extra infdb                  # + SQLAlchemy, psycopg2 (read/write the InfDB)
uv sync --extra mastr                  # + open-mastr (MaStR size distributions)
uv sync --all-extras
```

## Usage as a library (no database needed)

```python
from pathlib import Path
from objecttypegenerator import api

settings = api.load_run_settings(Path("configs/config-objecttypegenerator.yml"))
reference = api.load_reference_data(api.ReferencePaths(zensus_directory=Path("additional-information")),
                                    settings)                    # once; calibrates all cross matrices
result = api.generate(buildings_frame, surfaces_frame, reference, settings)
result.buildings, result.households, result.building_physics, result.building_surfaces, result.diagnostics
```

`buildings_frame` and `surfaces_frame` are pandas DataFrames with the input schemas below. `ReferencePaths`
defaults to the files shipped in the package; `api.prepare_reference_data(api.ReferenceInputs(...), settings=…)`
takes the reference data in memory instead. Nothing is written anywhere unless you pass the result to a sink
(`CsvResultSink`, `InfdbResultSink`) or save it yourself.

### Input schema (one row per building; InfDB column names)

| column | content |
| --- | --- |
| `objectid` | unique building id |
| `gemeindeschluessel` | 8-digit AGS |
| `building_type` | `SFH`, `TH`, `MFH`, `AB` (rows without a type are skipped as non-residential) |
| `occupants` | persons (≥ 1; buildings without occupants are skipped as uninhabited) |
| `households` | households (may be missing; implausible values are re-estimated) |
| `construction_year` | InfDB class: `-1919`, `1919-1948`, …, `2011-2019`, `2020-` |
| `latitude`, `longitude` | WGS84 (location for the design outdoor temperature where the postcode is missing) |
| `mean_household_size_cell`, `mean_dwelling_area_m2` | optional, values of the 100 m Zensus cell |
| `postcode` | optional, postcode (with or without leading zero) for the DIN/TS 12831-1 design outdoor temperature |
| `roof_pv_potential_kwp` | optional, installable rooftop PV in kWp (Solarkataster NRW, added by the InfDB adapter where loaded); replaces the potential of the roof surfaces, 0 = no suitable roof and no rooftop PV, see [data sources](docs/data-sources.md#solarkataster-nrw) |

`transmission_heat_loss_w_per_k`, `window_replacement_year` and `roof_area_m2` are refused: the envelope and the
roof potential come from the surfaces.

### Surfaces (one row per LOD2 surface)

| column | content |
| --- | --- |
| `objectid` | building id |
| `element` | `wall`, `roof`, `floor` |
| `area_m2`, `tilt_deg`, `azimuth_deg` | area, tilt from the horizontal, azimuth clockwise from north (180 = south; required for walls) |

Without surfaces the buildings have no envelope: heat pumps and thermal storage stay unsized, and PV is fitted to the
Solarkataster only. See [Building description](docs/methodology/building-description.md).

### Output

- **buildings:** `building_objectid, gemeindeschluessel, haustyp, gemeindetyp, baujahr, personen, haushalte,
  haushalte_neu_geschaetzt, eigentuemeranteil, pv_vorhanden, pv_leistung_kwp, batterie_vorhanden,
  batterie_kapazitaet_kwh, waermepumpe_vorhanden, waermepumpe_leistung_kw, waermespeicher_vorhanden,
  waermespeicher_volumen_l`
- **households:** `building_objectid, gemeindeschluessel, haushalt_nr, personen, eigentum, eauto_vorhanden,
  balkonkraftwerk_vorhanden, balkonkraftwerk_leistung_kwp, objekttyp` (e.g. `PV+BAT+WP+WS+EV`, `keine`)
- **building_physics:** `objectid, tabula_archetype, heated_area_m2, g_value, thermal_mass_class,
  transmission_w_per_k, ventilation_w_per_k, design_outdoor_temperature_c, design_heat_load_kw,
  supply_temperature_c, hot_water_kwh_per_day`
- **building_surfaces:** `objectid, element, azimuth_deg, tilt_deg, area_m2, u_value_w_per_m2k, tabula_variant,
  pv_kwp` (walls reduced by their windows, one window surface per wall)

Sizes are empty where the technology is absent. KfW shares refer to households. Compare aggregated results
weighted by households, not per building.

The generator has no command line; it is called from Python, in the simuflex pipeline by the orchestrator.

## MaStR size distributions

Optional; without them the fallbacks from the config are used. The files of one Gemeinde go to
`data/derived/<AGS>/`, are preferred over the ones of Germany for it, and fix how many buildings get PV and a
battery (`with_derived_data`).

```python
from pathlib import Path
from objecttypegenerator.adapters.mastr_derive import DEFAULT_DATABASE, derive_mastr_distributions
from objecttypegenerator.adapters.mastr_download import download_mastr

download_mastr()                                                          # open-mastr bulk export
derive_mastr_distributions(DEFAULT_DATABASE, Path("data/derived"))        # Germany
derive_mastr_distributions(DEFAULT_DATABASE, Path("data/derived"), "05374040")  # one Gemeinde
```

## InfDB adapters

`InfdbBuildingSource(engine, input_schema=…).load(ags)` reads the buildings of a Gemeinde in the input schema.
`InfdbResultSink(engine, output_schema=…, input_schema=…).write(result, ags)` writes into the output schema
(`data.output.schema`, default `objecttypegenerator`) of the same database:

| object | content | key / geometry |
| --- | --- | --- |
| `objecttypegenerator.buildings` | building output columns (see above) + `changelog_id` | PK `building_objectid` |
| `objecttypegenerator.households` | household output columns + `changelog_id` | PK `building_objectid, haushalt_nr` |
| `objecttypegenerator.buildings_map` (view) | `buildings` + Objekttypen of the households (`"PV+BAT ×3, keine ×1"`) | footprint from `basedata.buildings.geom` (MultiPolygon, EPSG:25832) |
| `objecttypegenerator.households_map` (view) | `households` | building centroid (Point) |

The InfDB source reads no LOD2 surfaces; in the simuflex pipeline the orchestrator passes them. Without them
heat pumps are distributed but unsized (`diagnostics.unsized_heat_pumps`). The tables `building_physics` and
`building_surfaces` are written only by the CSV sink so far. Method, parameters and the open points:
[PLANNING.md, section 5](PLANNING.md#5--wärmepumpen-verteilen-und-dimensionieren) and
[Building description](docs/methodology/building-description.md).

Each write replaces the Gemeinde's rows (delete by `gemeindeschluessel` + insert, one transaction, entry in
`public.changelog`). The views are recreated after every write; in QGIS add them via the PostGIS connection and
choose `building_objectid` (resp. `building_objectid, haushalt_nr`) as the feature id.

Configuration is in `configs/config-objecttypegenerator.yml`: database connection (`database`: host, port, name,
user, password), seed, parameter files, Zensus directory, fallbacks and placeholders. `package:<path>` refers to `src/objecttypegenerator/data/`. KfW values are in
`src/objecttypegenerator/data/kfw/kfw_2025.yaml`. Once the KfW 2026
Tabellenband is published, add a new file and point `run.technologies` to it. No code changes are needed.

## Architecture

Ports and adapters. Dependencies point inward, and `tests/test_architecture.py` enforces this.

```
src/objecttypegenerator/
  domain/        pure numpy: categories, IPF calibration, weights, household sizes, tenure, Gemeindetyp,
                 technology specs (E1 Requires, E2 extra margin, E3 ExcludedBy), draws, sizing,
                 design heat load (DIN EN 12831), Objekttyp
  application/   ports (BuildingSource, ResultSink), settings, input schema, reference data,
                 pipeline (policy only)
  adapters/      Zensus CSV, parameter files, quantile files, MaStR, CSV files, InfDB (all SQL)
  api.py         public interface: run settings, reference data, generate
```

Randomness: each step and Gemeinde gets its own stream from (seed, step, AGS). Results are reproducible and
independent of which other Gemeinden are processed in the same run.

## Tests

```bash
uv run pytest                 # unit, adapter, pipeline and real-data tests (offline)
AGS=<ags> uv run pytest -m infdb   # against a running InfDB (writes to schema objecttypegenerator_test)
uv run ruff check && uv run mypy src
```

Plausibility check of one InfDB Gemeinde (input vs. Zensus, generated households and technology shares vs. their
expected values and KfW; writes the result tables to `results/`, nothing to the database):

```bash
uv run python scripts/plausibility_check.py --ags 05374040
```