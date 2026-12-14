# Building description

Every residential building gets a TABULA archetype and a description of its envelope: the surfaces with their
U-values, the refurbishment state, the transmission and ventilation heat loss, the design heat load, the supply
temperature and the PV power on each roof surface. The heat pump and thermal storage sizes are computed from it, and
the time series tools build the thermal zone of the building from it. The description is written to the tables
`building_physics` and `building_surfaces` ([Input and output](../getting-started/input-output.md#building-physics)).

## Inputs

- the building row: building type, construction year class, households, Zensus cell values, postcode
- its LOD2 surfaces: one row per wall, roof and floor surface with area, tilt and azimuth
  ([Input and output](../getting-started/input-output.md#surfaces))
- the TABULA table of the package ([Data sources](../data-sources.md#tabula))

A building is **enclosed** when it has wall, roof and floor surfaces with area. Only then are its transmission heat
loss and design heat load defined; otherwise they are empty, its heat pump stays unsized, and the diagnostics count
it (`unenclosed_buildings`).

## Archetype

The archetype is the national generic TABULA building (`DE.N.<type>.<class>.Gen`) of the building's type (`SFH`,
`TH`, `MFH`, `AB`) and the construction year drawn within its InfDB class
([Households](households.md)). TABULA has no terraced house before 1860 and no apartment block before 1860 and from
1979; those buildings take the archetype of the single-family house and of the multi-family house of the same year.

## Envelope

**Element classes.** The TABULA elements are combined into four classes: wall (walls and doors), roof (roofs and
upper ceilings), floor and window. Per class the table holds an effective U-value

\[
U_\text{class} = \frac{\sum_i b_i\,U_i\,A_i}{\sum_i A_i} + \Delta U_\text{TB},
\]

with the temperature reduction factors \(b_i\) and the thermal bridge surcharge \(\Delta U_\text{TB}\) of the TABULA
building. Applied to the reference areas of the TABULA building, \(\sum U_\text{class} A_\text{class}\) equals its
published transmission heat transfer coefficient \(H_\text{tr}\) exactly; the tests check this for all 120 rows.

**Windows.** LOD2 has no windows. The window share of the archetype, \(A_\text{window} / (A_\text{wall} +
A_\text{window})\) of its reference areas, is cut from every LOD2 wall surface: the window surface has the wall's
tilt and azimuth, and the wall area is reduced by it. The orientations therefore come from the building's own walls.

**Transmission heat loss.**

\[
H_T = \sum_\text{surfaces} U \cdot A
\]

over the opaque LOD2 surfaces and the windows, each with the U-value of its element class in the element's
refurbishment variant.

## Refurbishment state

TABULA describes each archetype in three variants: .001 the existing state, .002 a usual refurbishment and .003 an
advanced refurbishment. For each building and element class one variant is drawn, with shares per construction
period (KfW: until 1978, 1979–1994, 1995–2001, from 2002) and element class
(`building_description.refurbishment_shares`, [Configuration](../getting-started/configuration.md#building-description)).
The draws use the random stream `refurbishment` of the Gemeinde ([Reproducibility](../getting-started/quickstart.md#reproducibility)).

The shares in the configuration are assumptions, not yet calibrated against published refurbishment rates of the
German stock:

| Period | Wall | Roof | Floor | Window |
| --- | --- | --- | --- | --- |
| until 1978 | 60 / 35 / 5 % | 35 / 55 / 10 % | 80 / 18 / 2 % | 15 / 75 / 10 % |
| 1979–1994 | 85 / 13 / 2 % | 65 / 30 / 5 % | 95 / 5 / 0 % | 40 / 55 / 5 % |
| 1995–2001 | 97 / 3 / 0 % | 95 / 5 / 0 % | 100 / 0 / 0 % | 85 / 15 / 0 % |
| from 2002 | 100 / 0 / 0 % | 100 / 0 / 0 % | 100 / 0 / 0 % | 100 / 0 / 0 % |

## Ventilation and design heat load

The ventilation heat loss and the design heat load follow DIN EN 12831-1, section 8, as described for the
[heat pump](../technologies/heat-pump.md#design-heat-load). Windows in variant .002 or .003 count as tight, so a
building with refurbished windows has the air change rate of a building from 1995 on.

## Supply temperature

The heating supply temperature at design conditions is 70 °C, 5 K more in buildings with more than six dwellings, and
10 K less for each of the years 1990, 2000 and 2010 the building was built after (the default of tsib). For
buildings built before 2001 it is capped at 55 °C, the temperature a heat pump is run at in an existing building
(`building_description.supply_temperature`).

| Construction year | Dwellings | Supply temperature |
| --- | --- | --- |
| 1980 | 1 | 55 °C (70 °C capped) |
| 2001 | 1 | 50 °C |
| 2005 | 8 | 55 °C |
| 2015 | 1 | 40 °C |

## Thermal mass

One mass class after DIN EN ISO 13790, table 12, for all buildings (`building_description.thermal_mass_class`,
default `medium` as in tsib).

## PV on the roof surfaces

Each roof surface holds its area × usable fraction × module power (`sizing.pv_roof_usable_fraction`,
`sizing.pv_kwp_per_m2`). The [PV](../technologies/pv.md#fitting-to-the-roof) power of a building is placed on its
roof surfaces in order of their deviation from south, larger capacity first; roofs up to 10° tilt count as flat and
face south. Where the Solarkataster gives a building more power than its LOD2 roofs hold, the excess is spread over
the roofs in proportion to their capacity. The diagnostics count PV systems of buildings without roof surfaces
(`unplaced_pv_systems`).

## Limitations

- **Refurbishment shares** are assumptions (above).
- **One variant per element class.** All walls of a building share one variant, also where TABULA distinguishes
  two wall types.
- **Floor.** The LOD2 floor surface is taken as the ground floor slab or cellar ceiling with the archetype's floor
  U-value, which includes TABULA's reduction factor for ground or unheated cellar.
- **Window share.** The same share on every wall, independent of orientation.
