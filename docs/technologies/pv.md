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

`objecttypegenerator derive-mastr` reads the MaStR bulk export downloaded with
[open-mastr](../references.md#open-mastr) (`objecttypegenerator download-mastr`), applies these filters and stores
the distribution of `Bruttoleistung` as 1,001 quantiles in `data/derived/`. Each building with PV draws
\(u \sim \mathcal U(0, 1)\) and gets the quantile at level \(u\) (linear interpolation).

The MaStR does not record the building type, so the same distribution applies to single-family and multi-family
houses.

**One Gemeinde.** `objecttypegenerator derive-mastr --ags <AGS>` reads only the units of that Gemeinde and stores
their distribution and their number in `data/derived/<AGS>/`. The number then fixes how many buildings get PV: exactly
that many are drawn without replacement, weighted by the probability from the KfW shares. The MaStR decides how many,
the KfW shares decide which. Without these files the Gemeinde uses the distribution of Germany and Bernoulli draws.

**Fallback.** Without the MaStR file the peak power is drawn uniformly, \(P \sim \mathcal U(3, 10)\) kWp for
EFH/ZFH and \(\mathcal U(5, 20)\) kWp for MFH (`sizing.pv_kwp`). This heuristic underestimates typical system sizes;
use the MaStR distribution for any analysis of PV power.

## Limitations

- Roof area, orientation and tilt are not used. A building may receive a system larger than its roof allows.
- The MaStR distribution is national; regional differences in system size are not represented.
