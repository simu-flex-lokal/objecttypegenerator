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
| `postcode` | no | postcode of the building, with or without leading zero; selects the design outdoor temperature |
| `roof_pv_potential_kwp` | no | installable rooftop PV in kWp (Solarkataster NRW); replaces the potential of the roof surfaces, 0 = no suitable roof |

The columns `transmission_heat_loss_w_per_k`, `window_replacement_year` and `roof_area_m2` of earlier versions are
refused: the envelope and the roof potential now come from the surfaces.

### Surfaces

One row per LOD2 surface of a building, passed next to the buildings (`api.generate(buildings, surfaces, …)`). Surfaces of
buildings not in the input are ignored.

| Column | Content |
| --- | --- |
| `objectid` | building id |
| `element` | `wall`, `roof` or `floor` |
| `area_m2` | surface area in m² |
| `tilt_deg` | tilt from the horizontal in degrees: 90 for walls, 0 for a flat roof |
| `azimuth_deg` | orientation in degrees clockwise from north (180 = south); required for walls, may be empty for roofs and floors |

Without surfaces the buildings have no envelope: transmission heat loss and design heat load stay empty, and heat
pumps and thermal storage stay unsized ([Building description](../methodology/building-description.md#inputs)).

The input is validated before any computation. All problems of buildings and surfaces are reported together, each
with up to five examples.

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
| `batterie_leistung_kw` | its charge and discharge power in kW |
| `waermepumpe_vorhanden`, `waermepumpe_leistung_kw` | heat pump as main heating and its heating power in kW |
| `waermespeicher_vorhanden`, `waermespeicher_volumen_l` | thermal storage and its volume in litres |
| `waermespeicher_kapazitaet_kwh`, `waermespeicher_bereitschaftsverlust_kw`, `waermespeicher_wirkungsgrad` | the heat it holds in kWh, its standby loss in kW and its efficiency per direction |
| `hems_vorhanden` | an energy management system controls the flexible technologies of the building |

### Households

| Column | Content |
| --- | --- |
| `building_objectid`, `gemeindeschluessel` | building of the household |
| `haushalt_nr` | number of the household within its building (1, 2, …) |
| `personen` | persons in the household |
| `eigentum` | `true` for owner households, `false` for tenants |
| `eauto_vorhanden` | the household owns an electric vehicle |
| `balkonkraftwerk_vorhanden`, `balkonkraftwerk_leistung_kwp` | balcony PV and its peak power in kWp |
| `balkonkraftwerk_neigung_grad`, `balkonkraftwerk_azimut_grad` | the plane of its modules: tilt from the horizontal and azimuth clockwise from north (180 = south), in degrees |
| `objekttyp` | object type: the technologies of the building and the household, e.g. `PV+BAT+WP+WS+EV`; `keine` if none |

The abbreviations in `objekttyp` are, in this order: `PV` rooftop PV, `BAT` battery, `WP` heat pump, `WS` thermal
storage, `EV` electric vehicle, `BKW` balcony PV.

### Building physics

One row per building ([Building description](../methodology/building-description.md)). Column names are English.

| Column | Content |
| --- | --- |
| `objectid` | building id |
| `tabula_archetype` | TABULA archetype, e.g. `DE.N.SFH.05.Gen` |
| `heated_area_m2` | heated area in m² |
| `g_value` | total solar energy transmittance of the windows in their drawn variant |
| `thermal_mass_class` | mass class after DIN EN ISO 13790, table 12 |
| `transmission_w_per_k`, `ventilation_w_per_k` | transmission and ventilation heat loss \(H_T\), \(H_V\) in W/K |
| `design_outdoor_temperature_c` | design outdoor temperature in °C |
| `design_heat_load_kw` | design heat load in kW |
| `supply_temperature_c` | heating supply temperature at design conditions in °C |
| `hot_water_kwh_per_day` | daily heat for domestic hot water in kWh |

### Building surfaces

One row per envelope surface: the LOD2 surfaces of the input, walls reduced by their windows, and one window
surface per wall.

| Column | Content |
| --- | --- |
| `objectid` | building id |
| `element` | `wall`, `roof`, `floor` or `window` |
| `azimuth_deg`, `tilt_deg`, `area_m2` | orientation, tilt and area as in the input |
| `u_value_w_per_m2k` | U-value of the element class in its variant, in W/(m² K) |
| `tabula_variant` | 1 existing state, 2 usual refurbishment, 3 advanced refurbishment |
| `pv_kwp` | PV power placed on the surface in kWp; 0 except on roofs |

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
| `unplaced_units` | units of `technology_counts` without an eligible building |
| `unenclosed_buildings` | buildings without wall, roof or floor surfaces |
| `unplaced_pv_systems` | PV systems in buildings without roof surfaces |
