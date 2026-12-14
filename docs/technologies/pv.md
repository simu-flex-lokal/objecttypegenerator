# Rooftop PV

| Drawn per | building |
| --- | --- |
| Extensions | none |
| Output | `pv_vorhanden`, `pv_leistung_kwp` (peak power in kWp) |

## Distribution

Generic [technology distribution](../methodology/technology-distribution.md) with the shares for rooftop PV from
[KfW 2025b, Tab. 4](../references.md#kfw-2025-tables):

| All | EFH/ZFH owner | EFH/ZFH tenant | MFH owner | MFH tenant | Rural | Small town | Medium town | Large city |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 16 % | 34 % | 9 % | 9 % | 6 % | 32 % | 22 % | 14 % | 7 % |

The KfW shares count rooftop PV only; balcony PV systems are reported separately and modelled as
[balcony PV](balcony-pv.md).

## Sizing

The peak power is drawn from the empirical distribution of household rooftop PV systems in the
Marktstammdatenregister ([MaStR](../references.md#mastr)), the German register of all electricity generation and
storage units. The units are selected as follows:

| MaStR field (table `EinheitSolar`) | Filter |
| --- | --- |
| `ArtDerSolaranlage` | building-mounted system (roof, building, façade) |
| `Nutzungsbereich` | household |
| `EinheitBetriebsstatus` | in operation |
| `Bruttoleistung` | ≤ 30 kW |
| `Inbetriebnahmedatum` | until 31 March 2025, the end of the KfW 2025 survey |

`derive_mastr_distributions` (`adapters/mastr_derive.py`) reads the MaStR bulk export downloaded with
[open-mastr](../references.md#open-mastr) (`download_mastr`), applies these filters and stores
the distribution of `Bruttoleistung` as 1,001 quantiles in `data/derived/`. Each building with PV draws
\(u \sim \mathcal U(0, 1)\) and gets the quantile at level \(u\) (linear interpolation).

The MaStR does not record the building type, so the same distribution applies to single-family and multi-family
houses.

**One Gemeinde.** `derive_mastr_distributions` with the AGS reads only the units of that Gemeinde and stores
their distribution and their number in `data/derived/<AGS>/`. The number then fixes how many buildings get PV: exactly
that many are drawn without replacement, weighted by the probability from the KfW shares. The MaStR decides how many,
the KfW shares decide which. Without these files the Gemeinde uses the distribution of Germany and Bernoulli draws.

**Fallback.** Without the MaStR file the peak power is drawn uniformly, \(P \sim \mathcal U(3, 10)\) kWp for
EFH/ZFH and \(\mathcal U(5, 20)\) kWp for MFH (`sizing.pv_kwp`). This heuristic underestimates typical system sizes;
use the MaStR distribution for any analysis of PV power.

## Fitting to the roof

Each building has a roof potential \(R\), the installable power on its roof in kWp:

- the input column `roof_pv_potential_kwp` where given, from the [Solarkataster NRW](../data-sources.md#solarkataster-nrw)
  (laser scan, shading, roof structures, module layout). \(R = 0\) means no suitable roof: the building gets no
  rooftop PV, and the probabilities of the other buildings are scaled so that the expected number of PV buildings
  stays the calibrated one;
- otherwise \(R = A_\text{roof} \cdot f \cdot e\) from the area of the building's LOD2 roof surfaces
  ([Input and output](../getting-started/input-output.md#surfaces)) with the usable fraction \(f\)
  (`sizing.pv_roof_usable_fraction`, 0.4) and the module power \(e\) (`sizing.pv_kwp_per_m2`, 0.205 kWp/m²).

In the rural municipality Reichshof the Solarkataster gives 56.5 MWp on the residential buildings, the roof-area
formula 46.0 MWp; per building the Solarkataster is the median 1.3-fold, and 5 % of the buildings have no suitable
roof.

Simply cutting each drawn system at \(R\) would lose power: with the MaStR distribution about a fifth of the
installed kWp in a rural municipality. The systems are therefore fitted to the roofs by size class:

1. The size distribution is split into classes (`sizing.pv_size_classes_kwp`, default 0–1–2–5–10–15–20–30 kWp)
   with shares \(q_k\).
2. A building may take every class that does not start above \(R\). Within the class the size is drawn from the
   distribution and limited to \(R\).
3. Small roofs cannot take the large classes. The class choice is therefore shifted towards larger classes,
   \(P(k \mid \text{building}) \propto q_k \, e^{\theta c_k}\) with the class midpoint \(c_k\), and
   \(\theta \ge 0\) is the smallest value at which the expected total power equals \(n\) times the mean of the
   distribution. Big roofs thus take the power that small roofs cannot.

No system exceeds its roof, and the total PV power of a house type stays what the distribution gives. Where the roofs
are too small even for that, every building takes its largest possible class and the roofs are filled. Buildings
without roof potential (no Solarkataster value and no roof surfaces) are not restricted.

Each system is then placed on the building's roof surfaces, closest to south first, and its power per surface is
written to `building_surfaces.pv_kwp` ([Building description](../methodology/building-description.md#pv-on-the-roof-surfaces)).

## Limitations

- Without the Solarkataster, shading is not used and the usable fraction \(f\) is one value for all roofs and
  tight: with \(f = 0.4\), close to half the systems in a rural municipality fill their roof. Orientation and tilt
  only decide the placement on the roof surfaces, not the size.
- The Solarkataster covers NRW only and attributes garages and outbuildings to their own ALKIS buildings, not to the
  house.
- The MaStR distribution is national; regional differences in system size are not represented.
