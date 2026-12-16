# Technologies

Each technology is distributed with the generic [technology distribution](../methodology/technology-distribution.md)
and then sized with a technology-specific rule. The technologies are processed in dependency order: PV before
battery and balcony PV, heat pump before thermal storage, HEMS after battery, thermal storage and electric vehicle.

| Technology | Code | Drawn per | Depends on | Size | Sizing source |
| --- | --- | --- | --- | --- | --- |
| [Rooftop PV](pv.md) | `PV` | building | – | peak power, kWp | MaStR distribution |
| [Battery storage](battery.md) | `BAT` | building | PV (E1) | usable capacity, kWh | MaStR ratio to PV power |
| [Heat pump](heat-pump.md) | `WP` | building | construction period (E2) | heating power, kW | DIN EN 12831-1, DIN/TS 12831-1, VDI 4645 |
| [Thermal storage](thermal-storage.md) | `WS` | building | heat pump (E1, always) | volume, l | VDI 4645 |
| [Electric vehicle](electric-vehicle.md) | `EV` | household | – | – | – |
| [Balcony PV](balcony-pv.md) | `BKW` | household | no rooftop PV (E3) | peak power, kWp | MaStR distribution |
| [HEMS](hems.md) | `HEMS` | building | battery, thermal storage or electric vehicle (E1, per house type) | – | – |

The code is used in the object type of a household, e.g. `PV+BAT+WP+WS+EV`.
