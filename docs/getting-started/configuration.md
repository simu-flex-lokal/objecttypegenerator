# Configuration

All settings of a run are in one YAML file, by default `configs/config-objecttypegenerator.yml`:

```python
from objecttypegenerator import api

settings = api.load_run_settings(Path("my-config.yml"))
```

`api.load_run_configuration` returns the whole file, with the database section, the paths of the reference data and
the directory of the MaStR distributions.

Relative paths are relative to the configuration file. `package:<path>` refers to the data files shipped with the
package in `src/objecttypegenerator/data/`. Every key is optional; missing keys take the defaults shown below.

## Database and schema

```yaml
objecttypegenerator:
    database:                  # only used by the InfDB adapter
        host: localhost
        port: 54329
        name: infdb
        user: infdb_user
        password: "infdb"
    data:
        input:
            schema: basedata           # InfDB buildings
```

## Run and reference data

```yaml
    run:
        seed: 42
        technologies: "package:kfw/kfw_2025.yaml"
        construction_period_shares: "package:kfw/construction_period_shares.yaml"
        design_temperatures: "package:din_ts_12831/design_temperatures.csv"
        tabula: "package:tabula/tabula_de.csv"
        zensus_directory: "../additional-information"
        derived_directory: "../data/derived"
```

| Key | Meaning |
| --- | --- |
| `seed` | base seed of all random streams ([Reproducibility](quickstart.md#reproducibility)) |
| `technologies` | technology shares and their margins ([Technology distribution](../methodology/technology-distribution.md#parameter-file)) |
| `construction_period_shares` | distribution of households over construction periods ([heat pump](../technologies/heat-pump.md#distribution)) |
| `design_temperatures` | design outdoor temperatures per postcode ([heat pump](../technologies/heat-pump.md#design-heat-load)) |
| `tabula` | TABULA archetypes ([Building description](../methodology/building-description.md), [Data sources](../data-sources.md#tabula)) |
| `zensus_directory` | the Zensus 2022 CSV tables |
| `derived_directory` | MaStR quantile files written by `derive_mastr_distributions`; where they exist they replace the size fallbacks |
| `mastr_cutoff_date` | stock date of `derive_mastr_distributions`, default 31 March 2025 (end of the KfW 2025 survey); derive again after changing it |

## Households and construction years

```yaml
    households:
        max_mean_household_size: 6.0
        min_households_for_municipality: 50
    construction_years:
        earliest: 1860
        latest: 2022
```

| Key | Meaning |
| --- | --- |
| `max_mean_household_size` | buildings with more persons per household are treated as an input artefact and their number of households is re-estimated ([Households](../methodology/households.md#number-of-households)) |
| `min_households_for_municipality` | below this number of households in a dwelling class, the household-size shares of the federal state are used |
| `earliest`, `latest` | bounds of the open construction year classes `-1919` and `2020-` |

## Calibration

```yaml
    calibration:
        tolerance: 1.0e-10
        max_iterations: 1000
```

Convergence criterion and iteration limit of the [iterative proportional fitting](../methodology/technology-distribution.md#calibration-by-iterative-proportional-fitting).

## Sizing

```yaml
    sizing:
        pv_kwp:                                  # fallback, replaced by MaStR quantiles
            efh_zfh: {uniform: [3, 10]}
            mfh: {uniform: [5, 20]}
        battery_kwh_per_kwp: {fixed: 1.0}        # fallback, replaced by MaStR quantiles
        balcony_pv_kwp: {fixed: 0.8}             # fallback, replaced by MaStR quantiles
        heat_pump:
            blocking_hours_per_day: 0
        thermal_storage:
            litres_per_kw: 20
            litres_per_kw_and_blocking_hour: 35
```

Distributions are written as `{uniform: [low, high]}` or `{fixed: value}`. The meaning of each value and its source
are explained on the pages of [PV](../technologies/pv.md#sizing), [battery](../technologies/battery.md#sizing),
[balcony PV](../technologies/balcony-pv.md#sizing), [heat pump](../technologies/heat-pump.md#sizing) and
[thermal storage](../technologies/thermal-storage.md#sizing).

## Building description

```yaml
    building_description:
        indoor_temperature_c: 20.0
        ventilation:
            air_change_per_hour: 0.5
            airtight_air_change_per_hour: 0.25
            airtight_from_year: 1995
            leaky_air_change_per_hour: 1.0
            leaky_before_year: 1977
            room_height_m: 2.5
        refurbishment_shares:
            until_1978:
                wall: [0.60, 0.35, 0.05]
                ...                              # roof, floor, window; y1979_1994, y1995_2001, from_2002
        supply_temperature:
            base_c: 70
            large_building_dwellings: 6
            large_building_surcharge_k: 5
            reduction_k: 10
            reduction_after_years: [1990, 2000, 2010]
            cap_c: 55
            cap_before_year: 2001
        thermal_mass_class: medium
```

| Key | Meaning |
| --- | --- |
| `indoor_temperature_c`, `ventilation` | design indoor temperature and air change rates of the [design heat load](../technologies/heat-pump.md#design-heat-load) |
| `refurbishment_shares` | shares of the TABULA variants .001, .002, .003 per construction period and element class; each triple sums to 1 ([Building description](../methodology/building-description.md#refurbishment-state)) |
| `supply_temperature` | rule of the heating supply temperature ([Building description](../methodology/building-description.md#supply-temperature)) |
| `thermal_mass_class` | `very light`, `light`, `medium`, `heavy` or `very heavy` (DIN EN ISO 13790, table 12) |

## Technologies without KfW shares

```yaml
    conditional_technologies:
        thermal_storage:
            unit: building
            requires: [heat_pump]
            probability: 1.0
        hems:
            unit: building
            requires: [battery, thermal_storage, electric_vehicle]
            probability: {efh_zfh: 1.0, mfh: 1.0}
```

The KfW does not survey thermal storage and energy management systems; their probabilities are assumptions until
survey data arrive. A technology listed here is present with `probability` wherever at least one of the technologies
under `requires` is present ([E1](../methodology/technology-distribution.md#e1-prerequisite)).

| Key | Meaning |
| --- | --- |
| `unit` | `building` or `household` |
| `requires` | the prerequisites; at least one must be present. A building technology may require household technologies: the building has one where one of its households has it |
| `probability` | the conditional probability (0–1), one value or one per house type (`efh_zfh`, `mfh`) |

Without the section, the values above apply. A section given replaces them as a whole.

## Technology targets and counts

```yaml
    technology_targets:
        pv: {total: 0.30, alpha: 0.2}
    technology_counts:
        "05374040": {pv: 1200, battery: 400}
```

| Key | Meaning |
| --- | --- |
| `technology_targets` | per calibrated technology: `total`, the share of all households (0–1), and `alpha`, the convergence of the KfW shares towards their mean (0 = KfW structure, 1 = equal shares) |
| `technology_counts` | units to place per Gemeinde and technology; the keys are quoted 8-digit AGS; they take precedence over the counts `derive_mastr_distributions` writes |
