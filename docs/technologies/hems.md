# HEMS

| Drawn per | building |
| --- | --- |
| Extensions | E1: requires a battery, a thermal storage or an electric vehicle, \(p\) per house type |
| Output | `hems_vorhanden` |

A home energy management system (HEMS, or a Steuerbox) controls the flexible technologies of a building: it decides
when the battery charges and discharges, when the heat pump charges the thermal storage and, later, when the
electric vehicle charges. A building without HEMS runs its technologies on their own controllers.

## Distribution

The KfW-Energiewendebarometer has no data on energy management systems. The conditional probability is set directly
([E1](../methodology/technology-distribution.md#e1-prerequisite)) in the run configuration
([`conditional_technologies`](../getting-started/configuration.md#technologies-without-kfw-shares)), as an assumption
until survey data arrive:

| Prerequisite | EFH/ZFH | MFH |
| --- | --- | --- |
| battery, thermal storage or electric vehicle of one of its households | 1 | 1 |

A building without any of the three has no HEMS. The house type is that of the KfW: EFH/ZFH holds the InfDB types
SFH and TH, MFH holds MFH and AB.

## Sizing

None.

## Limitations

- The shares are assumptions, not survey data.
- One HEMS per building: in a two-family house it controls the technologies of both households.
