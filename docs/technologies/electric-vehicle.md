# Electric vehicle

| Drawn per | household |
| --- | --- |
| Extensions | none |
| Output | `eauto_vorhanden` |

## Distribution

Generic [technology distribution](../methodology/technology-distribution.md), drawn per household with the tenure
of the household ([unit of the draw](../methodology/technology-distribution.md#unit-of-the-draw)). Shares from
[KfW 2025b, Tab. 4](../references.md#kfw-2025-tables):

| All | EFH/ZFH owner | EFH/ZFH tenant | MFH owner | MFH tenant | Rural | Small town | Medium town | Large city |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 9 % | 18 % | 4 % | 8 % | 5 % | 13 % | 11 % | 9 % | 7 % |

At most one electric vehicle per household is assumed.

## Sizing

None. Battery capacity, charging power and driving profiles are outside the scope of the tool.

## Limitations

- The KfW category includes battery electric vehicles, plug-in hybrids, fuel cell vehicles and full hybrids. It
  therefore overestimates the vehicles that charge from the grid; the KfW report 2026 gives "a good 10 %" of
  households with a purely electric or plug-in vehicle ([KfW 2026](../references.md#kfw-2026-report)).
- The number of vehicles per household, parking space and charging options are not modelled.
