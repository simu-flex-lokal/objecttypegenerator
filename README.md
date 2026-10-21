# ObjektTypeGenerator

Distributes households and energy technologies onto residential InfDB buildings. Each building and household
gets an *Objekttyp*, i.e. a combination of PV, battery storage, heat pump, thermal storage, EV and balcony PV,
plus sizes. The probabilities are KfW-Energiewendebarometer shares conditioned on house type × tenure,
Gemeindetyp and Baualtersklasse. They are calibrated by IPF against Zensus 2022 household weights.

The methodology is in [PLANNING.md](PLANNING.md) and the data sources are in [DATENQUELLEN.md](DATENQUELLEN.md).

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
from objekttypegenerator.adapters.parameter_files import (
    load_construction_period_shares, load_design_temperatures, load_technologies, resolve_path)
from objekttypegenerator.adapters.zensus_csv import load_census_tables
from objekttypegenerator.application.pipeline import run_generation
from objekttypegenerator.application.reference_data import prepare_reference_data
from objekttypegenerator.application.settings import RunSettings

settings = RunSettings(seed=42)
reference = prepare_reference_data(                       # once; calibrates all cross matrices
    load_census_tables(Path("additional-information")),
    load_technologies(resolve_path("package:kfw/kfw_2025.yaml", Path.cwd())),
    load_construction_period_shares(resolve_path("package:kfw/construction_period_shares.yaml", Path.cwd())),
    load_design_temperatures(resolve_path("package:din_en_12831/design_temperatures.csv", Path.cwd())),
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
| `latitude`, `longitude` | WGS84 (location for the DIN EN 12831 design outdoor temperature) |
| `mean_household_size_cell`, `mean_dwelling_area_m2` | optional, values of the 100 m Zensus cell |
| `transmission_heat_loss_w_per_k` | optional, H_T = Σ U·A of the envelope in W/K (InfDB tool ro-heat); heat pumps stay unsized without it |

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
# InfDB → InfDB (schema "objekttypegenerator"); Gemeinden from --ags, else $AGS, else all
uv run objekttypegenerator run --ags 09185149
# CSV → CSV, no database
uv run objekttypegenerator run --source csv --input buildings.csv --sink csv --output results/
# MaStR size distributions (optional; otherwise the fallbacks from the config are used)
uv run objekttypegenerator download-mastr && uv run objekttypegenerator derive-mastr
```

### Results in the InfDB (and QGIS)

`--sink infdb` writes into the output schema (`data.output.schema`, default `objekttypegenerator`) of the same database:

| object | content | key / geometry |
| --- | --- | --- |
| `objekttypegenerator.buildings` | building output columns (see above) + `changelog_id` | PK `building_objectid` |
| `objekttypegenerator.households` | household output columns + `changelog_id` | PK `building_objectid, haushalt_nr` |
| `objekttypegenerator.buildings_map` (view) | `buildings` + Objekttypen of the households (`"PV+BAT ×3, keine ×1"`) | footprint from `basedata.buildings.geom` (MultiPolygon, EPSG:25832) |
| `objekttypegenerator.households_map` (view) | `households` | building centroid (Point) |

Heat pumps are sized with the transmission heat loss from the InfDB tool **ro-heat** (`ro_heat.buildings_rc`,
schema `data.input.heat_loss_schema`). Run it for the Gemeinde first (`bash tools/tools.sh -t ro-heat <AGS>` in
infdb-pylovo); otherwise heat pumps are distributed but unsized and the run logs a warning. Method, parameters,
the Reichshof check and the open points: [PLANNING.md, section 5](PLANNING.md#5--wärmepumpen-verteilen-und-dimensionieren).

Each run replaces the Gemeinde's rows (delete by `gemeindeschluessel` + insert, one transaction, entry in
`public.changelog`). The views are recreated after every write; in QGIS add them via the PostGIS connection and
choose `building_objectid` (resp. `building_objectid, haushalt_nr`) as the feature id.

Configuration is in `configs/config-objekttypegenerator.yml`: database connection (`database`: host, port, name,
user, password), seed, parameter files, Zensus directory, fallbacks and placeholders. `package:<path>` refers to `src/objekttypegenerator/data/`. KfW values are in
`src/objekttypegenerator/data/kfw/kfw_2025.yaml`. Once the KfW 2026
Tabellenband is published, add a new file and point `run.technologies` to it. No code changes are needed.

## Architecture

Ports and adapters. Dependencies point inward, and `tests/test_architecture.py` enforces this.

```
src/objekttypegenerator/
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
AGS=<ags> uv run pytest -m infdb   # against a running InfDB (writes to schema objekttypegenerator_test)
uv run ruff check && uv run mypy src
```

Plausibility check of one InfDB Gemeinde (input vs. Zensus, generated households and technology shares vs. their
expected values and KfW; writes the result tables to `results/`, nothing to the database):

```bash
uv run python scripts/plausibility_check.py --ags 05374040
```

---

## Original notes

Implementation status per question: see the table at the top of [PLANNING.md](PLANNING.md).

The results are meant as input for infdb-pylovo.
It should create:

1. MASTR Data for PV
2. Households
   - the number of occupants per household
   - cars (seperated BEV vs Fuel) per household [MiD2023text](additional-information/MiD2023_Codepläne_B1_Standard_v1.1.xlsx)
3. Technology equipment per building - PV - Battery - HeatPump - Buffer
   It should use conditional probabilities (for the technology) shown in [KfW-Energiewendebarometer 2022](additional-information/KfW-Energiewendebarometer-2022-Methoden-und-Tabellenband.pdf) / [KfW-Energiewendebarometer 2026](additional-information/KfW-Energiewendebarometer-2026.pdf) and combine these in the best way possible considering the already existing data in the infdb. As the contingency tables of KFW-Energiewendebarometer 2026 is not yet published, we should prepare the internal logic based on the contingency tables of 2022, and then on publish refactor relevant code and tables!

Übergeordnete Fragestellungen:

- [x] Wie generieren wir Personenanzahl für Haushalte?
- [ ] Wie verteilen wir PV auf Gebäude?
- [ ] Wie dimensionieren wir PV?
- [ ] Wie verteilen wir Wärmepumpen auf Gebäude?
- [ ] Wie dimensionieren wir Wärmepumpen?
- [ ] Wie verteilen wir Batteriespeicher auf Gebäude?
- [ ] Wie dimensionieren wir Batteriespeicher?
- [ ] Wie verteilen wir Pufferspeicher?
- [ ] Wie dimensionieren wir Pufferspeicher?
- [ ] Wie verteilen wir E-Autos?

Dazu stehen unmittelbar Daten der InfDB (kann unter ../infdb-pylovo/ als docker container gestartet werden), [MiD2023text](additional-information/MiD2023_Codepläne_B1_Standard_v1.1.xlsx), [KfW-Energiewendebarometer 2022](additional-information/KfW-Energiewendebarometer-2022-Methoden-und-Tabellenband.pdf) und [KfW-Energiewendebarometer 2026](additional-information/KfW-Energiewendebarometer-2026.pdf) zur Verfügung.

An die Fragestellungen soll wissenschaftlich herangegangen werden um nach und nach für jede einen Lösungsansatz zu entwickeln!

- [ ] PV mit Batteriespeicher aus MASTR ersichtlich?
- [ ] WP immer mit Pufferspeicher? Hypothese Ralf!
- [ ] Pufferspeicher dimensionierung mit Christian sprechen
