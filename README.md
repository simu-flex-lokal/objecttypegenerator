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
from objecttypegenerator.adapters.parameter_files import (
    load_construction_period_shares, load_design_temperatures, load_technologies, resolve_path)
from objecttypegenerator.adapters.zensus_csv import load_census_tables
from objecttypegenerator.application.pipeline import run_generation
from objecttypegenerator.application.reference_data import prepare_reference_data
from objecttypegenerator.application.settings import RunSettings

settings = RunSettings(seed=42)
reference = prepare_reference_data(                       # once; calibrates all cross matrices
    load_census_tables(Path("additional-information")),
    load_technologies(resolve_path("package:kfw/kfw_2025.yaml", Path.cwd())),
    load_construction_period_shares(resolve_path("package:kfw/construction_period_shares.yaml", Path.cwd())),
    load_design_temperatures(resolve_path("package:din_ts_12831/design_temperatures.csv", Path.cwd())),
    settings=settings,
)
result = run_generation(buildings_frame, reference, settings)
result.buildings, result.households, result.diagnostics
```

`buildings_frame` is any pandas DataFrame with the input schema below. Nothing is written anywhere unless you
pass the result to a sink (`CsvResultSink`, `InfdbResultSink`) or save it yourself.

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
| `transmission_heat_loss_w_per_k` | optional, H_T = Σ U·A of the envelope in W/K (InfDB tool ro-heat); heat pumps stay unsized without it |
| `window_replacement_year` | optional, year the windows were last replaced, empty if never (InfDB tool ro-heat); airtightness for the heat load |
| `postcode` | optional, postcode (with or without leading zero) for the DIN/TS 12831-1 design outdoor temperature |
| `roof_area_m2` | optional, roof surface in m² (summed LoD2 RoofSurface from the InfDB); PV systems are fitted to the roof potential (`roof_area_m2 · pv_roof_usable_fraction · pv_kwp_per_m2`) by size class, see [rooftop PV](docs/technologies/pv.md#fitting-to-the-roof); unrestricted without it |
| `roof_pv_potential_kwp` | optional, installable rooftop PV in kWp (Solarkataster NRW, added by the InfDB adapter where loaded); replaces the roof-area potential, 0 = no suitable roof and no rooftop PV, see [data sources](docs/data-sources.md#solarkataster-nrw) |

### Output

- **buildings:** `building_objectid, gemeindeschluessel, haustyp, gemeindetyp, baujahr, personen, haushalte,
  haushalte_neu_geschaetzt, eigentuemeranteil, pv_vorhanden, pv_leistung_kwp, batterie_vorhanden,
  batterie_kapazitaet_kwh, waermepumpe_vorhanden, waermepumpe_leistung_kw, waermespeicher_vorhanden,
  waermespeicher_volumen_l`
- **households:** `building_objectid, gemeindeschluessel, haushalt_nr, personen, eigentum, eauto_vorhanden,
  balkonkraftwerk_vorhanden, balkonkraftwerk_leistung_kwp, objekttyp` (e.g. `PV+BAT+WP+WS+EV`, `keine`)

Sizes are empty where the technology is absent. KfW shares refer to households. Compare aggregated results
weighted by households, not per building.

## Command line

```bash
# InfDB → InfDB (schema "objecttypegenerator"); Gemeinden from --ags, else $AGS, else all
uv run objecttypegenerator run --ags 09185149
# CSV → CSV, no database
uv run objecttypegenerator run --source csv --input buildings.csv --sink csv --output results/
# MaStR size distributions (optional; otherwise the fallbacks from the config are used)
uv run objecttypegenerator download-mastr && uv run objecttypegenerator derive-mastr
# ... of one Gemeinde, stored in data/derived/<AGS>/ and preferred over the ones of Germany for it;
# also fixes how many buildings get PV and a battery
uv run objecttypegenerator derive-mastr --ags 05374040
```

### Results in the InfDB (and QGIS)

`--sink infdb` writes into the output schema (`data.output.schema`, default `objecttypegenerator`) of the same database:

| object | content | key / geometry |
| --- | --- | --- |
| `objecttypegenerator.buildings` | building output columns (see above) + `changelog_id` | PK `building_objectid` |
| `objecttypegenerator.households` | household output columns + `changelog_id` | PK `building_objectid, haushalt_nr` |
| `objecttypegenerator.buildings_map` (view) | `buildings` + Objekttypen of the households (`"PV+BAT ×3, keine ×1"`) | footprint from `basedata.buildings.geom` (MultiPolygon, EPSG:25832) |
| `objecttypegenerator.households_map` (view) | `households` | building centroid (Point) |

Heat pumps are sized with the transmission heat loss and the window replacement year from the InfDB tool **ro-heat**
(`ro_heat.buildings_rc` and `buildings_refurbished_status`, schema `data.input.heat_loss_schema`). Run it for the Gemeinde first (`bash tools/tools.sh -t ro-heat <AGS>` in
infdb-pylovo); otherwise heat pumps are distributed but unsized and the run logs a warning. Method, parameters,
the Reichshof check and the open points: [PLANNING.md, section 5](PLANNING.md#5--wärmepumpen-verteilen-und-dimensionieren).

Each run replaces the Gemeinde's rows (delete by `gemeindeschluessel` + insert, one transaction, entry in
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
  cli.py         composition root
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