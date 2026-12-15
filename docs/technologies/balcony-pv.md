# Balcony PV

| Drawn per | household |
| --- | --- |
| Extensions | E3: excluded by rooftop PV |
| Output | `balkonkraftwerk_vorhanden`, `balkonkraftwerk_leistung_kwp` (peak power in kWp), `balkonkraftwerk_neigung_grad`, `balkonkraftwerk_azimut_grad` (plane of the modules in degrees) |

A balcony PV system (*Balkonkraftwerk*) is a small plug-in PV system that a household connects to a socket.

## Distribution

The KfW counts a balcony PV system only for households **without** rooftop PV. The two technologies therefore
exclude each other, and balcony PV is drawn per household only in buildings without [rooftop PV](pv.md), with
extension [E3](../methodology/technology-distribution.md#e3-exclusion):

\[
p(\text{balcony PV} \mid \neg\text{PV}) = \frac{p_\text{balcony PV}}{1 - p_\text{PV}}.
\]

The shares are not in the table volume but in the report
([KfW 2025a, Fig. 4.1 and 4.2](../references.md#kfw-2025-report)):

| Breakdown | Value |
| --- | --- |
| All households | 4 % |
| Owners of a house (EFH/ZFH owner) | 6 % |
| Owners of an apartment (MFH owner) | 5 % |
| Tenants (EFH/ZFH and MFH tenant) | 2 % |
| Rural municipality / small town / medium town / large city | 5 % / 5 % / 4 % / 3 % |

The report breaks the shares down by settlement density; they are used for the four municipality types.

## Sizing

The peak power is drawn from the empirical distribution of plug-in solar units in the
[Marktstammdatenregister](../references.md#mastr) (`ArtDerSolaranlage` plug-in system, in operation, commissioned until
31 March 2025), derived with `derive_mastr_distributions` as for [rooftop PV](pv.md#sizing).

**Fallback.** Without the MaStR file every system has 0.8 kWp (`sizing.balcony_pv_kwp`), the feed-in limit of
800 W for plug-in systems in Germany.

## Orientation

The data hold no orientation of balcony PV. The modules are taken to hang vertically at the railing, facing south:
tilt 90°, azimuth 180° (`sizing.balcony_pv_plane`), a placeholder for every household.

## Limitations

- Households with both rooftop PV and a balcony PV system are counted under rooftop PV by the KfW and are not
  represented. The KfW report 2026 gives 5 % of households with at least a balcony PV system and no rooftop PV
  ([KfW 2026](../references.md#kfw-2026-report)).
- Not every plug-in system is registered in the MaStR, so its size distribution may not be representative.
