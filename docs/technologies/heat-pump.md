# Heat pump

| Drawn per | building |
| --- | --- |
| Extensions | E2: construction period |
| Output | `waermepumpe_vorhanden`, `waermepumpe_leistung_kw` (heating power in kW) |

A heat pump here is the **main heating system of the whole building**. One main heating system per building is
assumed. The heat pump also heats the domestic hot water.

## Distribution

Generic [technology distribution](../methodology/technology-distribution.md) with the shares for heat pumps as main
heating from [KfW 2025b, Tab. 4](../references.md#kfw-2025-tables):

| All | EFH/ZFH owner | EFH/ZFH tenant | MFH owner | MFH tenant | Rural | Small town | Medium town | Large city |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 8 % | 15 % | 6 % | 8 % | 3 % | 10 % | 13 % | 6 % | 4 % |

The construction year is the strongest known factor: heat pumps are the main heating in 3 % of households in
buildings up to 1994 but in 33 % of those built from 2002 on ([KfW 2025a, Fig. 5.5](../references.md#kfw-2025-report)).
It enters as a third margin with extension [E2](../methodology/technology-distribution.md#e2-extra-characteristic):

| Construction period | until 1978 | 1979–1994 | 1995–2001 | from 2002 |
| --- | --- | --- | --- | --- |
| Share of households with heat pump | 3 % | 3 % | 5 % | 33 % |
| Share of all households (weights \(\pi_a\)) | 57.7 % | 13.5 % | 6.3 % | 22.5 % |

**Construction year.** The InfDB gives a construction year class (e.g. `1991-2000`). Each building draws a year
uniformly within its class (the open classes start in 1860 and end in 2022) and is assigned to the KfW period of that
year. On average this splits classes that straddle a KfW boundary in proportion to their years.

**Weights.** A Zensus table of households by house type, tenure and construction period is not yet used. Until then
the construction period is assumed independent of the other characteristics, \(N_{g,r,a} = N_{g,r}\,\pi_a\), with
\(\pi_a\) the target distribution of the KfW survey ([KfW 2025b, Tab. 2](../references.md#kfw-2025-tables)); its
class 1980–2009 is split by years. With these weights the published period shares average to 9.9 % instead of 8 %,
so the period margin is scaled by 0.81 to the national share (from 2002: 33 % → about 27 %).

**Fixed probability for scenarios.** `fixed_probability` in the technology file sets the probability of one axis'
categories after the IPF, e.g. `fixed_probability: {house_type: {efh_zfh: 100}}` gives every EFH/ZFH a heat pump.
The other categories keep their calibrated probability, and sizing and the thermal storage
(`conditional_probability: 100`) run unchanged. The share of all households then exceeds `all`.

## Sizing

The heating power follows VDI 4645 ([VDI 4645](../references.md#vdi-4645), section 8.6, equation 5): on the design
day the heat pump has to deliver the heat for space heating and domestic hot water outside the hours in which the
utility may block it:

\[
P_\text{HP} = \frac{24\,\text{h} \cdot \Phi_\text{HL} + Q_\text{DHW}}{24\,\text{h} - t_\text{block}}.
\]

### Design heat load

The design heat load \(\Phi_\text{HL}\) is calculated with the simplified procedure for whole buildings of
DIN EN 12831-1, section 8 ([DIN EN 12831-1](../references.md#din-en-12831-1)), with the German values of
DIN/TS 12831-1 ([DIN/TS 12831-1](../references.md#din-ts-12831-1)). The standard intends this procedure for the
replacement of the heat generator in existing residential buildings with free ventilation; room-by-room data for the
standard procedure are not available. VDI 4645 (8.2) names this envelope heat load as sufficient for the first
choice of the heat pump power.

\[
\Phi_\text{HL} = (H_T + H_V)\,(\theta_\text{int} - \theta_e),
\qquad
H_V = \rho c_p \cdot n \cdot A_\text{ref} \cdot h_\text{room}
\quad \text{(equations 54–56)}.
\]

| Quantity | Value | Source |
| --- | --- | --- |
| \(H_T\) transmission heat loss | per building, W/K | InfDB tool ro-heat: TABULA constructions ([TABULA](../references.md#tabula)) on the building's own envelope, with simulated refurbishment ([Data sources](../data-sources.md#ro-heat)) |
| \(\rho c_p\) | 0.34 Wh/(m³ K) | DIN EN 12831-1, equation 56 |
| \(n\) air change rate | 0.25 / 0.5 / 1.0 h⁻¹ | below |
| \(A_\text{ref}\) heated area | households × mean dwelling area of the 100 m Zensus cell | Zensus 2022 grid; cells without value use the household-weighted mean of the municipality |
| \(h_\text{room}\) room height | 2.5 m | TABULA |
| \(\theta_\text{int}\) indoor temperature | 20 °C | DIN EN 12831-1, Tab. B.14; DIN/TS 12831-1, Tab. 32 (living rooms) |
| \(\theta_e\) design outdoor temperature | −19.2 … −6.6 °C | value of the building's postcode after DIN/TS 12831-1, 6.3.1 ([DIN/TS 12831-1](../references.md#din-ts-12831-1), via [districtgenerator](../references.md#districtgenerator)); buildings without a listed postcode get the value of the nearest postcode location ([Data sources](../data-sources.md#design-outdoor-temperatures)) |

**Air change rate.** The airtightness \(n_{50}\) of a building is unknown. DIN EN 12831-1 (Tab. B.12) and
DIN/TS 12831-1 (Tab. 27) name indicators for three classes, which are applied in this order:

| Class | Indicator used | \(n\) |
| --- | --- | --- |
| \(n_{50} \le 3\) h⁻¹, "tight windows, usual for construction years from 1995" | built from 1995 on, or windows replaced from 1995 on | 0.25 h⁻¹ |
| \(n_{50} > 6\) h⁻¹, "obvious leaks, frequent for construction years before 1977" | built before 1977 | 1.0 h⁻¹ |
| \(3 < n_{50} \le 6\) h⁻¹, "medium airtightness, usual for construction years 1977 to 1994" | otherwise | 0.5 h⁻¹ |

The window replacement year comes from the refurbishment simulation of ro-heat (`window_replacement_year`); without
it only the construction year decides. Counting windows from 1995 on as tight is an assumption.

### Domestic hot water

The daily heat for hot water \(Q_\text{DHW}\) follows VDI 4645, section 9.5:

- **Buildings with up to two households and ten persons** (simplified procedure, 9.5.2, permitted for single- and
  two-family houses): 25 l at 60 °C, about 1.45 kWh per person and day, doubled for storage and distribution losses
  and load profiles: \(Q_\text{DHW} = 2 \cdot 1.45\,\text{kWh} \cdot n_\text{persons}\).
- **Larger buildings** (detailed procedure, 9.5.1): one tapping profile per household from VDI 4645, annex J,
  which follows Regulation (EU) No 814/2013 ([EU 814/2013](../references.md#eu-814-2013)): profile J2 (single
  person, 2.1 kWh per day) for one-person households, otherwise J3 (family with showers, 5.845 kWh per day) as in the
  worked example of annex K; plus line losses of 1 kWh per dwelling and day.

The number of households decides, not the InfDB building type, because the InfDB counts free-standing two-family
houses as multi-family houses. The same procedures size the hot water part of the
[thermal storage](thermal-storage.md).

### Blocking hours

\(t_\text{block} = 0\) h by default (`sizing.heat_pump.blocking_hours_per_day`). Since 2024, grid operators may
reduce the power of controllable heat pumps under §14a EnWG to no less than 4.2 kW, but not switch them off
([BNetzA BK6-22-300](../references.md#bnetza-bk6-22-300)). For heat pumps on older tariffs with blocking periods,
set the daily sum of blocking hours from the supply contract.

### Example

A single-family house built in 1985 with two persons, \(H_T = 180\) W/K, 120 m² heated area, unrefurbished windows
and \(\theta_e = -12\) °C:

\[
H_V = 0.34 \cdot 0.5 \cdot 120 \cdot 2.5 = 51\ \text{W/K},
\qquad
\Phi_\text{HL} = (180 + 51) \cdot 32 = 7.39\ \text{kW},
\]

\[
Q_\text{DHW} = 2 \cdot 1.45 \cdot 2 = 5.8\ \text{kWh},
\qquad
P_\text{HP} = \frac{24 \cdot 7.39 + 5.8}{24} = 7.63\ \text{kW}.
\]

## Limitations

- **Transmission heat loss.** ro-heat sums \(U \cdot A\) of the envelope without the thermal bridge allowance
  \(\Delta U_{TB} = 0.1\) W/(m² K) of DIN EN 12831-1 (B.3.2) and DIN/TS 12831-1 (5.3), uses the temperature
  correction \(f_x = 1\) also for the ground floor (0.3 against ground, 0.5 against unheated rooms) and scales the
  envelope areas by 0.8. The effects partly cancel; they cannot be corrected here because ro-heat stores only the
  sum.
- **Design outdoor temperature.** The postcode values of DIN/TS 12831-1 (6.3.1, DWD data 1995–2012) are
  distributed on a CD-ROM with the standard. They are taken from districtgenerator and have not yet been checked
  against the CD-ROM. They are 2.3 K warmer in the median than the reference locations of DIN EN 12831 Beiblatt 1
  ([DIN EN 12831 Bbl. 1](../references.md#din-en-12831-bbl1)) used before. Altitude differences within a postcode
  area are ignored, as permitted for the simplified procedure (DIN/TS 12831-1, 6.3.2).
- **Air volume.** DIN/TS 12831-1 (5.1.6) estimates the net air volume as 76 % (up to three full storeys) or 80 % of
  the gross building volume. The InfDB building height includes roof and cellar space that is often unheated, so the
  heated area × room height is used instead.
- **Hot water.** Standby losses of the storage (manufacturer data) and circulation losses are not included; with
  circulation, which is common in multi-family houses, VDI 4645 (8.5) expects up to twice the energy.
- **Refurbishment.** ro-heat simulates refurbishment independently of the heat pump draw, so a heat pump can be
  placed in an unrefurbished old building.
- **Heat pump type.** Air, ground or water source and the resulting efficiency are not distinguished; only the
  heating power is determined.
