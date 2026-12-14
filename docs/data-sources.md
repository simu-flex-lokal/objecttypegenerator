# Data sources

| Data set | Content used | Resolution | Used for | Licence |
| --- | --- | --- | --- | --- |
| [InfDB buildings](#infdb) | building type, occupants, households, construction year class, location | building | input | see InfDB |
| [Zensus 2022 grid](#zensus-2022-grid) | mean household size, mean dwelling area | 100 m cell | households, heated area | dl-de/by-2-0 |
| [Zensus 2022 tables](#zensus-2022-tables) | household sizes, owner-occupancy rates, construction forms | municipality | households, tenure, weights, municipality types | dl-de/by-2-0 |
| [KfW-Energiewendebarometer](#kfw-energiewendebarometer) | shares of households with each technology | Germany, by group | technology distribution | © KfW |
| [Marktstammdatenregister](#marktstammdatenregister) | power of PV and plug-in units, capacity of batteries | unit | sizing of PV, battery, balcony PV | dl-de/by-2-0 |
| [TABULA](#tabula) | U-values, reference areas and g-value of the German archetypes in three refurbishment variants | archetype | building description | no licence stated (IWU) |
| [Design outdoor temperatures](#design-outdoor-temperatures) | design outdoor temperature and annual mean temperature | postcode | heat pump sizing | MIT (districtgenerator) |
| [Standards and guidelines](#standards-and-guidelines) | calculation procedures and default values | – | heat pump and thermal storage sizing | © DIN / VDI |

## InfDB

The InfDB is the PostgreSQL/PostGIS database the tool reads its buildings from ([InfDB](references.md#infdb)). One
row per building (table `basedata.buildings`), derived from LoD2 building models. Apart from geometry and address,
all attributes are **estimates** of the InfDB, not observations:

- `occupants`: the inhabitants of each 100 m Zensus grid cell, distributed to its buildings in proportion to their
  volume;
- `households`: occupants divided by the mean household size of the cell, at least 1;
- `building_type`: `SFH`, `TH`, `MFH`, `AB`, matched with the Zensus grid. Free-standing two-family houses and
  semi-detached two-family houses are classified as `MFH`;
- `construction_year`: a construction year class drawn from the distribution of the grid cell.

The mean household size and the mean dwelling area of the cell containing the building centroid are joined from the
Zensus grid data in the InfDB.

## Zensus 2022 grid

Results of the Zensus 2022 (reference date 15 May 2022) on the 100 m grid
([Zensus 2022](references.md#zensus-2022)), as provided in the InfDB: mean household size
(`durchschnhhgroesse`) and mean area per dwelling (`durchschnflaechejewohn`).

## Zensus 2022 tables

Tables of the Zensus database for all municipalities ([Zensus 2022](references.md#zensus-2022)), shipped in
`additional-information/` as CSV:

| Table | Content | Used for |
| --- | --- | --- |
| 5000H-2002 | private households by household size (1 … 6+) and number of dwellings in the building (1, 2, 3–6, 7–12, 13+) | [household sizes](methodology/households.md), weights \(N_{g,r}\), [municipality types](methodology/technology-distribution.md#municipality-type) |
| 4000W-0016 | owner-occupancy rate of dwellings by building type and size | [tenure](methodology/tenure.md), weights \(N_{g,r}\) |
| 3000G-1009 | buildings with living space by construction form (detached, semi-detached, terraced, …) | weights of the tenure average |

Values marked "–" (none), "( )" (uncertain) or "." (suppressed) are handled as described on the pages that use them.

## KfW-Energiewendebarometer

Annual representative telephone survey of about 4,000 private households in Germany by KfW Research. The 2025 wave
(survey December 2024 to March 2025) is used:

- **Table volume** ([KfW 2025b](references.md#kfw-2025-tables)), Tab. 4: shares of households with rooftop PV,
  battery, heat pump as main heating and electric vehicle, by house type × tenure and by municipality type; Tab. 2:
  target distribution of households by construction period.
- **Report** ([KfW 2025a](references.md#kfw-2025-report)), Fig. 4.1 and 4.2: balcony PV by housing situation and
  settlement density; Fig. 5.5: heat pumps by construction period.

The values are in `src/objecttypegenerator/data/kfw/kfw_2025.yaml`, each with its table or figure.

## Marktstammdatenregister

The Marktstammdatenregister (MaStR) of the Bundesnetzagentur registers all electricity generation and storage units
in Germany ([MaStR](references.md#mastr)). Its bulk export is downloaded with
[open-mastr](references.md#open-mastr) (`download_mastr`); `derive_mastr_distributions`
derives the size distributions described on the pages of [PV](technologies/pv.md#sizing),
[battery](technologies/battery.md#sizing) and [balcony PV](technologies/balcony-pv.md#sizing). The MaStR is not part
of the InfDB.

## Solarkataster NRW

The Solarkataster NRW of the LANUK ([Solarkataster NRW](references.md#solarkataster-nrw)) gives, for every roof part in
NRW suitable for PV, the installable power in kWp. It is derived from airborne laser scans (0.5 m surface model)
with shading by trees, neighbouring buildings and roof structures and an explicit module layout; strongly shaded and
too small areas are left out. Each roof part carries the ALKIS building ID, which is the `objectid` of the InfDB.

The infdb-import source `solarkataster-nrw` loads it per Gemeinde into `opendata.solarkataster_nrw_pv_dach` (roof
parts) and `opendata.solarkataster_nrw_import` (imported Gemeinden). Where both tables exist, the InfDB adapter
adds `roof_pv_potential_kwp` per building: the sum over its roof parts, and 0 for a building of an imported Gemeinde
without any, which then has no suitable roof. See
[rooftop PV](technologies/pv.md#fitting-to-the-roof).

## TABULA

The German residential building typology of TABULA/EPISCOPE ([TABULA](references.md#tabula)), from the IWU workbook
([TABULA calculator](references.md#tabula-calculator), sheet `Calc.Set.Building`). The package keeps the national generic
buildings `DE.N.<SFH|TH|MFH|AB>.<class>.Gen.ReEx.001` in the variants .001 (existing state), .002 (usual
refurbishment) and .003 (advanced refurbishment): 40 archetypes, 120 rows, in
`src/objecttypegenerator/data/tabula/tabula_de.csv`. The script `extract_tabula.py` next to it extracts the table
from the workbook and checks it; `source.txt` records the download and the columns. The workbook states no licence.

| Column | Content |
| --- | --- |
| `archetype`, `building_type`, `first_year`, `last_year`, `variant` | archetype code, type, year class, variant |
| `u_<element>_w_per_m2k` | effective U-value of the element class (wall, roof, floor, window) |
| `area_<element>_m2` | reference area of the element class |
| `g_value` | total solar energy transmittance of the windows |
| `reference_floor_area_m2`, `transmission_w_per_k`, `heat_need_kwh_per_m2a` | published reference values, used by the tests |

## Design outdoor temperatures

Design outdoor temperature, annual mean outdoor temperature, altitude and coordinates of 8,176 German postcodes
after DIN/TS 12831-1, 6.3.1 ([DIN/TS 12831-1](references.md#din-ts-12831-1); DWD data 1995–2012). The standard
ships these values on a CD-ROM; they are taken from districtgenerator
([districtgenerator](references.md#districtgenerator), MIT licence), which names DIN/TS 12831-1 as their source,
and have not yet been checked against the CD-ROM. The leading zeros of the postcodes were restored. The file is
`src/objecttypegenerator/data/din_ts_12831/design_temperatures.csv`; the licence of districtgenerator is shipped next
to it. The building's postcode comes from the InfDB (`basedata.buildings.postcode`).

## Standards and guidelines

| Document | Used for |
| --- | --- |
| [DIN EN 12831-1:2017-09](references.md#din-en-12831-1) | design heat load, simplified procedure for buildings (section 8, annex B) |
| [DIN/TS 12831-1:2020-04](references.md#din-ts-12831-1) | German values for the simplified procedure (air change, indoor temperature, thermal bridges) |
| [VDI 4645:2023-04](references.md#vdi-4645) | heat pump power, domestic hot water, buffer and hot water storage |

DIN EN 12831-3:2017-09 (domestic hot water systems) and DIN 4708-2:1994-04 (heat demand for hot water in residential
buildings) were consulted but not used: the former requires minute-resolved tapping profiles and storage
characteristics, the latter sizes the storage by manufacturer performance indices that are rarely available for heat
pump flow temperatures ([References](references.md#further-standards-consulted)).
