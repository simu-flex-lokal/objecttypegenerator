# Methodology overview

The ObjectTypeGenerator turns a list of residential buildings into buildings and households with technologies and
sizes. Every step draws from probability distributions that are taken from official statistics or representative
surveys, so that the generated population reproduces these statistics, while the individual building stays
synthetic.

## Pipeline

The steps run per municipality, in this order:

```mermaid
flowchart TD
    I[Validate input buildings] --> H[Number of households<br/>re-estimated where implausible]
    H --> S[Household sizes<br/>Zensus 5000H-2002]
    S --> T[Tenure per household<br/>Zensus 4000W-0016, 3000G-1009]
    T --> Y[Construction year<br/>within the InfDB class]
    Y --> D[Technology draws<br/>KfW 2025 shares, calibrated by IPF]
    D --> Z[Sizing<br/>MaStR, DIN EN 12831-1, VDI 4645]
    Z --> O[Object type per household]
```

| Step | Page |
| --- | --- |
| Number of households and household sizes | [Households](households.md) |
| Owner or tenant per household | [Tenure](tenure.md) |
| Probability of each technology and the draw | [Technology distribution](technology-distribution.md) |
| Rooftop PV, battery, heat pump, thermal storage, electric vehicle, balcony PV | [Technologies](../technologies/index.md) |

## Principles

**Calibrated to published statistics.** Each probability is derived so that the expected result matches a published
value: household sizes match the Zensus 2022 of the municipality, tenure matches the owner-occupancy rates of the
Zensus, and technology shares match the KfW-Energiewendebarometer nationwide and in each of its published breakdowns.

**Households are the statistical unit.** The KfW shares are shares of households. Technologies that belong to the
building (PV, battery, heat pump, thermal storage) are drawn per building with a probability that mixes the owner and
tenant probabilities by the share of owner households in the building. Technologies that belong to a household
(electric vehicle, balcony PV) are drawn per household.

**One building, one main heating system.** A heat pump is the main heating of the whole building; thermal storage
comes with every heat pump.

**Reproducible.** Each step and municipality has its own random stream derived from the run seed, the name of the
step and the municipality key. A run can be repeated exactly, and municipalities can be processed in any grouping.

**Parameters are data.** Technology shares, construction period shares and design temperatures are read from files,
and all planning choices of the sizing (room height, storage allowances, fallback distributions, …) are configuration
values. New survey waves replace a file, not the code.

## House types

The KfW-Energiewendebarometer distinguishes single- and two-family houses from apartments. The InfDB building types
are mapped as follows:

| InfDB `building_type` | House type |
| --- | --- |
| `SFH` single-family house, `TH` terraced house | EFH/ZFH |
| `MFH` multi-family house, `AB` apartment block | MFH |

Where the number of households is needed (dwelling classes of the Zensus, tenure, hot water), it is taken from the
households of the building, not from the building type.

## What the results are and are not

The generated technologies are statistically consistent at the level of house type, tenure, municipality type and
construction period, and the totals match the sources. They are not observations: a building with PV in the result
does not necessarily have PV in reality. Studies that need the real installations of a specific building should use
the Marktstammdatenregister directly.
