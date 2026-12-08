# Input and output

## Input

One row per building. The column names are those of the InfDB table `basedata.buildings`.

| Column | Required | Content |
| --- | --- | --- |
| `objectid` | yes | unique building id |
| `gemeindeschluessel` | yes | 8-digit municipality key (AGS) |
| `building_type` | yes | `SFH` (single-family house), `TH` (terraced house), `MFH` (multi-family house), `AB` (apartment block); rows without a type are skipped as non-residential |
| `occupants` | yes | persons living in the building; buildings without occupants (missing or 0) are skipped as uninhabited |
| `households` | yes | number of households; may be missing, implausible values are re-estimated |
| `construction_year` | yes | InfDB construction year class: `-1919`, `1919-1948`, `1949-1978`, `1979-1990`, `1991-2000`, `2001-2010`, `2011-2019`, `2020-` |
| `latitude`, `longitude` | yes | WGS84 coordinates of the building; for the design outdoor temperature where the postcode is missing |
| `mean_household_size_cell` | no | mean household size of the building's 100 m Zensus grid cell |
| `mean_dwelling_area_m2` | no | mean dwelling area of the building's 100 m Zensus grid cell, used for the heated area |
| `transmission_heat_loss_w_per_k` | no | transmission heat loss \(H_T\) of the envelope in W/K (InfDB tool ro-heat); without it heat pumps stay unsized |
| `window_replacement_year` | no | year the windows were last replaced, empty if never (InfDB tool ro-heat); used for the airtightness |
| `postcode` | no | postcode of the building, with or without leading zero; selects the design outdoor temperature |

The input is validated before any computation. All problems are reported together, each with up to five example
building ids.

## Output

Sizes are empty where a technology is absent. Column names are German, as in the InfDB.

### Buildings

| Column | Content |
| --- | --- |
| `building_objectid`, `gemeindeschluessel` | building id and municipality key |
| `haustyp` | `EFH/ZFH` (single- and two-family houses, from `SFH`, `TH`) or `MFH` (from `MFH`, `AB`) |
| `gemeindetyp` | municipality type: `Landgemeinde`, `Kleinstadt`, `Mittelstadt`, `Großstadt` ([Technology distribution](../methodology/technology-distribution.md#municipality-type)) |
| `baujahr` | construction year drawn within the InfDB class |
| `personen`, `haushalte` | persons and households |
| `haushalte_neu_geschaetzt` | `true` if the number of households was re-estimated |
| `eigentuemeranteil` | share of owner households in the building |
| `pv_vorhanden`, `pv_leistung_kwp` | rooftop PV and its peak power in kWp |
| `batterie_vorhanden`, `batterie_kapazitaet_kwh` | battery storage and its usable capacity in kWh |
| `waermepumpe_vorhanden`, `waermepumpe_leistung_kw` | heat pump as main heating and its heating power in kW |
| `waermespeicher_vorhanden`, `waermespeicher_volumen_l` | thermal storage and its volume in litres |

### Households

| Column | Content |
| --- | --- |
| `building_objectid`, `gemeindeschluessel` | building of the household |
| `haushalt_nr` | number of the household within its building (1, 2, …) |
| `personen` | persons in the household |
| `eigentum` | `true` for owner households, `false` for tenants |
| `eauto_vorhanden` | the household owns an electric vehicle |
| `balkonkraftwerk_vorhanden`, `balkonkraftwerk_leistung_kwp` | balcony PV and its peak power in kWp |
| `objekttyp` | object type: the technologies of the building and the household, e.g. `PV+BAT+WP+WS+EV`; `keine` if none |

The abbreviations in `objekttyp` are, in this order: `PV` rooftop PV, `BAT` battery, `WP` heat pump, `WS` thermal
storage, `EV` electric vehicle, `BKW` balcony PV.

### Diagnostics

`run_generation` also returns counts that help to judge the input:

| Field | Meaning |
| --- | --- |
| `buildings`, `households` | processed buildings and generated households |
| `skipped_non_residential` | rows without `building_type` |
| `skipped_uninhabited` | residential rows without occupants |
| `reestimated_households` | buildings whose number of households was re-estimated |
| `house_type_conflicts` | `SFH`/`TH` with three or more households, or `MFH`/`AB` with at most two |
| `unsized_heat_pumps` | heat pumps in buildings without transmission heat loss |
