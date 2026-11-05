# Configuration

All settings of a run are in one YAML file, by default `configs/config-objecttypegenerator.yml`. Another file is
selected with `--config`:

```bash
uv run objecttypegenerator --config my-config.yml run --ags 05374040
```

Relative paths are relative to the configuration file. `package:<path>` refers to the data files shipped with the
package in `src/objecttypegenerator/data/`. Every key is optional; missing keys take the defaults shown below.

## Database and schemas

```yaml
objecttypegenerator:
    database:                  # only used with --source infdb / --sink infdb
        host: localhost
        port: 54329
        name: infdb
        user: infdb_user
        password: "infdb"
    data:
        input:
            schema: basedata           # InfDB buildings
            heat_loss_schema: ro_heat  # results of the InfDB tool ro-heat
        output:
            schema: objecttypegenerator
```

## Run and reference data

```yaml
    run:
        seed: 42
        technologies: "package:kfw/kfw_2025.yaml"
        construction_period_shares: "package:kfw/construction_period_shares.yaml"
        design_temperatures: "package:din_ts_12831/design_temperatures.csv"
        zensus_directory: "../additional-information"
        derived_directory: "../data/derived"
```

| Key | Meaning |
| --- | --- |
| `seed` | base seed of all random streams ([Reproducibility](quickstart.md#reproducibility)) |
| `technologies` | technology shares and their margins ([Technology distribution](../methodology/technology-distribution.md#parameter-file)) |
| `construction_period_shares` | distribution of households over construction periods ([heat pump](../technologies/heat-pump.md#distribution)) |
| `design_temperatures` | design outdoor temperatures per postcode ([heat pump](../technologies/heat-pump.md#design-heat-load)) |
| `zensus_directory` | the Zensus 2022 CSV tables |
| `derived_directory` | MaStR quantile files written by `objecttypegenerator derive-mastr`; where they exist they replace the size fallbacks |
| `mastr_cutoff_date` | stock date of `derive-mastr`, default 31 March 2025 (end of the KfW 2025 survey); derive again after changing it |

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
            indoor_temperature_c: 20.0
            blocking_hours_per_day: 0
            ventilation:
                air_change_per_hour: 0.5
                airtight_air_change_per_hour: 0.25
                airtight_from_year: 1995
                leaky_air_change_per_hour: 1.0
                leaky_before_year: 1977
                room_height_m: 2.5
        thermal_storage:
            litres_per_kw: 20
            litres_per_kw_and_blocking_hour: 35
```

Distributions are written as `{uniform: [low, high]}` or `{fixed: value}`. The meaning of each value and its source
are explained on the pages of [PV](../technologies/pv.md#sizing), [battery](../technologies/battery.md#sizing),
[balcony PV](../technologies/balcony-pv.md#sizing), [heat pump](../technologies/heat-pump.md#sizing) and
[thermal storage](../technologies/thermal-storage.md#sizing).
