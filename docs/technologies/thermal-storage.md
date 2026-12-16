# Thermal storage

| Drawn per | building |
| --- | --- |
| Extensions | E1: requires a heat pump, \(p(\text{storage} \mid \text{heat pump}) = 1\) |
| Output | `waermespeicher_vorhanden`, `waermespeicher_volumen_l` (volume in litres), `waermespeicher_kapazitaet_kwh`, `waermespeicher_bereitschaftsverlust_kw`, `waermespeicher_wirkungsgrad` |

The thermal storage combines the **heating buffer** and the **domestic hot water storage** of a building with heat
pump in one volume.

## Distribution

The KfW-Energiewendebarometer has no data on thermal storage. Every building with a [heat pump](heat-pump.md) is
assumed to have one: extension [E1](../methodology/technology-distribution.md#e1-prerequisite) with the conditional
probability set to 1 in the run configuration
([`conditional_technologies`](../getting-started/configuration.md#technologies-without-kfw-shares)).

## Sizing

Both parts follow VDI 4645 ([VDI 4645](../references.md#vdi-4645)):

\[
V = P_\text{HP} \cdot (a + b \cdot t_\text{block}) + V_\text{DHW}.
\]

### Heating buffer

For monovalent systems up to 50 kW, VDI 4645 (8.8.4) gives as proven rules of thumb

- \(a = 20\) l per kW heat pump power for minimum run time, switching frequency and defrosting, and
- \(b = 30\) to 40 l per kW and hour of blocking time to bridge the blocking periods of the utility.

The tool uses \(a = 20\) and \(b = 35\) l/(kW h) (`sizing.thermal_storage`). With the default of no blocking hours
the second term vanishes ([Heat pump](heat-pump.md#blocking-hours)).

### Domestic hot water storage

The storage is kept at 60 °C, cold water enters at 10 °C (VDI 4645, 9.5 and annex J).

**Buildings with up to two households and ten persons** (simplified procedure, 9.5.2, equations 11 and 12): twice
the daily volume of 25 l at 60 °C per person,

\[
V_\text{DHW} = 2 \cdot 25\,\text{l} \cdot n_\text{persons}.
\]

**Larger buildings** (detailed procedure, 9.5.1, equations 6 to 9): the storage holds the heat of the one-hour
period with the largest demand of the tapping profiles (annex J; no simultaneity factor), plus the line losses of
that hour, with 15 % for mixing:

\[
V_\text{DHW} = 1.15 \cdot \left( \frac{\sum Q_\text{peak}}{c_w\,(60 - 10)\,\text{K}}
+ \frac{n_\text{dwellings} \cdot 1\,\text{kWh} / 24}{c_w\,(60 - 55)\,\text{K}} \right),
\qquad c_w = 1.163\ \text{Wh/(l K)},
\]

with \(Q_\text{peak} = 0.945\) kWh for a one-person household (profile J2) and 2.24 kWh otherwise (profile J3). The
line losses of 1 kWh per dwelling and day and the return temperature of 55 °C follow the worked example in annex K.
Equation 9 is printed in section 9.5.1.2.1 with a minus sign between the two volumes; annex K adds them, as done
here.

### Example

The single-family house of the [heat pump example](heat-pump.md#example) with \(P_\text{HP} = 7.63\) kW and two
persons:

\[
V = 7.63 \cdot 20 + 2 \cdot 25 \cdot 2 = 153 + 100 = 253\ \text{l}.
\]

## Technical parameters

The dispatch sees the storage through three parameters (`sizing.thermal_storage_parameters`):

- **Capacity** \(Q = V \cdot c_w \cdot \Delta\theta\), the heat the water holds over its usable temperature spread
  \(\Delta\theta = 10\) K, with \(c_w = 1.163\) Wh/(l K).
- **Standby loss** \(S = 12 + 5.93 \cdot V^{0.4}\) W with \(V\) in litres, the limit of energy label class B for hot
  water storage tanks (Regulation (EU) No 812/2013, annex II), constant over time.
- **Efficiency** 0.99 per direction, charging and discharging each. A lossless storage would cost nothing to cycle,
  and within an interval of constant price the dispatch would return an arbitrary schedule of it.

For the example, \(Q = 253 \cdot 1.163 \cdot 10\) Wh = 2.94 kWh and \(S = 12 + 5.93 \cdot 253^{0.4}\) W = 66.2 W.

## Limitations

- Buffer and hot water storage are summed into one volume; whether they are one combined tank or two tanks is not
  decided.
- Buildings whose heat pump is unsized (no transmission heat loss) also get no storage volume.
- Circulation is not included (see [Heat pump](heat-pump.md#limitations)); the standby loss enters the dispatch only,
  not the sizing.
