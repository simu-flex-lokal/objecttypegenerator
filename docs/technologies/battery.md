# Battery storage

| Drawn per | building |
| --- | --- |
| Extensions | E1: requires rooftop PV |
| Output | `batterie_vorhanden`, `batterie_kapazitaet_kwh` (usable capacity in kWh), `batterie_leistung_kw` (charge and discharge power in kW) |

## Distribution

A home battery is practically never installed without a PV system. It is therefore drawn only on buildings with
[rooftop PV](pv.md), with the conditional probability of extension
[E1](../methodology/technology-distribution.md#e1-prerequisite):

\[
p(\text{battery} \mid \text{PV}) = \frac{p_\text{battery}}{p_\text{PV}},
\]

where both probabilities come from the calibrated cross matrices of the building. The shares are those of
[KfW 2025b, Tab. 4](../references.md#kfw-2025-tables):

| All | EFH/ZFH owner | EFH/ZFH tenant | MFH owner | MFH tenant | Rural | Small town | Medium town | Large city |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 9 % | 22 % | 2 % | 5 % | 2 % | 18 % | 13 % | 8 % | 3 % |

For the national averages this gives, for example, about 65 % of owner-occupied single-family houses with PV that
also have a battery, and about 22 % of rented ones.

## Sizing

The usable capacity is coupled to the PV power of the building through the ratio \(r\) (kWh per kWp):

\[
C = P_\text{PV} \cdot r.
\]

The distribution of \(r\) is derived from the [Marktstammdatenregister](../references.md#mastr): storage units that
are registered together with a PV unit (field `GemeinsamRegistrierteSolareinheitMastrNummer`), in operation and
commissioned until 31 March 2025, with their `NutzbareSpeicherkapazitaet` divided by the `Bruttoleistung` of the
linked PV unit. `derive_mastr_distributions` drops the top 0.1 % of \(r\), which holds registration errors (up to
18,000 kWh/kWp), and stores the quantiles of the rest; each battery draws one value.

**One Gemeinde.** `derive_mastr_distributions` with the AGS also stores the number of batteries in operation in the Gemeinde,
whether or not they are linked to a PV unit, and exactly that many buildings with PV get one (see
[rooftop PV](pv.md#sizing)). The ratio \(r\) only knows the linked units, so it rests on far fewer of them.

**Fallback.** Without the MaStR file \(r = 1.0\) kWh/kWp (`sizing.battery_kwh_per_kwp`), close to the typical
ratio in the register.

**Power.** The battery charges and discharges with at most \(P = c \cdot C\), with the C-rate \(c = 0.5\) per
hour (`sizing.battery_c_rate_per_h`), a placeholder.

## Limitations

- The ratio is not stratified by PV size or house type.
- Batteries in buildings without PV (e.g. for heat pumps or electric vehicles only) are not modelled.
